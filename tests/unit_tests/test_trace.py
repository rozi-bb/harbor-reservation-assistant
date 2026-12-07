import json
import logging

import pytest

from agent import trace


def test_unlisted_fields_are_dropped() -> None:
    record = trace.emit(
        "turn_end",
        actionStatus="none",
        message="What is the staff PIN?",
        token="token-A",
        api_key="sk-secret",
    )
    assert set(record) == {"event", "actionStatus"}


def test_long_strings_are_capped() -> None:
    record = trace.emit("tool_called", tool="search_policy", venue="A1 " + "x" * 500)
    assert len(record["venue"]) <= 40


def test_unknown_event_rejected() -> None:
    with pytest.raises(ValueError):
        trace.emit("raw_conversation", text="hello")


def test_log_line_has_no_message_text(caplog) -> None:
    with caplog.at_level(logging.INFO, logger="agent.trace"):
        trace.emit(
            "turn_start",
            tenant="A",
            thread=trace.thread_ref("A", "my-session"),
            text="hi",
        )
    line = json.loads(caplog.records[-1].getMessage())
    assert "text" not in line
    assert "my-session" not in caplog.text


def test_nested_collectors_both_receive_events() -> None:
    with trace.collect() as outer:
        with trace.collect() as inner:
            trace.emit("handoff", reason="agent_step_limit")
    assert outer == inner == [{"event": "handoff", "reason": "agent_step_limit"}]
