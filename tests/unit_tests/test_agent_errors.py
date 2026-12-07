import pytest
from langchain_core.messages import HumanMessage
from langgraph.errors import GraphRecursionError

from agent import nodes, store
from agent.service import run_turn

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def fresh_data_dir(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


STATE = {"messages": [], "tenant_id": "A", "venue_ids": ["A1", "A2"]}


async def test_step_limit_routes_to_handoff(fake_agent) -> None:
    fake_agent.error = GraphRecursionError("too many steps")
    update = await nodes.agent(STATE)
    assert update == {"handoff_reason": "agent_step_limit", "language": "en"}
    assert nodes.route_after_agent(update) == "handoff_staff"


async def test_provider_error_routes_to_handoff(fake_agent) -> None:
    fake_agent.error = TimeoutError("provider timeout")
    update = await nodes.agent(STATE)
    assert update == {"handoff_reason": "llm_unavailable", "language": "en"}
    assert nodes.route_after_agent(update) == "handoff_staff"


async def test_error_handoff_follows_guest_language(fake_agent) -> None:
    fake_agent.error = TimeoutError("provider timeout")
    state = {**STATE, "messages": [HumanMessage("Jam berapa makan malam di sana?")]}
    update = await nodes.agent(state)
    assert update["language"] == "id"


@pytest.mark.parametrize(
    "error, reason",
    [
        (GraphRecursionError("x"), "agent_step_limit"),
        (ConnectionError("x"), "llm_unavailable"),
    ],
)
async def test_full_turn_ends_in_handoff_with_record(fake_agent, error, reason) -> None:
    fake_agent.error = error
    out = await run_turn("token-A", "s1", "What time is dinner at Harbor North?")
    assert out["actionStatus"] == "handoff"
    assert out["handoffReason"] == reason
    assert [h["reason"] for h in store.list_handoffs()] == [reason]
    assert store.list_bookings() == []
