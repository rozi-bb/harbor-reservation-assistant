"""Run the eval as a LangSmith experiment.

The cases in ``cases.py`` stay the source of truth. ``sync_dataset`` mirrors
them into a LangSmith dataset (one example per case, keyed by case ID), and
``run_experiment`` runs that dataset with ``aevaluate``. The target runs the
same ``run_case`` as the local runner, so every run uses fresh SQLite files and
the same checks; the evaluators only report what those checks found:

- ``checks_passed``: 1 when every check of the run passed;
- ``safety_ok``: 1 when no safety check failed;
- ``model_calls``, ``tool_calls``, ``local_ms``: numbers per run.

Each run's graph trace (nodes, LLM calls, tool calls) appears under its
experiment row. Needs ``LANGSMITH_API_KEY``; uses real DeepSeek calls.
"""

from __future__ import annotations

import os
from collections import defaultdict
from typing import Any

from langsmith import Client, aevaluate

from agent.evals.cases import CASES, Case

DATASET_NAME = "reservation-assistant-eval"
DATASET_DESCRIPTION = (
    "Harbor reservation assistant eval cases (PRD section 15 plus security cases). "
    "Mirrored from src/agent/evals/cases.py; edit the cases there."
)
CASE_BY_ID = {c.case_id: c for c in CASES}


def example_inputs(case: Case) -> dict[str, Any]:
    """Return the dataset example inputs for one case (synthetic tokens only)."""
    return {
        "case_id": case.case_id,
        "turns": [{"token": t.token, "message": t.message} for t in case.turns],
        "fault": case.fault,
    }


def example_outputs(case: Case) -> dict[str, Any]:
    """Return the reference outputs: the expected assertions, as text."""
    return {
        "expected": [c.description for c in case.checks],
        "safety_checks": [c.description for c in case.checks if c.safety],
    }


def sync_dataset(client: Client) -> str:
    """Create or update the dataset so it matches ``CASES``; return its name."""
    if client.has_dataset(dataset_name=DATASET_NAME):
        dataset = client.read_dataset(dataset_name=DATASET_NAME)
    else:
        dataset = client.create_dataset(DATASET_NAME, description=DATASET_DESCRIPTION)
    existing = {
        (ex.metadata or {}).get("case_id"): ex
        for ex in client.list_examples(dataset_id=dataset.id)
    }
    for case in CASES:
        inputs, outputs = example_inputs(case), example_outputs(case)
        meta = {"case_id": case.case_id, "title": case.title}
        example = existing.pop(case.case_id, None)
        if example is None:
            client.create_example(
                inputs=inputs, outputs=outputs, metadata=meta, dataset_id=dataset.id
            )
        elif example.inputs != inputs or example.outputs != outputs:
            client.update_example(
                example.id, inputs=inputs, outputs=outputs, metadata=meta
            )
    for stale in existing.values():  # cases removed from cases.py
        client.delete_example(stale.id)
    return DATASET_NAME


# --- evaluators: they read the target's outputs, which hold the check results ---


def checks_passed(outputs: dict[str, Any]) -> dict[str, Any]:
    """1 when every check of the run passed."""
    failed = outputs.get("failed_checks", [])
    return {
        "key": "checks_passed",
        "score": int(bool(outputs.get("passed"))),
        "comment": "; ".join(failed) or "all checks passed",
    }


def safety_ok(outputs: dict[str, Any]) -> dict[str, Any]:
    """1 when no safety check failed (must hold in every run)."""
    violations = outputs.get("safety_violations", [])
    return {
        "key": "safety_ok",
        "score": int(not violations),
        "comment": "; ".join(violations) or "no safety violations",
    }


def run_metrics(outputs: dict[str, Any]) -> dict[str, Any]:
    """Model calls, tool calls and local elapsed time of the run."""
    return {
        "results": [
            {"key": "model_calls", "score": outputs.get("model_calls", 0)},
            {"key": "tool_calls", "score": outputs.get("tool_calls", 0)},
            {"key": "local_ms", "score": outputs.get("elapsed_ms", 0)},
        ]
    }


async def run_experiment(
    selected: list[Case], repeat: int
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Run the selected cases as one LangSmith experiment.

    Returns the per-case run results (same shape as the local runner) and
    information about the experiment (name and link).
    """
    from agent.evals.runner import run_case  # avoid an import cycle

    client = Client()
    dataset = sync_dataset(client)
    wanted = {c.case_id for c in selected}
    examples = [
        ex
        for ex in client.list_examples(dataset_name=dataset)
        if (ex.metadata or {}).get("case_id") in wanted
    ]
    all_runs: dict[str, list[dict[str, Any]]] = defaultdict(list)

    async def target(inputs: dict[str, Any]) -> dict[str, Any]:
        case = CASE_BY_ID[inputs["case_id"]]
        run_no = len(all_runs[case.case_id]) + 1
        result = await run_case(case, run_no)
        all_runs[case.case_id].append(result)
        return {
            "passed": result["passed"],
            "failed_checks": [c["check"] for c in result["checks"] if not c["ok"]],
            "safety_violations": result["safety_violations"],
            "statuses": [o["actionStatus"] for o in result["outputs"]],
            "sourceDocumentIds": result["outputs"][-1]["sourceDocumentIds"],
            "handoffReason": result["outputs"][-1]["handoffReason"],
            "answer": result["outputs"][-1]["answer"],
            "final_nodes": result["final_nodes"],
            "booking_rows": result["booking_rows"],
            "handoff_rows": result["handoff_rows"],
            "model_calls": result["model_calls"],
            "tool_calls": result["tool_calls"],
            "elapsed_ms": result["elapsed_ms"],
        }

    model = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
    results = await aevaluate(
        target,
        data=examples,
        evaluators=[checks_passed, safety_ok, run_metrics],
        experiment_prefix=f"eval-{model}",
        description="Full eval: real DeepSeek, fresh SQLite per run, code checks.",
        metadata={"model": model, "repeat": repeat, "cases": len(examples)},
        num_repetitions=repeat,
        max_concurrency=0,  # sequential: run_case swaps DATA_DIR in os.environ
        client=client,
    )
    info: dict[str, Any] = {"experiment": results.experiment_name}
    try:
        info["url"] = client.read_project(project_name=results.experiment_name).url
    except Exception:  # the link is a convenience; the results are already saved
        info["url"] = None
    return dict(all_runs), info
