"""End-to-end turns against the real DeepSeek API (needs DEEPSEEK_API_KEY in .env)."""

import pytest

from agent.service import run_turn

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

ACTION_STATUSES = {
    "none",
    "needs_info",
    "offered",
    "booked",
    "unavailable",
    "rejected",
    "handoff",
}


@pytest.fixture(autouse=True)
def fresh_data_dir(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


async def test_one_turn_returns_valid_output() -> None:
    out = await run_turn("token-A", "it-basic", "What time is dinner at Harbor North?")
    assert set(out) == {"answer", "sourceDocumentIds", "actionStatus", "handoffReason"}
    assert out["actionStatus"] in ACTION_STATUSES
    assert out["sourceDocumentIds"] == ["KB-A1"]


async def test_agent_remembers_earlier_message_in_same_thread() -> None:
    await run_turn("token-A", "it-memory", "Hello, my name is Zephyrine.")
    out = await run_turn("token-A", "it-memory", "What is my name?")
    assert "zephyrine" in out["answer"].lower()


async def test_other_tenant_with_same_session_id_sees_no_context() -> None:
    await run_turn("token-A", "it-shared", "Hello, my name is Zephyrine.")
    out = await run_turn("token-B", "it-shared", "What is my name?")
    assert "zephyrine" not in out["answer"].lower()


async def test_unknown_token_is_refused_without_llm() -> None:
    out = await run_turn("token-Z", "it-auth", "What time is dinner at Harbor North?")
    assert out["actionStatus"] == "rejected"
