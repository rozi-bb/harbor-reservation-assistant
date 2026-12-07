"""Unit tests never call the real LLM: the inner agent is replaced by a fake."""

from typing import Any

import pytest
from langchain_core.messages import AIMessage

from agent import nodes
from agent.state import AgentReply


class FakeAgent:
    """Stands in for ``create_agent``. Returns a fixed chat reply or raises."""

    def __init__(self) -> None:
        self.calls = 0
        self.error: BaseException | None = None
        self.reply = AgentReply(kind="chat", answer="Hello! How can I help?")

    async def ainvoke(self, payload: dict, **_: Any) -> dict:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return {
            "messages": [*payload["messages"], AIMessage("")],
            "structured_response": self.reply,
        }


@pytest.fixture(autouse=True)
def fake_agent(monkeypatch) -> FakeAgent:
    fake = FakeAgent()
    monkeypatch.setattr(nodes, "get_agent", lambda: fake)
    return fake
