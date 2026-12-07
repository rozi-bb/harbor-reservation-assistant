"""Minimal trace events as JSON lines.

Only allowlisted fields are kept, and string values are capped, so message
text, tokens and keys cannot be emitted. The eval runner collects the same
events in memory with ``collect()``.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

logger = logging.getLogger("agent.trace")

ALLOWED: dict[str, frozenset[str]] = {
    "turn_start": frozenset({"tenant", "thread", "route"}),
    "agent_run": frozenset({"model_calls", "tool_calls", "ms", "outcome"}),
    "reply_retry": frozenset({"outcome"}),
    "tool_called": frozenset({"tool", "venue", "status", "hits", "ms"}),
    "tool_blocked": frozenset({"tool", "venue", "reason"}),
    "gate_result": frozenset({"status", "reason"}),
    "citation_check": frozenset({"ok", "reason", "kind", "doc_ids"}),
    "booking_write": frozenset({"status", "fault"}),
    "readback": frozenset({"status"}),
    "handoff": frozenset({"reason"}),
    "turn_end": frozenset(
        {
            "tenant",
            "thread",
            "actionStatus",
            "final_node",
            "ms",
            "model_calls",
            "tool_calls",
        }
    ),
}
_MAX_STR = 40

_sinks: ContextVar[tuple[list[dict[str, Any]], ...]] = ContextVar(
    "trace_sinks", default=()
)


def _clean(value: Any) -> Any:
    if isinstance(value, bool | int | float) or value is None:
        return value
    if isinstance(value, str):
        return value[:_MAX_STR]
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value][:10]
    return str(type(value).__name__)


def emit(event: str, **fields: Any) -> dict[str, Any]:
    """Record one trace event. Unknown events and fields are dropped."""
    allowed = ALLOWED.get(event)
    if allowed is None:
        raise ValueError(f"unknown trace event: {event}")
    record = {
        "event": event,
        **{k: _clean(v) for k, v in fields.items() if k in allowed},
    }
    logger.info(json.dumps(record, sort_keys=True))
    for sink in _sinks.get():
        sink.append(record)
    return record


@contextmanager
def collect() -> Iterator[list[dict[str, Any]]]:
    """Collect events emitted inside the block. Blocks can be nested."""
    events: list[dict[str, Any]] = []
    token = _sinks.set((*_sinks.get(), events))
    try:
        yield events
    finally:
        _sinks.reset(token)


def thread_ref(tenant_id: str, session_id: str) -> str:
    """Return a log-safe thread reference: tenant plus a short hash of the sessionId."""
    digest = hashlib.sha256(session_id.encode()).hexdigest()[:8]
    return f"{tenant_id}:{digest}"
