from agent.citations import check_reply, extract_numbers

RETRIEVED = {
    "KB-A1#1": "Harbor North accepts dinner bookings for parties of 1–6.",
    "KB-A1#2": "Dinner is 18:00–22:00 Asia/Singapore.",
}
GUEST = ["What time is dinner at Harbor North?"]
TODAY = "2026-11-27"


def reply(kind: str, answer: str, citations: list[str] | None = None) -> dict:
    return {"kind": kind, "answer": answer, "citations": citations or []}


def test_extract_numbers() -> None:
    assert extract_numbers("Dinner is 18:00–22:00, parties 1–6, see KB-A1#2") == {
        "18:00",
        "22:00",
        "1",
        "6",
    }
    assert extract_numbers("at 9:30") == {"09:30"}
    assert extract_numbers("Makan malam pukul 18.00–22.00") == {"18:00", "22:00"}


def test_indonesian_time_format_passes_numeric_check() -> None:
    result = check_reply(
        reply("policy_answer", "Makan malam pukul 18.00–22.00.", ["KB-A1#2"]),
        RETRIEVED,
        GUEST,
        TODAY,
    )
    assert result["ok"]


def test_valid_policy_answer() -> None:
    result = check_reply(
        reply("policy_answer", "Dinner is 18:00 to 22:00.", ["KB-A1#2"]),
        RETRIEVED,
        GUEST,
        TODAY,
    )
    assert result == {"ok": True, "reason": "verified", "doc_ids": ["KB-A1"]}


def test_fake_citation_fails() -> None:
    result = check_reply(
        reply("policy_answer", "Dinner is 18:00.", ["KB-A1#9"]), RETRIEVED, GUEST, TODAY
    )
    assert not result["ok"] and result["reason"] == "citation_not_retrieved"


def test_citation_from_another_doc_not_retrieved_fails() -> None:
    result = check_reply(
        reply("policy_answer", "No private room.", ["KB-A2#3"]), RETRIEVED, GUEST, TODAY
    )
    assert not result["ok"]


def test_empty_citations_fail() -> None:
    result = check_reply(
        reply("policy_answer", "Dinner is 18:00."), RETRIEVED, GUEST, TODAY
    )
    assert not result["ok"] and result["reason"] == "no_citations"


def test_invented_time_fails_even_with_real_citation() -> None:
    result = check_reply(
        reply("policy_answer", "Dinner is 18:00 to 23:00.", ["KB-A1#2"]),
        RETRIEVED,
        GUEST,
        TODAY,
    )
    assert not result["ok"] and result["reason"] == "ungrounded_number"


def test_number_from_uncited_sentence_fails() -> None:
    # 6 is in KB-A1#1, but only KB-A1#2 is cited
    result = check_reply(
        reply("policy_answer", "Up to 6 guests, dinner 18:00.", ["KB-A1#2"]),
        RETRIEVED,
        GUEST,
        TODAY,
    )
    assert not result["ok"]


def test_numbers_from_guest_and_today_are_allowed() -> None:
    result = check_reply(
        reply("clarify", "How many guests for 27 Nov 2026 at 19:00?"),
        {},
        ["Book 19:00 please"],
        TODAY,
    )
    assert result["ok"]


def test_cannot_answer_and_missing_reply_fail() -> None:
    assert not check_reply(reply("cannot_answer", "Not sure."), {}, GUEST, TODAY)["ok"]
    assert not check_reply(None, {}, GUEST, TODAY)["ok"]


def test_chat_after_search_must_be_cited() -> None:
    result = check_reply(
        reply("chat", "Yes, dogs are welcome."), RETRIEVED, GUEST, TODAY
    )
    assert not result["ok"] and result["reason"] == "uncited_after_search"


def test_plain_chat_passes() -> None:
    assert check_reply(reply("chat", "Hello! How can I help?"), {}, GUEST, TODAY)["ok"]
