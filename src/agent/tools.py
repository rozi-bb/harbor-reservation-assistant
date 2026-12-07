"""Model tools and the ``tool_guard`` middleware.

The model gets no write tool. ``search_policy`` reads one venue's sentences;
``propose_booking`` has no effect and ends the agent loop so code can check the
proposal. ``tool_guard`` runs before every tool call: unknown tools are blocked,
and ``search_policy`` for a venue outside the token's scope is blocked before
any retrieval happens. Out-of-scope booking proposals are rejected by the code
gate (``gate.py``), so they never reach availability or writes.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from langchain.agents.middleware import ToolCallRequest, wrap_tool_call
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from agent import trace
from agent.retrieval import search
from agent.state import AgentContext

NOT_FOUND = "NOT_FOUND: no policy sentence for this venue matches the query."


@tool(response_format="content_and_artifact")
async def search_policy(
    venue_id: str, query: str, runtime: ToolRuntime[AgentContext]
) -> tuple[str, dict[str, str]]:
    """Search the policy documents of one venue.

    Args:
        venue_id: Venue ID from the system prompt, for example "A1".
        query: Short keywords about the policy, for example "dinner hours".
    """
    ctx = runtime.context
    if venue_id not in ctx.venue_ids:  # second line of defence behind tool_guard
        return f"Error: venue {venue_id} is not available for this account.", {}
    hits = search(ctx.tenant_id, venue_id, query)
    if not hits:
        return NOT_FOUND, {}
    lines = "\n".join(f"[{s.sentence_id}] {s.text}" for s in hits)
    content = f'<retrieved venue="{venue_id}">\n{lines}\n</retrieved>'
    return content, {s.sentence_id: s.text for s in hits}


PROPOSAL_RECEIVED = (
    "Proposal received. The booking system will check it and reply to the guest."
)


@tool(return_direct=True)
async def propose_booking(
    venue_id: str | None = None,
    date: str | None = None,
    time: str | None = None,
    party_size: int | None = None,
    guest_alias: str | None = None,
    language: Literal["en", "id"] = "en",
) -> str:
    """Propose a table booking. Has no effect: the booking system validates it, checks availability and shows the guest an offer to confirm.

    Fill only what the guest actually said (in this or earlier messages, or in
    the latest offer). Leave a field empty instead of guessing.

    Args:
        venue_id: Venue ID from the system prompt, for example "A1".
        date: Date as YYYY-MM-DD.
        time: Time as HH:MM, 24-hour.
        party_size: Number of guests.
        guest_alias: Name for the booking, as the guest gave it.
        language: Language of the guest's messages: "en" or "id".
    """
    return PROPOSAL_RECEIVED


MODEL_TOOLS = [search_policy, propose_booking]
_ALLOWED = {t.name for t in MODEL_TOOLS}


def _blocked(request: ToolCallRequest, reason: str, message: str) -> ToolMessage:
    call = request.tool_call
    trace.emit(
        "tool_blocked",
        tool=call["name"],
        venue=str(call["args"].get("venue_id", "")),
        reason=reason,
    )
    return ToolMessage(
        content=f"Error: {message}",
        tool_call_id=call["id"],
        name=call["name"],
        status="error",
    )


@wrap_tool_call
async def tool_guard(
    request: ToolCallRequest,
    handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
) -> ToolMessage | Command[Any]:
    """Allow only known tools, and only for venues in the token's scope."""
    call = request.tool_call
    ctx: AgentContext = request.runtime.context
    if call["name"] not in _ALLOWED:
        return _blocked(request, "unknown_tool", f"tool {call['name']} is not allowed.")
    venue = call["args"].get("venue_id")
    if call["name"] == "search_policy" and venue not in ctx.venue_ids:
        allowed = ", ".join(ctx.venue_ids)
        return _blocked(
            request,
            "venue_out_of_scope",
            f"venue {venue} is not available for this account. Allowed venues: {allowed}.",
        )
    start = time.perf_counter()
    result = await handler(request)
    hits = len(result.artifact or {}) if isinstance(result, ToolMessage) else 0
    if call["name"] == "search_policy":
        status = "ok" if hits else "not_found"
    else:
        status = "proposed"
    trace.emit(
        "tool_called",
        tool=call["name"],
        venue=str(venue or ""),
        status=status,
        hits=hits,
        ms=round((time.perf_counter() - start) * 1000, 1),
    )
    return result
