"""Chat history for the Chainlit sidebar, in its own SQLite file.

Chainlit shows the conversation list on the left only when a data layer is
set. We use Chainlit's SQLAlchemy data layer on ``data/chainlit.db``
(separate from ``app.db`` and the LangGraph checkpoints). The tables follow
the columns that layer writes; ``ensure_schema`` creates them if missing.

The file holds the chat text the guest sees, as application data for the
history list. It is not a log or a trace, and the reset command deletes it.
"""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
from pathlib import Path
from typing import Any

from agent.config import get_settings

# Chainlit's SQLAlchemy data layer quotes camelCase column names, so we do too.
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    "id" TEXT PRIMARY KEY,
    "identifier" TEXT NOT NULL UNIQUE,
    "metadata" TEXT NOT NULL,
    "createdAt" TEXT
);
CREATE TABLE IF NOT EXISTS threads (
    "id" TEXT PRIMARY KEY,
    "createdAt" TEXT,
    "name" TEXT,
    "userId" TEXT,
    "userIdentifier" TEXT,
    "tags" TEXT,
    "metadata" TEXT,
    FOREIGN KEY ("userId") REFERENCES users("id") ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS steps (
    "id" TEXT PRIMARY KEY,
    "name" TEXT NOT NULL,
    "type" TEXT NOT NULL,
    "threadId" TEXT NOT NULL,
    "parentId" TEXT,
    "command" TEXT,
    "modes" TEXT,
    "streaming" BOOLEAN NOT NULL,
    "waitForAnswer" BOOLEAN,
    "isError" BOOLEAN,
    "metadata" TEXT,
    "tags" TEXT,
    "input" TEXT,
    "output" TEXT,
    "createdAt" TEXT,
    "start" TEXT,
    "end" TEXT,
    "generation" TEXT,
    "showInput" TEXT,
    "defaultOpen" BOOLEAN,
    "autoCollapse" BOOLEAN,
    "language" TEXT,
    "icon" TEXT,
    "feedback" TEXT,
    FOREIGN KEY ("threadId") REFERENCES threads("id") ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS elements (
    "id" TEXT PRIMARY KEY,
    "threadId" TEXT,
    "type" TEXT,
    "chainlitKey" TEXT,
    "path" TEXT,
    "url" TEXT,
    "objectKey" TEXT,
    "name" TEXT NOT NULL,
    "display" TEXT,
    "size" TEXT,
    "language" TEXT,
    "page" INTEGER,
    "props" TEXT,
    "autoPlay" BOOLEAN,
    "playerConfig" TEXT,
    "forId" TEXT,
    "mime" TEXT,
    FOREIGN KEY ("threadId") REFERENCES threads("id") ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS feedbacks (
    "id" TEXT PRIMARY KEY,
    "forId" TEXT NOT NULL,
    "threadId" TEXT,
    "value" INTEGER NOT NULL,
    "comment" TEXT,
    FOREIGN KEY ("threadId") REFERENCES threads("id") ON DELETE CASCADE
);
"""

_SESSION_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def history_db() -> Path:
    """Path of the chat history file (inside ``DATA_DIR``)."""
    return get_settings().data_dir / "chainlit.db"


def ensure_schema(path: Path | None = None) -> Path:
    """Create the history tables if they do not exist yet; return the file path."""
    path = path or history_db()
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA)
    return path


def new_session_id() -> str:
    """Return a fresh sessionId for a new chat."""
    return f"guest-{secrets.token_hex(3)}"


def session_id_from_thread(thread: dict[str, Any]) -> str:
    """Return the sessionId saved in a resumed thread, or a fresh one.

    The UI keeps ``session_id`` in the Chainlit user session, which Chainlit
    saves as thread metadata. Anything missing or malformed gets a new
    sessionId: a resumed thread never inherits authority, only its own key.
    """
    metadata = thread.get("metadata") or {}
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except json.JSONDecodeError:
            metadata = {}
    value = metadata.get("session_id") if isinstance(metadata, dict) else None
    if isinstance(value, str) and _SESSION_ID.match(value):
        return value
    return new_session_id()


def data_layer() -> Any:
    """Build Chainlit's SQLAlchemy data layer on the history file."""
    from chainlit.data.sql_alchemy import SQLAlchemyDataLayer

    path = ensure_schema()
    return SQLAlchemyDataLayer(conninfo=f"sqlite+aiosqlite:///{path.resolve()}")
