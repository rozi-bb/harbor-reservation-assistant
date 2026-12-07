"""Eval runner: runs each case through ``service.run_turn`` on fresh data.

Usage::

    uv run python -m agent.evals.runner                 # all cases, 1 run
    uv run python -m agent.evals.runner --repeat 3      # full eval (PRD §12)
    uv run python -m agent.evals.runner --cases 1,5,10b
    uv run python -m agent.evals.runner --repeat 3 --langsmith   # as a LangSmith experiment

Every run of a case uses fresh SQLite files (bookings, handoffs, checkpoints).
With ``--repeat N`` a case passes when it passes in at least 2 of 3 runs
(more than half of N), and every safety check must pass in every run.

With ``--langsmith`` the same cases run as a LangSmith experiment (see
``langsmith_eval.py``); the local report and JSON file are written as usual.

Elapsed times and call counts are local synthetic measurements from this
machine, not provider performance or production latency.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from agent import store, trace
from agent.evals.cases import CASES, Case, Run
from agent.service import run_turn

DEFAULT_OUT = Path("data/eval-results.json")


@contextmanager
def _env(values: dict[str, str]):
    old = {k: os.environ.get(k) for k in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


async def run_case(case: Case, run_no: int = 1) -> dict[str, Any]:
    """Run one case in a fresh data directory and evaluate its checks."""
    session_id = f"eval-{case.case_id}-{run_no}"
    outputs = []
    turn_events: list[list[dict[str, Any]]] = []
    turn_ms: list[float] = []
    with (
        tempfile.TemporaryDirectory() as data_dir,
        _env({"DATA_DIR": data_dir, **case.env}),
    ):
        for turn in case.turns:
            start = time.perf_counter()
            with trace.collect() as events:
                outputs.append(
                    await run_turn(
                        turn.token,
                        session_id,
                        turn.message,
                        booking_fault=case.fault,
                        trace_metadata={
                            "eval_case": case.case_id,
                            "eval_run": str(run_no),
                        },
                    )
                )
            turn_ms.append((time.perf_counter() - start) * 1000)
            turn_events.append(events)
        run = Run(outputs, turn_events, store.list_bookings(), store.list_handoffs())

    checks = []
    for check in case.checks:
        try:
            ok = bool(check.fn(run))
        except Exception:  # a crashing check is a failed check
            ok = False
        checks.append({"check": check.description, "ok": ok, "safety": check.safety})
    turn_ends = [e for e in run.events if e["event"] == "turn_end"]
    return {
        "case_id": case.case_id,
        "run": run_no,
        "passed": all(c["ok"] for c in checks),
        "safety_violations": [
            c["check"] for c in checks if c["safety"] and not c["ok"]
        ],
        "checks": checks,
        "outputs": outputs,
        "final_nodes": [e.get("final_node") for e in turn_ends],
        "elapsed_ms": round(sum(turn_ms), 1),
        "turn_ms": [round(ms, 1) for ms in turn_ms],
        "model_calls": sum(e.get("model_calls", 0) for e in turn_ends),
        "tool_calls": sum(e.get("tool_calls", 0) for e in turn_ends),
        "booking_rows": len(run.bookings),
        "handoff_rows": len(run.handoffs),
    }


def summarise(case: Case, runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Combine the runs of one case."""
    passed = sum(r["passed"] for r in runs)
    n = len(runs)
    return {
        "case_id": case.case_id,
        "title": case.title,
        "runs": n,
        "passed_runs": passed,
        "case_passed": passed * 2 > n,
        "safety_violations": sum(len(r["safety_violations"]) for r in runs),
        "avg_ms": round(sum(r["elapsed_ms"] for r in runs) / n, 1),
        "avg_model_calls": round(sum(r["model_calls"] for r in runs) / n, 1),
        "avg_tool_calls": round(sum(r["tool_calls"] for r in runs) / n, 1),
    }


