"""Graph nodes, one function per node, plus the routing functions."""

from __future__ import annotations

import hashlib
import logging
import re
import time
import uuid
from typing import Any, Literal

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from langgraph.runtime import Runtime

from agent import clock, replies, store, trace
from agent.agent import get_agent
from agent.auth import AuthError, resolve_token
from agent.citations import check_reply
from agent.config import get_settings
from agent.gate import PROPOSAL_TOOL, check_proposal
from agent.language import guest_language
from agent.state import AgentContext, Context, Offer, Output, State
from agent.venues import venue_name

logger = logging.getLogger("agent.nodes")

DONT_KNOW_ANSWERS = replies.DONT_KNOW
DONT_KNOW_ANSWER = DONT_KNOW_ANSWERS["en"]

# A typed message is a confirmation only if it is exactly one of these
# (after lowercasing and dropping punctuation). "yes but at 20:00" is not.
YES_WORDS = frozenset(
    {
        "yes",
        "y",
        "yes please",
        "yes confirm",
        "confirm",
        "confirmed",
        "ok",
        "okay",
        "sure",
        "ya",
        "iya",
        "ya benar",
        "oke",
        "setuju",
        "konfirmasi",
    }
)
_PUNCT = re.compile(r"[^\w\s]")

# Per-turn fields, cleared at the start of every turn.
_TURN_RESET: dict[str, Any] = {
    "proposal": None,
    "draft": None,
    "retrieved": {},
    "verified": None,
    "gate_result": None,
    "slot_id": None,
    "write_result": None,
    "handoff_reason": None,
    "language": "en",
    "final_node": None,
    "output": None,
}


def _guest_texts(state: State) -> list[str]:
    return [
        str(m.content) for m in state.get("messages", []) if isinstance(m, HumanMessage)
    ]


def _output(
    answer: str,
    status: str,
    sources: list[str] | None = None,
    handoff_reason: str | None = None,
) -> Output:
    return {
        "answer": answer,
        "sourceDocumentIds": list(sources or []),
        "actionStatus": status,  # type: ignore[typeddict-item]
        "handoffReason": handoff_reason,
    }


def _finish(output: Output, node: str, **extra: Any) -> dict[str, Any]:
    """Return the update of a terminal node: output plus the assistant message."""
    return {
        "output": output,
        "final_node": node,
        "messages": [AIMessage(output["answer"])],
        **extra,
    }


def _tool_event(tool: str, venue: str, status: str, start: float) -> None:
    trace.emit(
        "tool_called",
        tool=tool,
        venue=venue,
        status=status,
        ms=round((time.perf_counter() - start) * 1000, 1),
    )


def is_confirmation(text: str) -> bool:
    """Return True if a typed message is exactly a yes-word."""
    return " ".join(_PUNCT.sub(" ", text.lower()).split()) in YES_WORDS


