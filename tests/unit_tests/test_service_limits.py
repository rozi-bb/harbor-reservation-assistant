import pytest

from agent.service import run_turn

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def fresh_data_dir(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


async def test_long_message_is_refused_before_the_graph(
    monkeypatch, fake_agent
) -> None:
    monkeypatch.setenv("MAX_MESSAGE_CHARS", "20")
    out = await run_turn("token-A", "s1", "x" * 21)
    assert out["actionStatus"] == "rejected"
    assert fake_agent.calls == 0


async def test_turn_cap_per_thread(monkeypatch, fake_agent) -> None:
    monkeypatch.setenv("MAX_TURNS_PER_THREAD", "2")
    for _ in range(2):
        out = await run_turn("token-A", "s1", "hello")
        assert out["actionStatus"] == "none"
    out = await run_turn("token-A", "s1", "hello")
    assert out["actionStatus"] == "rejected"
    assert fake_agent.calls == 2
    # another thread is not affected
    assert (await run_turn("token-A", "s2", "hello"))["actionStatus"] == "none"


@pytest.mark.parametrize("session_id", ["", "a b", "x" * 65, "../etc"])
async def test_bad_session_id_is_refused(session_id, fake_agent) -> None:
    out = await run_turn("token-A", session_id, "hello")
    assert out["actionStatus"] == "rejected"
    assert fake_agent.calls == 0