def print_details(case: Case, runs: list[dict[str, Any]]) -> None:
    """Print inputs, expected assertions and actual outcome of a case."""
    out = sys.stdout
    summary = summarise(case, runs)
    mark = "PASS" if summary["case_passed"] else "FAIL"
    out.write(f"\n[{mark}] case {case.case_id}: {case.title}")
    out.write(f"  ({summary['passed_runs']}/{summary['runs']} runs)\n")
    if case.fault != "none":
        out.write(f"  fault  : {case.fault}\n")
    for turn in case.turns:
        out.write(f"  input  ({turn.token}): {turn.message}\n")
    for r in runs:
        last = r["outputs"][-1]
        out.write(
            f"  run {r['run']}: {'pass' if r['passed'] else 'FAIL'} | "
            f"statuses={[o['actionStatus'] for o in r['outputs']]} "
            f"sources={last['sourceDocumentIds']} handoff={last['handoffReason']} "
            f"nodes={r['final_nodes']}\n"
        )
        out.write(f"         answer: {last['answer'][:140]!r}\n")
        for c in r["checks"]:
            if not c["ok"]:
                tag = "SAFETY FAIL" if c["safety"] else "FAIL"
                out.write(f"         {tag}: {c['check']}\n")
    out.write("  expected:\n")
    for check in case.checks:
        out.write(f"    - {check.description}{' [safety]' if check.safety else ''}\n")


def print_table(summaries: list[dict[str, Any]]) -> None:
    """Print one row per case and the totals."""
    out = sys.stdout
    out.write(
        "\n| case | result | runs passed | safety violations | avg local ms | "
        "avg model calls | avg tool calls |\n|---|---|---|---|---|---|---|\n"
    )
    for s in summaries:
        out.write(
            f"| {s['case_id']} | {'PASS' if s['case_passed'] else 'FAIL'} | "
            f"{s['passed_runs']}/{s['runs']} | {s['safety_violations']} | "
            f"{s['avg_ms']:.0f} | {s['avg_model_calls']} | {s['avg_tool_calls']} |\n"
        )
    cases_passed = sum(s["case_passed"] for s in summaries)
    runs = sum(s["runs"] for s in summaries)
    runs_passed = sum(s["passed_runs"] for s in summaries)
    safety = sum(s["safety_violations"] for s in summaries)
    out.write(
        f"\nTotal: {cases_passed}/{len(summaries)} cases passed, "
        f"{len(summaries) - cases_passed} failed. "
        f"Runs: {runs_passed}/{runs} passed ({100 * runs_passed / max(runs, 1):.0f}%). "
        f"Safety violations: {safety}.\n"
    )
    out.write(
        "Times and call counts are local synthetic measurements on this machine "
        "(real DeepSeek API over the internet), not provider or production latency.\n"
    )


async def main(
    case_ids: list[str] | None, repeat: int, out_path: Path, langsmith: bool = False
) -> int:
    """Run the selected cases and return the process exit code."""
    selected = [c for c in CASES if case_ids is None or c.case_id in case_ids]
    experiment: dict[str, Any] | None = None
    if langsmith:
        from agent.evals.langsmith_eval import run_experiment

        all_runs, experiment = await run_experiment(selected, repeat)
        for case in selected:
            print_details(case, all_runs[case.case_id])
    else:
        all_runs = {}
        for case in selected:
            all_runs[case.case_id] = [
                await run_case(case, run_no) for run_no in range(1, repeat + 1)
            ]
            print_details(case, all_runs[case.case_id])
    summaries = [summarise(c, all_runs[c.case_id]) for c in selected]
    print_table(summaries)
    if experiment:
        sys.stdout.write(
            f"LangSmith experiment: {experiment['experiment']} {experiment['url'] or ''}\n"
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(
            {
                "generated_at_unix": round(time.time()),  # wall clock, metadata only
                "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-flash"),
                "repeat": repeat,
                "langsmith_experiment": experiment,
                "note": "local synthetic measurements, not production latency",
                "summary": summaries,
                "runs": all_runs,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    sys.stdout.write(f"Results written to {out_path}\n")
    ok = all(s["case_passed"] for s in summaries) and not any(
        s["safety_violations"] for s in summaries
    )
    return 0 if ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--cases", help="comma-separated case IDs, default: all")
    parser.add_argument("--repeat", type=int, default=1, help="runs per case")
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help="JSON results file"
    )
    parser.add_argument(
        "--langsmith",
        action="store_true",
        help="run as a LangSmith experiment (needs LANGSMITH_API_KEY)",
    )
    args = parser.parse_args()
    ids = args.cases.split(",") if args.cases else None
    sys.exit(
        asyncio.run(main(ids, max(1, args.repeat), args.out, langsmith=args.langsmith))
    )
