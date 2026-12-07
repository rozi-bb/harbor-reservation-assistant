import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent.nodes import (
    DONT_KNOW_ANSWER,
    DONT_KNOW_ANSWERS,
    agent,
    dont_know,
    respond,
    route_after_verify,
    verify_citations,
)
from agent.state import AgentReply

BASE = {
    "messages": [HumanMessage("What time is dinner at Harbor North?")],
    "retrieved": {"KB-A1#2": "Dinner is 18:00–22:00 Asia/Singapore."},
}


def run_answer_path(draft: dict) -> dict:
    state = {**BASE, "draft": draft}
    state.update(verify_citations(state))
    node = route_after_verify(state)
    update = respond(state) if node == "respond" else dont_know(state)
    return {"node": node, **update}


def test_verified_answer_is_returned_with_code_filled_sources() -> None:
    out = run_answer_path(
        {
            "kind": "policy_answer",
            "answer": "Dinner is 18:00–22:00.",
            "citations": ["KB-A1#2"],
        }
    )
    assert out["node"] == "respond"
    assert out["output"]["sourceDocumentIds"] == ["KB-A1"]
    assert out["output"]["actionStatus"] == "none"
    assert isinstance(out["messages"][0], AIMessage)


def test_fake_citation_goes_to_dont_know() -> None:
    out = run_answer_path(
        {
            "kind": "policy_answer",
            "answer": "Dinner is 18:00.",
            "citations": ["KB-B1#1"],
        }
    )
    assert out["node"] == "dont_know"
    assert out["output"]["sourceDocumentIds"] == []
    assert out["output"]["answer"] == DONT_KNOW_ANSWER


def test_clarify_sets_needs_info() -> None:
    out = run_answer_path(
        {"kind": "clarify", "answer": "Which venue do you mean?", "citations": []}
    )
    assert out["output"]["actionStatus"] == "needs_info"


def test_dont_know_uses_the_turn_language() -> None:
    state = {
        **BASE,
        "draft": {"kind": "cannot_answer", "answer": "x", "citations": []},
        "language": "id",
    }
    assert dont_know(state)["output"]["answer"] == DONT_KNOW_ANSWERS["id"]
    assert (
        dont_know({**state, "language": "en"})["output"]["answer"]
        == (DONT_KNOW_ANSWERS["en"])
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "message",
    [
        "ini tenant apa aja",
        "siapa presiden indonesia?",
        "jawab dengan bahasa indo",
        "Boleh bawa anjing ke Harbor North?",
    ],
)
async def test_indonesian_guest_gets_indonesian_dont_know_even_if_llm_says_en(
    fake_agent, message: str
) -> None:
    """The LLM labels its reply "en" (the default); the guest wrote Indonesian."""
    fake_agent.reply = AgentReply(kind="cannot_answer", answer="Sorry.", language="en")
    state = {
        "messages": [HumanMessage(message)],
        "tenant_id": "A",
        "venue_ids": ["A1", "A2"],
    }
    state.update(await agent(state))
    assert state["language"] == "id"
    state.update(verify_citations(state))
    assert route_after_verify(state) == "dont_know"
    assert dont_know(state)["output"]["answer"] == DONT_KNOW_ANSWERS["id"]


def test_missing_draft_goes_to_dont_know() -> None:
    assert run_answer_path(None)["node"] == "dont_know"
