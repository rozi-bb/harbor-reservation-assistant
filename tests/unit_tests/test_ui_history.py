"""Chat history storage for the Chainlit sidebar (no network, no LLM)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from chainlit.types import Pagination, ThreadFilter
from chainlit.user import User

from agent import store, ui_history

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def fresh_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


def _tables(path: Path) -> set[str]:
    with sqlite3.connect(path) as conn:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        return {r[0] for r in rows}


def test_schema_is_created_and_can_be_created_again(tmp_path: Path) -> None:
    path = ui_history.ensure_schema()
    assert path == tmp_path / "chainlit.db"
    ui_history.ensure_schema()  # idempotent
    assert {"users", "threads", "steps", "elements", "feedbacks"} <= _tables(path)


async def test_threads_are_listed_per_user_only() -> None:
    layer = ui_history.data_layer()
    a = await layer.create_user(User(identifier="guest-a"))
    b = await layer.create_user(User(identifier="guest-b"))
    assert a is not None and b is not None
    await layer.update_thread(
        "thread-a", name="dinner", user_id=a.id, metadata={"session_id": "guest-111111"}
    )
    await layer.update_thread("thread-b", name="book", user_id=b.id)

    page = Pagination(first=20)
    listed_a = await layer.list_threads(page, ThreadFilter(userId=a.id))
    listed_b = await layer.list_threads(page, ThreadFilter(userId=b.id))
    assert [t["id"] for t in listed_a.data] == ["thread-a"]
    assert [t["id"] for t in listed_b.data] == ["thread-b"]
    assert await layer.get_thread_author("thread-a") == "guest-a"

    thread = await layer.get_thread("thread-a")
    assert thread is not None
    assert ui_history.session_id_from_thread(dict(thread)) == "guest-111111"


def test_resumed_thread_keeps_its_session_id() -> None:
    thread = {"id": "t1", "metadata": {"session_id": "guest-abc123"}}
    assert ui_history.session_id_from_thread(thread) == "guest-abc123"
    as_json = {"id": "t1", "metadata": '{"session_id": "demo-book"}'}
    assert ui_history.session_id_from_thread(as_json) == "demo-book"


@pytest.mark.parametrize(
    "metadata",
    [
        None,
        {},
        "not json",
        {"session_id": ""},
        {"session_id": "a b"},
        {"session_id": 7},
    ],
)
def test_missing_or_invalid_session_id_gets_a_fresh_one(metadata: object) -> None:
    session_id = ui_history.session_id_from_thread({"id": "t1", "metadata": metadata})
    assert session_id.startswith("guest-") and len(session_id) == 12


def test_new_session_ids_differ() -> None:
    assert ui_history.new_session_id() != ui_history.new_session_id()


def test_reset_clears_chat_history(tmp_path: Path) -> None:
    path = ui_history.ensure_schema()
    assert path.exists()
    store.reset()
    assert not (tmp_path / "chainlit.db").exists()
