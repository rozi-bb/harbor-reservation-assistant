import pytest

from agent import nodes, store, trace

VALID_ARGS = {
    "venue_id": "A1",
    "date": "2026-11-27",
    "time": "19:00",
    "party_size": 2,
    "guest_alias": "Sam",
    "language": "en",
}


@pytest.fixture(autouse=True)
def fresh_data_dir(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


def run_proposal(args: dict) -> tuple[list[str], dict]:
    """Run tool_gate -> ... -> terminal node; return the path and final state."""
    state: dict = {
        "venue_ids": ["A1", "A2"],
        "tenant_id": "A",
        "language": args.get("language", "en"),
        "proposal": {"tool": "propose_booking", "args": args},
    }
    path = ["tool_gate"]
    state.update(nodes.tool_gate(state))
    nxt = nodes.route_after_gate(state)
    if nxt == "check_slot":
        path.append(nxt)
        state.update(nodes.check_slot(state))
        nxt = nodes.route_after_slot(state)
    if nxt == "handoff_staff":
        path.append(nxt)
        state.update(nodes.handoff_staff(state))
        return path, state
    path.append(nxt)
    state.update(getattr(nodes, nxt)(state))
    return path, state


def test_valid_proposal_makes_a_pending_offer_without_writing() -> None:
    path, state = run_proposal(VALID_ARGS)
    assert path == ["tool_gate", "check_slot", "make_offer"]
    offer = state["offer"]
    assert offer["status"] == "pending" and offer["slot_id"] == "slot-1"
    assert offer["fields_hash"] == nodes.fields_hash(offer["request_id"], offer)
    assert state["output"]["actionStatus"] == "offered"
    for value in ("Harbor North", "2026-11-27", "19:00", "2", "Sam"):
        assert value in state["output"]["answer"]
    assert store.list_bookings() == []


def test_each_offer_gets_a_new_request_id() -> None:
    _, first = run_proposal(VALID_ARGS)
    _, second = run_proposal(VALID_ARGS)
    assert first["offer"]["request_id"] != second["offer"]["request_id"]
    assert first["offer"]["fields_hash"] != second["offer"]["fields_hash"]


def test_unavailable_slot() -> None:
    path, state = run_proposal({**VALID_ARGS, "time": "20:00"})
    assert path == ["tool_gate", "check_slot", "reject_booking"]
    assert state["output"]["actionStatus"] == "unavailable"
    assert "offer" not in state


def test_missing_party_size_asks_for_it() -> None:
    path, state = run_proposal({**VALID_ARGS, "party_size": None})
    assert path == ["tool_gate", "reject_booking"]
    assert state["output"]["actionStatus"] == "needs_info"
    assert "guests" in state["output"]["answer"]


def test_party_too_large_goes_to_handoff_without_slot_check() -> None:
    with trace.collect() as events:
        path, state = run_proposal({**VALID_ARGS, "party_size": 8})
    assert path == ["tool_gate", "handoff_staff"]
    assert state["output"]["actionStatus"] == "handoff"
    assert state["output"]["handoffReason"] == "party_above_limit"
    assert not any(e.get("tool") == "find_availability" for e in events)
    assert store.list_bookings() == []
    assert [h["reason"] for h in store.list_handoffs()] == ["party_above_limit"]


def test_other_tenant_venue_is_rejected_before_any_tool() -> None:
    with trace.collect() as events:
        path, state = run_proposal({**VALID_ARGS, "venue_id": "B1"})
    assert path == ["tool_gate", "reject_booking"]
    assert state["output"]["actionStatus"] == "rejected"
    assert not any(e["event"] == "tool_called" for e in events)


def test_indonesian_offer() -> None:
    _, state = run_proposal({**VALID_ARGS, "language": "id"})
    assert state["output"]["answer"].startswith("Ini booking")
    assert state["offer"]["language"] == "id"


class ProposingAgent:
    """Fake agent whose loop ends on a propose_booking call (return_direct)."""

    def __init__(self, args: dict) -> None:
        self.args = args

    async def ainvoke(self, payload: dict, **_) -> dict:
        from langchain_core.messages import AIMessage, ToolMessage

        call = {"name": "propose_booking", "args": self.args, "id": "c1"}
        return {
            "messages": [
                *payload["messages"],
                AIMessage("", tool_calls=[call]),
                ToolMessage(
                    "Proposal received.", tool_call_id="c1", name="propose_booking"
                ),
            ]
        }


@pytest.mark.anyio
async def test_agent_node_hands_the_proposal_to_the_gate(monkeypatch) -> None:
    monkeypatch.setattr(nodes, "get_agent", lambda: ProposingAgent(VALID_ARGS))
    update = await nodes.agent({"messages": [], "tenant_id": "A", "venue_ids": ["A1"]})
    assert update["proposal"] == {"tool": "propose_booking", "args": VALID_ARGS}
    assert update["draft"] is None
    assert nodes.route_after_agent(update) == "tool_gate"
