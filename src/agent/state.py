"""Graph state, runtime context and output types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

ActionStatus = Literal[
    "none", "needs_info", "offered", "booked", "unavailable", "rejected", "handoff"
]
BookingFault = Literal["none", "lost_response", "not_saved"]
Language = Literal["en", "id"]


class Offer(TypedDict):
    """A booking offer shown to the guest and waiting for confirmation."""

    request_id: str
    venue_id: str
    date: str
    time: str
    party_size: int
    guest_alias: str
    slot_id: str
    fields_hash: str
    status: Literal["pending", "expired", "settled"]
    language: Language


class Output(TypedDict):
    """Structured output returned for every turn."""

    answer: str
    sourceDocumentIds: list[str]
    actionStatus: ActionStatus
    handoffReason: str | None


class GateResult(TypedDict):
    """Result of the booking gate."""

    status: Literal["pass", "needs_info", "rejected", "party_too_large"]
    reason: str
    missing: str | None
    booking: dict | None  # normalised booking fields when status == "pass"


class CitationResult(TypedDict):
    """Result of the citation and numeric check."""

    ok: bool
    reason: str
    doc_ids: list[str]


class AgentReply(BaseModel):
    """The agent's final reply for one turn."""

    kind: Literal["policy_answer", "clarify", "chat", "cannot_answer"] = Field(
        description=(
            "policy_answer: answers a venue policy question from retrieved sentences. "
            "clarify: asks the guest for one missing detail. "
            "chat: greeting or small talk with no policy facts. "
            "cannot_answer: the retrieved sentences do not answer the question."
        )
    )
    answer: str = Field(
        description="The reply shown to the guest, in the guest's language."
    )
    citations: list[str] = Field(
        default_factory=list,
        description="Sentence IDs such as KB-A1#2 that support a policy_answer.",
    )
    language: Literal["en", "id"] = Field(
        default="en",
        description="Language of the answer: en (English) or id (Indonesian).",
    )


class State(TypedDict, total=False):
    """Graph state. ``messages`` and ``offer`` persist across turns."""

    # persisted across turns (per thread)
    messages: Annotated[list[AnyMessage], add_messages]
    offer: Offer | None
    # input set by the UI button, None for typed messages
    confirm_hash: str | None
    # per turn, reset by check_token
    tenant_id: str
    venue_ids: list[str]
    proposal: dict | None
    draft: dict | None
    retrieved: dict[str, str]
    verified: CitationResult | None
    gate_result: GateResult | None
    slot_id: str | None
    write_result: dict | None
    handoff_reason: str | None
    language: Language
    final_node: str | None
    output: Output | None


@dataclass
class Context:
    """Runtime context set by the caller. Never written by the model."""

    token: str
    booking_fault: BookingFault = "none"


@dataclass
class AgentContext:
    """Runtime context for the inner ``create_agent`` loop."""

    tenant_id: str
    venue_ids: tuple[str, ...]
    today: str
    offer: str = ""  # one-line summary of the latest offer, empty if none