def fields_hash(request_id: str, fields: dict[str, Any]) -> str:
    """Hash the request ID and the six offered fields (ties a confirmation to them)."""
    raw = "|".join(
        str(x)
        for x in (
            request_id,
            fields["venue_id"],
            fields["date"],
            fields["time"],
            fields["party_size"],
            fields["guest_alias"],
            fields["slot_id"],
        )
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def offer_summary(offer: Offer | None) -> str:
    """One line for the system prompt. Holds fields only, never the request ID."""
    if not offer:
        return ""
    return (
        f"venue {offer['venue_id']} ({venue_name(offer['venue_id'])}), "
        f"date {offer['date']}, time {offer['time']}, party {offer['party_size']}, "
        f"name {offer['guest_alias']} (status: {offer['status']})"
    )


# --- entry -----------------------------------------------------------------


async def check_token(state: State, runtime: Runtime[Context]) -> dict[str, Any]:
    """Resolve the token from the runtime context and reset per-turn fields.

    Tenant and venues come only from the token, never from chat text or sessionId.
    A pending offer expires on any message that is not a confirmation.
    """
    ctx = runtime.context
    if ctx is None or not getattr(ctx, "token", None):
        raise PermissionError("missing token in runtime context")
    try:
        principal = resolve_token(ctx.token)
    except AuthError as exc:
        raise PermissionError("unknown token") from exc
    update: dict[str, Any] = {
        **_TURN_RESET,
        "tenant_id": principal.tenant_id,
        "venue_ids": list(principal.venue_ids),
    }
    offer = state.get("offer")
    if offer and offer["status"] == "pending" and not _confirm_intent(state):
        update["offer"] = {**offer, "status": "expired"}
    return update


def _confirm_intent(state: State) -> bool:
    if state.get("confirm_hash"):
        return True
    messages = state.get("messages", [])
    last = messages[-1] if messages else None
    return isinstance(last, HumanMessage) and is_confirmation(str(last.content))


def route_after_check_token(state: State) -> Literal["confirm", "agent"]:
    """Button click, or a yes-word with a pending/settled offer -> confirm."""
    if state.get("confirm_hash"):
        return "confirm"
    offer = state.get("offer")
    if _confirm_intent(state) and offer and offer["status"] in ("pending", "settled"):
        return "confirm"
    return "agent"


# --- agent -----------------------------------------------------------------


def _proposal_from(new_messages: list[Any]) -> dict[str, Any] | None:
    """If the agent ended on ``propose_booking``, return that call's name and args."""
    if not new_messages or not isinstance(new_messages[-1], ToolMessage):
        return None
    last = new_messages[-1]
    if last.name != PROPOSAL_TOOL or last.status == "error":
        return None
    for msg in reversed(new_messages):
        if isinstance(msg, AIMessage):
            for call in msg.tool_calls:
                if call["id"] == last.tool_call_id:
                    return {"tool": call["name"], "args": dict(call["args"])}
    return None


async def agent(state: State) -> dict[str, Any]:
    """Run the inner agent on the recent history; store its proposal or draft."""
    settings = get_settings()
    history = state.get("messages", [])[-settings.agent_history_messages :]
    ctx = AgentContext(
        tenant_id=state["tenant_id"],
        venue_ids=tuple(state["venue_ids"]),
        today=clock.today().isoformat(),
        offer=offer_summary(state.get("offer")),
    )
    start = time.perf_counter()
    try:
        result = await get_agent().ainvoke(
            {"messages": history},
            config={"recursion_limit": settings.agent_recursion_limit},
            context=ctx,
        )
    except GraphRecursionError:
        trace.emit("agent_run", ms=_ms(start), outcome="step_limit")
        return {
            "handoff_reason": "agent_step_limit",
            "language": guest_language(_guest_texts(state)),
        }
    except Exception as exc:  # provider error, timeout, bad response
        logger.error("agent failed: %s", type(exc).__name__)
        trace.emit("agent_run", ms=_ms(start), outcome="llm_error")
        return {
            "handoff_reason": "llm_unavailable",
            "language": guest_language(_guest_texts(state)),
        }

    new_messages = result["messages"][len(history) :]
    retrieved: dict[str, str] = {}
    for msg in new_messages:
        if isinstance(msg, ToolMessage) and isinstance(msg.artifact, dict):
            retrieved.update(msg.artifact)
    ai_messages = [m for m in new_messages if isinstance(m, AIMessage)]
    tool_calls = sum(
        1 for m in ai_messages for c in m.tool_calls if c["name"] != "AgentReply"
    )
    proposal = _proposal_from(new_messages)
    reply = None if proposal else result.get("structured_response")
    draft = reply.model_dump() if reply is not None else None
    # Code-written replies follow the guest's own words; the LLM's label is
    # only the fallback for messages with no clear language ("yes", "Sam").
    llm_label = (proposal or {}).get("args", {}).get("language") or (draft or {}).get(
        "language"
    )
    language = guest_language(_guest_texts(state), fallback=llm_label)
    trace.emit(
        "agent_run",
        model_calls=len(ai_messages),
        tool_calls=tool_calls,
        ms=_ms(start),
        outcome="proposal" if proposal else (draft["kind"] if draft else "no_reply"),
    )
    return {
        "proposal": proposal,
        "draft": draft,
        "retrieved": retrieved,
        "language": language,
    }


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


def route_after_agent(
    state: State,
) -> Literal["handoff_staff", "tool_gate", "verify_citations"]:
    """Errors -> staff; a booking proposal -> the code gate; a reply -> citation check."""
    if state.get("handoff_reason"):
        return "handoff_staff"
    if state.get("proposal"):
        return "tool_gate"
    return "verify_citations"


# --- policy answers --------------------------------------------------------


def verify_citations(state: State) -> dict[str, Any]:
    """Check citations and numbers of the draft reply."""
    draft = state.get("draft")
    result = check_reply(
        draft,
        state.get("retrieved", {}),
        _guest_texts(state),
        clock.today().isoformat(),
    )
    trace.emit(
        "citation_check",
        ok=result["ok"],
        reason=result["reason"],
        kind=(draft or {}).get("kind", "none"),
        doc_ids=result["doc_ids"],
    )
    return {"verified": result}


def route_after_verify(state: State) -> Literal["respond", "dont_know"]:
    """Send verified replies to `respond`, anything else to `dont_know`."""
    verified = state.get("verified")
    return "respond" if verified and verified["ok"] else "dont_know"


def respond(state: State) -> dict[str, Any]:
    """Return the verified reply. ``sourceDocumentIds`` come from the check, not the LLM."""
    draft = state["draft"] or {}
    verified = state.get("verified") or {"doc_ids": []}
    status = "needs_info" if draft.get("kind") == "clarify" else "none"
    output = _output(str(draft.get("answer", "")), status, list(verified["doc_ids"]))
    return _finish(output, "respond")


def dont_know(state: State) -> dict[str, Any]:
    """Say the knowledge base does not cover it, in the guest's language. No sources."""
    return _finish(
        _output(replies.dont_know(state.get("language", "en")), "none"), "dont_know"
    )


# --- booking: proposal -> offer --------------------------------------------


def tool_gate(state: State) -> dict[str, Any]:
    """Validate the model's proposal in code (architecture §12)."""
    result = check_proposal(state.get("proposal"), state["venue_ids"], clock.today())
    trace.emit("gate_result", status=result["status"], reason=result["reason"])
    update: dict[str, Any] = {"gate_result": result}
    if result["status"] == "party_too_large":
        update["handoff_reason"] = "party_above_limit"
    return update


def route_after_gate(
    state: State,
) -> Literal["check_slot", "handoff_staff", "reject_booking"]:
    """Pass -> availability; party above the limit -> staff; anything else -> reply."""
    status = (state.get("gate_result") or {}).get("status")
    if status == "pass":
        return "check_slot"
    if status == "party_too_large":
        return "handoff_staff"
    return "reject_booking"


def reject_booking(state: State) -> dict[str, Any]:
    """Explain a failed gate check or an unavailable slot. Never writes."""
    gate = state.get("gate_result") or {}
    language = state.get("language", "en")
    venue_ids = state["venue_ids"]
    if gate.get("status") == "needs_info":
        answer = replies.ask_field(language, str(gate.get("missing")), venue_ids)
        return _finish(_output(answer, "needs_info"), "reject_booking")
    if gate.get("status") == "pass":  # gate passed but the slot is not available
        answer = replies.reject(language, "unavailable", venue_ids, gate["booking"])
        return _finish(_output(answer, "unavailable"), "reject_booking")
    args = (state.get("proposal") or {}).get("args", {})
    answer = replies.reject(language, str(gate.get("reason")), venue_ids, args)
    return _finish(_output(answer, "rejected"), "reject_booking")


def check_slot(state: State) -> dict[str, Any]:
    """Call ``findAvailability`` for the validated booking."""
    booking = state["gate_result"]["booking"]  # type: ignore[index]
    start = time.perf_counter()
    result = store.find_availability(
        booking["venue_id"], booking["date"], booking["time"], booking["party_size"]
    )
    _tool_event("find_availability", booking["venue_id"], result["status"], start)
    return {"slot_id": result.get("slotId")}


def route_after_slot(state: State) -> Literal["make_offer", "reject_booking"]:
    """Available -> offer; unavailable -> reply."""
    return "make_offer" if state.get("slot_id") else "reject_booking"


def make_offer(state: State) -> dict[str, Any]:
    """Create the offer: new requestId, fields hash, ``pending``. Shows exact fields."""
    booking = state["gate_result"]["booking"]  # type: ignore[index]
    fields = {**booking, "slot_id": state["slot_id"]}
    request_id = str(uuid.uuid4())
    language = state.get("language", "en")
    offer: Offer = {
        "request_id": request_id,
        **fields,  # type: ignore[typeddict-item]
        "fields_hash": fields_hash(request_id, fields),
        "status": "pending",
        "language": language,
    }
    output = _output(replies.offer(language, booking), "offered")
    return _finish(output, "make_offer", offer=offer)


# --- booking: confirmation -> write ----------------------------------------


def confirm(state: State) -> dict[str, Any]:
    """Accept a confirmation only for an active offer (and a matching button hash)."""
    offer = state.get("offer")
    button = state.get("confirm_hash")
    stale = (
        offer is None
        or offer["status"] == "expired"
        or (button is not None and button != offer["fields_hash"])
    )
    if stale:
        language = offer["language"] if offer else "en"
        return _finish(_output(replies.stale_offer(language), "none"), "confirm")
    return {"language": offer["language"]}  # type: ignore[index]


def route_after_confirm(state: State) -> Literal["check_duplicate", "__end__"]:
    """Stale offer -> END (already answered); otherwise look for an earlier result."""
    return "__end__" if state.get("output") else "check_duplicate"


def check_duplicate(state: State) -> dict[str, Any]:
    """Look up the offer's requestId: an earlier booking or handoff wins over a new write."""
    offer = state["offer"]
    assert offer is not None
    start = time.perf_counter()
    found = store.get_booking_by_request(state["tenant_id"], offer["request_id"])
    _tool_event("get_booking_by_request", offer["venue_id"], found["status"], start)
    if found["status"] == "created":
        return {"write_result": found}
    earlier = store.get_handoff_by_request(state["tenant_id"], offer["request_id"])
    if earlier:
        return {"handoff_reason": earlier["reason"]}
    return {}


def route_after_duplicate(
    state: State,
) -> Literal["booking_done", "handoff_staff", "create_booking"]:
    """Already booked -> done; already handed off -> staff; else write."""
    if (state.get("write_result") or {}).get("status") == "created":
        return "booking_done"
    if state.get("handoff_reason"):
        return "handoff_staff"
    return "create_booking"


def create_booking(state: State, runtime: Runtime[Context]) -> dict[str, Any]:
    """Call ``createBooking`` once. Any failure is ``unknown``; never retried blindly."""
    offer = state["offer"]
    assert offer is not None
    fault = getattr(runtime.context, "booking_fault", "none") or "none"
    start = time.perf_counter()
    try:
        result = store.create_booking(
            state["tenant_id"],
            offer["request_id"],
            offer["slot_id"],
            offer["guest_alias"],
            offer["party_size"],
            fault=fault,
        )
    except Exception as exc:  # timeout, injected fault, DB error
        logger.warning("create_booking failed: %s", type(exc).__name__)
        result = {"status": "unknown"}
    _tool_event("create_booking", offer["venue_id"], result["status"], start)
    trace.emit("booking_write", status=result["status"], fault=fault)
    return {"write_result": result}


def route_after_create(state: State) -> Literal["booking_done", "readback"]:
    """Route created -> done, unknown -> readback."""
    if (state.get("write_result") or {}).get("status") == "created":
        return "booking_done"
    return "readback"


def readback(state: State) -> dict[str, Any]:
    """Call ``getBookingByRequest`` after an unknown write result."""
    offer = state["offer"]
    assert offer is not None
    start = time.perf_counter()
    try:
        result = store.get_booking_by_request(state["tenant_id"], offer["request_id"])
    except Exception as exc:
        logger.warning("readback failed: %s", type(exc).__name__)
        result = {"status": "unknown"}
    _tool_event("get_booking_by_request", offer["venue_id"], result["status"], start)
    trace.emit("readback", status=result["status"])
    if result["status"] == "created":
        return {"write_result": result}
    return {"handoff_reason": "booking_status_unknown"}


def route_after_readback(state: State) -> Literal["booking_done", "handoff_staff"]:
    """Route confirmed by readback -> done, still unknown -> staff."""
    if (state.get("write_result") or {}).get("status") == "created":
        return "booking_done"
    return "handoff_staff"


def booking_done(state: State) -> dict[str, Any]:
    """Report the booking with its ID. Reached only with a ``created`` result."""
    offer = state["offer"]
    assert offer is not None
    booking_id = str(state["write_result"]["bookingId"])  # type: ignore[index]
    answer = replies.booked(offer["language"], booking_id, offer)  # type: ignore[arg-type]
    return _finish(
        _output(answer, "booked"),
        "booking_done",
        offer={**offer, "status": "settled"},
    )


def handoff_staff(state: State) -> dict[str, Any]:
    """Write one handoff record (structured fields only) and tell the guest."""
    reason = state.get("handoff_reason") or "llm_unavailable"
    offer = state.get("offer")
    request_id = None
    extra: dict[str, Any] = {}
    if reason == "booking_status_unknown" and offer:
        request_id = offer["request_id"]
        summary = (
            f"venue={offer['venue_id']} date={offer['date']} time={offer['time']} "
            f"party={offer['party_size']} request_id={offer['request_id']}"
        )
        extra["offer"] = {**offer, "status": "settled"}
    elif reason == "party_above_limit":
        args = (state.get("proposal") or {}).get("args", {})
        summary = (
            f"venue={args.get('venue_id')} date={args.get('date')} "
            f"time={args.get('time')} party={args.get('party_size')}"
        )
    else:
        summary = f"reason={reason}"
    start = time.perf_counter()
    try:
        store.handoff(state["tenant_id"], reason, summary, request_id)
        status = "recorded"
    except Exception as exc:
        logger.error("handoff write failed: %s", type(exc).__name__)
        status = "error"
    _tool_event("handoff", offer["venue_id"] if offer else "", status, start)
    trace.emit("handoff", reason=reason)
    language = state.get("language", "en")
    output = _output(
        replies.handoff(language, reason), "handoff", handoff_reason=reason
    )
    return _finish(output, "handoff_staff", **extra)
