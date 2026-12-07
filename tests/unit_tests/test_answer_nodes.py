from langchain_core.messages import AIMessage, HumanMessage

from agent.nodes import (
    DONT_KNOW_ANSWER,
    DONT_KNOW_ANSWERS,
    dont_know,
    respond,
    route_after_verify,
    verify_citations,
)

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


def test_dont_know_follows_reply_language() -> None:
    out = run_answer_path(
        {
            "kind": "cannot_answer",
            "answer": "Tidak tahu.",
            "citations": [],
            "language": "id",
        }
    )
    assert out["output"]["answer"] == DONT_KNOW_ANSWERS["id"]


def test_missing_draft_goes_to_dont_know() -> None:
    assert run_answer_path(None)["node"] == "dont_know"
