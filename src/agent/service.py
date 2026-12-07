"""Single entry point for the UI and the eval runner: ``run_turn``."""

from __future__ import annotations

import re
import time

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent import trace
from agent.auth import AuthError, resolve_token
from agent.config import get_settings
from agent.graph import build_graph
from agent.state import BookingFault, Context, Offer, Output

_SESSION_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _refusal(answer: str) -> Output:
    return {
        "answer": answer,
        "sourceDocumentIds": [],
        "actionStatus": "rejected",
        "handoffReason": None,
    }


def thread_id_for(tenant_id: str, session_id: str) -> str:
    """Thread key. The tenant prefix keeps tenants apart; it grants no authority."""
    return f"{tenant_id}:{session_id}"


async def run_turn(
    token: str,
    session_id: str,
    message: str,
    confirm_hash: str | None = None,
    booking_fault: BookingFault = "none",
    trace_metadata: dict[str, str] | None = None,
) -> Output:
    """Run one guest turn and return the structured output."""
    output, _ = await run_turn_with_offer(
        token, session_id, message, confirm_hash, booking_fault, trace_metadata
    )
    return output


async def run_turn_with_offer(
    token: str,
    session_id: str,
    message: str,
    confirm_hash: str | None = None,
    booking_fault: BookingFault = "none",
    trace_metadata: dict[str, str] | None = None,
) -> tuple[Output, Offer | None]:
    """Run one guest turn; also return the thread's offer (the UI needs its hash).

    ``trace_metadata`` is added to the LangSmith run (the eval passes its case ID).
    It must never hold message text, tokens or keys.
    """
    try:
        principal = resolve_token(token)
    except AuthError:
        return _refusal("Unknown access token. Please use a valid token."), None
    if not _SESSION_ID.match(session_id or ""):
        return (
            _refusal("Invalid sessionId. Use 1-64 letters, digits, '.', '_' or '-'."),
            None,
        )
    if not message.strip() and confirm_hash is None:
        return _refusal("Please type a message."), None
    settings = get_settings()
    if len(message) > settings.max_message_chars:
        return (
            _refusal(
                f"Your message is too long. Please keep it under "
                f"{settings.max_message_chars} characters."
            ),
            None,
        )

    settings.data_dir.mkdir(parents=True, exist_ok=True)
    thread = thread_id_for(principal.tenant_id, session_id)
    ref = trace.thread_ref(principal.tenant_id, session_id)
    # Run name, tags and metadata label the LangSmith trace (when tracing is on).
    # Only IDs go here: never the token, message text or keys.
    config = {
        "configurable": {"thread_id": thread},
        "run_name": "reservation_turn",
        "tags": [f"tenant:{principal.tenant_id}"],
        "metadata": {
            "tenant_id": principal.tenant_id,
            "thread_ref": ref,
            "booking_fault": booking_fault,
            "confirm_button": confirm_hash is not None,
            **(trace_metadata or {}),
        },
    }
    start = time.perf_counter()

    with trace.collect() as events:
        async with AsyncSqliteSaver.from_conn_string(
            str(settings.checkpoint_db)
        ) as saver:
            graph = build_graph(saver)
            previous = await graph.aget_state(config)
            guest_turns = sum(
                isinstance(m, HumanMessage) for m in previous.values.get("messages", [])
            )
            if guest_turns >= settings.max_turns_per_thread:
                return (
                    _refusal(
                        "This conversation has reached its message limit. "
                        "Please start a new sessionId."
                    ),
                    None,
                )
            trace.emit("turn_start", tenant=principal.tenant_id, thread=ref)
            result = await graph.ainvoke(
                {"messages": [HumanMessage(message)], "confirm_hash": confirm_hash},
                config=config,
                context=Context(token=token, booking_fault=booking_fault),
            )
        output: Output = result["output"]
        trace.emit(
            "turn_end",
            tenant=principal.tenant_id,
            thread=ref,
            actionStatus=output["actionStatus"],
            final_node=result.get("final_node"),
            ms=round((time.perf_counter() - start) * 1000, 1),
            model_calls=sum(
                e.get("model_calls", 0) for e in events if e["event"] == "agent_run"
            ),
            tool_calls=sum(
                1 for e in events if e["event"] in ("tool_called", "tool_blocked")
            ),
        )
    return output, result.get("offer")
