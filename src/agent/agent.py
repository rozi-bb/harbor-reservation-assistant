"""The inner agent: LangChain ``create_agent`` with DeepSeek."""

from __future__ import annotations

import asyncio
import weakref
from collections.abc import Awaitable, Callable
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelRequest,
    ModelResponse,
    dynamic_prompt,
    wrap_model_call,
)
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import AIMessage, HumanMessage
from langchain_deepseek import ChatDeepSeek

from agent import trace
from agent.config import get_settings
from agent.prompts import build_system_prompt
from agent.state import AgentContext, AgentReply
from agent.tools import MODEL_TOOLS, tool_guard


@dynamic_prompt
def system_prompt(request: ModelRequest) -> str:
    """Build the system prompt from this turn's runtime context."""
    ctx: AgentContext = request.runtime.context
    return build_system_prompt(ctx.venue_ids, ctx.today, ctx.offer)


# Sent once when the model answered in plain text instead of calling a tool.
REPLY_REMINDER = (
    "Your last message was not delivered: every turn must end with a tool call. "
    "Send your reply again by calling AgentReply (or call another tool if needed)."
)


def _has_tool_call(response: ModelResponse) -> bool:
    return any(isinstance(m, AIMessage) and m.tool_calls for m in response.result)


@wrap_model_call
async def require_tool_call(
    request: ModelRequest,
    handler: Callable[[ModelRequest], Awaitable[ModelResponse]],
) -> ModelResponse:
    """Ask once more when the model replies in plain text without any tool call.

    ``create_agent`` already sends ``tool_choice="required"``, but DeepSeek
    sometimes still answers in plain text. Such a reply cannot be checked, so
    without a retry the guest gets "don't know". One retry only; if it fails
    again the plain reply is returned and the code still says "don't know".
    """
    response = await handler(request)
    if _has_tool_call(response):
        return response
    plain = next((m for m in response.result if isinstance(m, AIMessage)), None)
    retry = request.override(
        messages=[
            *request.messages,
            AIMessage(content=str(plain.content) if plain else ""),
            HumanMessage(content=REPLY_REMINDER),
        ]
    )
    second = await handler(retry)
    trace.emit("reply_retry", outcome="fixed" if _has_tool_call(second) else "failed")
    return second


_AGENTS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, Any] = (
    weakref.WeakKeyDictionary()
)


def get_agent() -> Any:
    """Return the agent for the running event loop, building it on first use.

    One agent per event loop, because the DeepSeek HTTP client is bound to the
    loop it was first used on (tests and the eval runner create new loops).
    """
    loop = asyncio.get_running_loop()
    if loop not in _AGENTS:
        _AGENTS[loop] = build_agent()
    return _AGENTS[loop]


def build_agent() -> Any:
    """Build the agent.

    Compiled with ``checkpointer=False`` so the inner loop (tool calls and
    retrieved text) is never persisted in the thread.
    """
    settings = get_settings()
    model = ChatDeepSeek(
        model=settings.deepseek_model,
        temperature=0,
        timeout=settings.llm_timeout_s,
        max_retries=1,
    )
    return create_agent(
        model=model,
        tools=MODEL_TOOLS,
        response_format=ToolStrategy(AgentReply),
        middleware=[system_prompt, require_tool_call, tool_guard],
        context_schema=AgentContext,
        checkpointer=False,
        name="policy_agent",
    )
