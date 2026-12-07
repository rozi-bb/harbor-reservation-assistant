"""Settings read from environment variables.

Values are read on every call so tests and the eval runner can change them
(for example ``DATA_DIR`` per eval case) without reloading modules.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(override=False)

DEFAULT_APP_NOW = "2026-11-27T12:00:00+08:00"


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the assistant."""

    deepseek_model: str
    llm_timeout_s: float
    data_dir: Path
    app_now: str
    max_turns_per_thread: int
    max_message_chars: int
    agent_history_messages: int
    agent_recursion_limit: int

    @property
    def app_db(self) -> Path:
        """Path of the SQLite file for slots, bookings and handoffs."""
        return self.data_dir / "app.db"

    @property
    def checkpoint_db(self) -> Path:
        """Path of the SQLite file for LangGraph checkpoints."""
        return self.data_dir / "checkpoints.db"


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def get_settings() -> Settings:
    """Return the current settings from the environment."""
    return Settings(
        deepseek_model=os.environ.get("DEEPSEEK_MODEL", "deepseek-flash"),
        llm_timeout_s=float(os.environ.get("LLM_TIMEOUT_S", "30")),
        data_dir=Path(os.environ.get("DATA_DIR", "data")),
        app_now=os.environ.get("APP_NOW", DEFAULT_APP_NOW),
        max_turns_per_thread=_int("MAX_TURNS_PER_THREAD", 30),
        max_message_chars=_int("MAX_MESSAGE_CHARS", 500),
        agent_history_messages=_int("AGENT_HISTORY_MESSAGES", 10),
        agent_recursion_limit=_int("AGENT_RECURSION_LIMIT", 12),
    )
