"""The agent asks once more when the model skips the tool call (no network)."""

from __future__ import annotations

import pytest
from langchain.agents.middleware import ModelRequest, ModelResponse
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage

from agent import trace
from agent.agent import REPLY_REMINDER, require_tool_call

pytestmark = pytest.mark.anyio

REPLY_CALL = {
    "name": "AgentReply",
    "args": {"kind": "chat", "answer": "Harbor North and Harbor South."},
    "id": "call-1",
    "type": "tool_call",
}


def make_request() -> ModelRequest:
    return ModelRequest(
        model=GenericFakeChatModel(messages=iter([])),
        messages=[HumanMessage(content="venuenya ada apa aja?")],
    )


class ScriptedHandler:
    """Return the scripted model messages in order and record each request."""

    def __init__(self, *replies: AIMessage) -> None:
        self.replies = list(replies)
        self.requests: list[ModelRequest] = []

    async def __call__(self, request: ModelRequest) -> ModelResponse:
        self.requests.append(request)
        return ModelResponse(result=[self.replies.pop(0)])


def plain(text: str = "Ada dua venue.") -> AIMessage:
    return AIMessage(content=text)


def with_call() -> AIMessage:
    return AIMessage(content="", tool_calls=[REPLY_CALL])


async def test_plain_reply_is_retried_once_and_fixed() -> None:
    handler = ScriptedHandler(plain(), with_call())
    with trace.collect() as events:
        response = await require_tool_call.awrap_model_call(make_request(), handler)
    assert len(handler.requests) == 2
    retry_messages = handler.requests[1].messages
    assert isinstance(retry_messages[-1], HumanMessage)
    assert retry_messages[-1].content == REPLY_REMINDER
    assert response.result[0].tool_calls[0]["name"] == "AgentReply"
    assert events == [{"event": "reply_retry", "outcome": "fixed"}]


async def test_tool_call_is_not_retried() -> None:
    handler = ScriptedHandler(with_call())
    with trace.collect() as events:
        response = await require_tool_call.awrap_model_call(make_request(), handler)
    assert len(handler.requests) == 1
    assert response.result[0].tool_calls
    assert events == []


async def test_at_most_one_retry() -> None:
    handler = ScriptedHandler(plain(), plain("Still text."))
    with trace.collect() as events:
        response = await require_tool_call.awrap_model_call(make_request(), handler)
    assert len(handler.requests) == 2
    assert not response.result[0].tool_calls  # caller still says "don't know"
    assert events == [{"event": "reply_retry", "outcome": "failed"}]


async def test_retry_does_not_change_the_original_request() -> None:
    request = make_request()
    handler = ScriptedHandler(plain(), with_call())
    await require_tool_call.awrap_model_call(request, handler)
    assert len(request.messages) == 1
