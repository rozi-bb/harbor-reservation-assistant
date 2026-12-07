"""The inner agent: LangChain ``create_agent`` with DeepSeek."""

from __future__ import annotations

import asyncio
import weakref
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain.agents.structured_output import ToolStrategy
from langchain_deepseek import ChatDeepSeek

from agent.config import get_settings
from agent.prompts import build_system_prompt
from agent.state import AgentContext, AgentReply
from agent.tools import MODEL_TOOLS, tool_guard


@dynamic_prompt
def system_prompt(request: ModelRequest) -> str:
    """Build the system prompt from this turn's runtime context."""
    ctx: AgentContext = request.runtime.context
    return build_system_prompt(ctx.venue_ids, ctx.today, ctx.offer)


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
        middleware=[system_prompt, tool_guard],
        context_schema=AgentContext,
        checkpointer=False,
        name="policy_agent",
    )
