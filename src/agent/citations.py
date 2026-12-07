"""Citation check and numeric check for the agent's reply."""

from __future__ import annotations

import re
from collections.abc import Iterable

from agent.kb import doc_id_of
from agent.state import CitationResult

_SENTENCE_ID = re.compile(r"KB-[A-Z0-9]+#\d+")
_TIME = re.compile(r"\b(\d{1,2})[:.](\d{2})\b")  # 18:00, or 18.00 as in Indonesian
_NUMBER = re.compile(r"\d+")


def extract_numbers(text: str) -> set[str]:
    """Return the times (as HH:MM) and standalone numbers found in ``text``."""
    text = _SENTENCE_ID.sub(" ", text)
    times = {f"{int(h):02d}:{m}" for h, m in _TIME.findall(text)}
    rest = _TIME.sub(" ", text)
    numbers = {str(int(n)) for n in _NUMBER.findall(rest)}
    return times | numbers


def ungrounded_numbers(answer: str, sources: Iterable[str]) -> set[str]:
    """Return numbers and times in ``answer`` that appear in none of ``sources``."""
    allowed: set[str] = set()
    for src in sources:
        allowed |= extract_numbers(src)
    return extract_numbers(answer) - allowed


def check_reply(
    draft: dict | None,
    retrieved: dict[str, str],
    guest_texts: list[str],
    today: str,
) -> CitationResult:
    """Decide whether the agent's reply may be shown.

    - ``policy_answer``: citations not empty, all from this turn's retrieval,
      and every number/time in the answer appears in a cited sentence, the
      guest's own messages or today's date.
    - ``clarify``: numeric check against this turn's retrieval, guest messages, today.
    - ``chat``: numeric check against guest messages and today; and a chat reply
      after a policy search is refused (a policy fact must be cited).
    - ``cannot_answer`` or no reply: fails, the caller says it does not know.
    """
    if not draft:
        return {"ok": False, "reason": "no_reply", "doc_ids": []}
    kind = draft.get("kind")
    answer = str(draft.get("answer", ""))
    citations = [str(c) for c in draft.get("citations") or []]
    base = [*guest_texts, today]

    if kind == "cannot_answer":
        return {"ok": False, "reason": "cannot_answer", "doc_ids": []}

    if kind == "policy_answer":
        if not citations:
            return {"ok": False, "reason": "no_citations", "doc_ids": []}
        if any(c not in retrieved for c in citations):
            return {"ok": False, "reason": "citation_not_retrieved", "doc_ids": []}
        if ungrounded_numbers(answer, [*base, *(retrieved[c] for c in citations)]):
            return {"ok": False, "reason": "ungrounded_number", "doc_ids": []}
        doc_ids = sorted({doc_id_of(c) for c in citations})
        return {"ok": True, "reason": "verified", "doc_ids": doc_ids}

    if kind == "clarify":
        if ungrounded_numbers(answer, [*base, *retrieved.values()]):
            return {"ok": False, "reason": "ungrounded_number", "doc_ids": []}
        return {"ok": True, "reason": "clarify", "doc_ids": []}

    if kind == "chat":
        if retrieved:
            return {"ok": False, "reason": "uncited_after_search", "doc_ids": []}
        if ungrounded_numbers(answer, base):
            return {"ok": False, "reason": "ungrounded_number", "doc_ids": []}
        return {"ok": True, "reason": "chat", "doc_ids": []}

    return {"ok": False, "reason": "unknown_kind", "doc_ids": []}
