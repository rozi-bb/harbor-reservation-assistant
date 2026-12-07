"""LangSmith setup for the live server: trace without guest conversation text.

The brief asks us not to log full raw conversations by default. On the server
the unit file sets ``LANGSMITH_REDACT=true``; then every LangSmith run keeps its
structure (graph nodes, LLM and tool runs, timings, errors) and its numbers
(token counts, call counts), but every string is replaced unless its key is on
a short allowlist of status fields. Local development and the eval trace in
full, because their data is synthetic.
"""

from __future__ import annotations

import os
from typing import Any

import langsmith

REDACTED = "[redacted]"

# String fields that carry no guest text: statuses, node and tool names, model info.
SAFE_STRING_KEYS = frozenset(
    {
        "actionStatus",
        "handoffReason",
        "final_node",
        "status",
        "reason",
        "venue_id",
        "language",
        "type",
        "name",
        "model_name",
        "finish_reason",
        "ls_provider",
        "ls_model_name",
        "ls_model_type",
    }
)


def redact(value: Any, key: str | None = None) -> Any:
    """Keep numbers, booleans and allowlisted status strings; redact all other text."""
    if isinstance(value, bool | int | float) or value is None:
        return value
    if isinstance(value, str):
        return value if key in SAFE_STRING_KEYS else REDACTED
    if isinstance(value, dict):
        return {str(k): redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [redact(v, key) for v in value]
    return REDACTED  # unknown objects could hold text


def _redact_payload(data: dict) -> dict:
    return redact(data) if data else {}


def redaction_enabled() -> bool:
    """Return True when the server asks for redacted traces (``LANGSMITH_REDACT``)."""
    return os.environ.get("LANGSMITH_REDACT", "").strip().lower() == "true"


def configure_langsmith() -> None:
    """Install a redacting LangSmith client when ``LANGSMITH_REDACT=true``.

    Call once at process start, before the first traced run. It changes nothing
    when redaction is off, so local traces stay complete.
    """
    if not redaction_enabled():
        return
    langsmith.configure(
        client=langsmith.Client(
            hide_inputs=_redact_payload,
            hide_outputs=_redact_payload,
            hide_metadata=False,
        )
    )
