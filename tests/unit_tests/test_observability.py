"""Server trace redaction: no guest text reaches LangSmith, numbers stay."""

from __future__ import annotations

import langsmith
import pytest

from agent import observability
from agent.observability import REDACTED, redact


def test_redact_hides_message_text_and_guest_fields() -> None:
    payload = {
        "messages": [
            {"type": "human", "content": "Book Harbor North for Sam, phone 555"},
            {
                "type": "ai",
                "content": "",
                "tool_calls": [
                    {
                        "name": "propose_booking",
                        "args": {"guest_alias": "Sam", "party_size": 2},
                    }
                ],
            },
        ],
        "draft": {"answer": "Dinner is 18:00-22:00", "citations": ["KB-A1-s2"]},
    }
    out = redact(payload)
    text = repr(out)
    assert "Sam" not in text
    assert "555" not in text
    assert "18:00" not in text
    assert out["messages"][0]["content"] == REDACTED
    assert out["messages"][1]["tool_calls"][0]["name"] == "propose_booking"
    assert out["messages"][1]["tool_calls"][0]["args"]["party_size"] == 2


def test_redact_keeps_numbers_and_status_fields() -> None:
    payload = {
        "output": {
            "actionStatus": "booked",
            "handoffReason": None,
            "answer": "Booked as booking-1",
        },
        "usage_metadata": {"input_tokens": 812, "output_tokens": 64},
        "response_metadata": {"model_name": "deepseek-flash", "finish_reason": "stop"},
        "flag": True,
    }
    out = redact(payload)
    assert out["output"]["actionStatus"] == "booked"
    assert out["output"]["answer"] == REDACTED
    assert out["usage_metadata"] == {"input_tokens": 812, "output_tokens": 64}
    assert out["response_metadata"]["model_name"] == "deepseek-flash"
    assert out["flag"] is True


def test_redact_hides_unknown_objects() -> None:
    class Message:
        content = "secret guest text"

    assert redact({"x": Message()}) == {"x": REDACTED}


def test_configure_does_nothing_without_redact_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []
    monkeypatch.delenv("LANGSMITH_REDACT", raising=False)
    monkeypatch.setattr(langsmith, "configure", lambda **kw: calls.append(kw))
    observability.configure_langsmith()
    assert calls == []


def test_configure_installs_redacting_client(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict] = []
    client_kwargs: dict = {}

    def fake_client(**kwargs: object) -> str:
        client_kwargs.update(kwargs)
        return "client"

    monkeypatch.setenv("LANGSMITH_REDACT", "true")
    monkeypatch.setattr(langsmith, "Client", fake_client)
    monkeypatch.setattr(langsmith, "configure", lambda **kw: calls.append(kw))
    observability.configure_langsmith()
    assert calls == [{"client": "client"}]
    for hide in (client_kwargs["hide_inputs"], client_kwargs["hide_outputs"]):
        hidden = hide({"messages": [{"content": "hi, I'm Sam"}]})
        assert "Sam" not in repr(hidden)
        assert hide({}) == {}
