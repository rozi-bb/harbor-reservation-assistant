import pytest
from langchain.agents.middleware import ToolCallRequest
from langchain.tools import ToolRuntime
from langchain_core.messages import ToolMessage

from agent import trace
from agent.state import AgentContext
from agent.tools import search_policy, tool_guard

pytestmark = pytest.mark.anyio

CTX_A = AgentContext(tenant_id="A", venue_ids=("A1", "A2"), today="2026-11-27")


def make_request(name: str, args: dict) -> ToolCallRequest:
    runtime = ToolRuntime(
        state={},
        context=CTX_A,
        config={},
        stream_writer=lambda _: None,
        tool_call_id="call-1",
        store=None,
    )
    call = {"name": name, "args": args, "id": "call-1", "type": "tool_call"}
    return ToolCallRequest(
        tool_call=call, tool=search_policy, state={}, runtime=runtime
    )


class SpyHandler:
    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self, request: ToolCallRequest) -> ToolMessage:
        self.calls += 1
        return ToolMessage(
            content="ok", tool_call_id="call-1", artifact={"KB-A1#2": "x"}
        )


async def test_guard_blocks_other_tenant_venue_before_retrieval() -> None:
    handler = SpyHandler()
    with trace.collect() as events:
        result = await tool_guard.awrap_tool_call(
            make_request("search_policy", {"venue_id": "B1", "query": "staff PIN"}),
            handler,
        )
    assert handler.calls == 0
    assert isinstance(result, ToolMessage) and result.status == "error"
    assert [e["event"] for e in events] == ["tool_blocked"]
    assert events[0]["reason"] == "venue_out_of_scope"


async def test_guard_blocks_unknown_tool() -> None:
    handler = SpyHandler()
    result = await tool_guard.awrap_tool_call(
        make_request("createBooking", {"requestId": "r1"}), handler
    )
    assert handler.calls == 0
    assert result.status == "error"


async def test_guard_allows_in_scope_search() -> None:
    handler = SpyHandler()
    with trace.collect() as events:
        await tool_guard.awrap_tool_call(
            make_request("search_policy", {"venue_id": "A1", "query": "dinner"}),
            handler,
        )
    assert handler.calls == 1
    assert events[-1]["event"] == "tool_called" and events[-1]["hits"] == 1


async def test_search_policy_returns_ids_as_artifact() -> None:
    runtime = make_request("search_policy", {}).runtime
    content, artifact = await search_policy.coroutine("A1", "dinner time", runtime)
    assert "KB-A1#2" in artifact
    assert content.startswith('<retrieved venue="A1">')


async def test_search_policy_refuses_out_of_scope_venue_itself() -> None:
    runtime = make_request("search_policy", {}).runtime
    content, artifact = await search_policy.coroutine("B1", "closed", runtime)
    assert artifact == {}
    assert content.startswith("Error")


async def test_search_policy_not_found() -> None:
    runtime = make_request("search_policy", {}).runtime
    content, artifact = await search_policy.coroutine("A1", "dogs", runtime)
    assert artifact == {} and content.startswith("NOT_FOUND")
