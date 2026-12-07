"""Guest-facing source line and reviewer details (display only)."""

from __future__ import annotations

from agent.state import Output
from agent.ui_format import details_markdown, source_line, with_sources


def _out(answer: str, sources: list[str], status: str = "none") -> Output:
    return {
        "answer": answer,
        "sourceDocumentIds": sources,
        "actionStatus": status,
        "handoffReason": None,
    }


def test_english_source_line() -> None:
    assert source_line(["KB-A1"], "en") == (
        "📄 Source: Harbor North policy (KB-A1), effective 1 Nov 2026"
    )


def test_indonesian_source_line() -> None:
    assert source_line(["KB-A2"], "id") == (
        "📄 Sumber: Kebijakan Harbor South (KB-A2), berlaku 1 Nov 2026"
    )


def test_two_sources_in_one_line() -> None:
    line = source_line(["KB-A1", "KB-A2"], "en")
    assert "Harbor North" in line and "Harbor South" in line
    assert line.count("📄") == 1


def test_no_sources_or_unknown_ids_give_no_line() -> None:
    assert source_line([], "en") == ""
    assert source_line(["KB-X9"], "en") == ""


def test_with_sources_follows_the_answer_language() -> None:
    en = with_sources(_out("Dinner at Harbor North is 18:00–22:00.", ["KB-A1"]))
    assert en.startswith("Dinner at Harbor North is 18:00–22:00.")
    assert "Source: Harbor North policy" in en
    id_ = with_sources(
        _out("Makan malam di Harbor North pukul 18:00–22:00.", ["KB-A1"])
    )
    assert "Sumber: Kebijakan Harbor North" in id_


def test_dont_know_has_no_source_line() -> None:
    text = "I'm sorry, I don't have that information in our venue policies."
    assert with_sources(_out(text, [])) == text


def test_details_are_a_readable_list_not_json() -> None:
    details = details_markdown(_out("x", ["KB-A1"]))
    assert "{" not in details and '"' not in details
    assert "`none`" in details and "KB-A1" in details and "–" in details
