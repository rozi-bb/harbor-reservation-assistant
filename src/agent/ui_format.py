"""Guest-facing formatting for the Chainlit UI (display only).

The structured ``Output`` stays exactly as the brief asks. The UI adds:
- a short source line under policy answers, in the answer's language;
- an optional, readable details list for reviewers instead of raw JSON.
"""

from __future__ import annotations

from datetime import date

from agent.kb import DOCUMENTS
from agent.language import detect
from agent.state import Output
from agent.venues import VENUES

_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)
_BULAN = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "Mei",
    "Jun",
    "Jul",
    "Agu",
    "Sep",
    "Okt",
    "Nov",
    "Des",
)

_DOCS = {d.doc_id: d for d in DOCUMENTS}


def _date(iso: str, language: str) -> str:
    d = date.fromisoformat(iso)
    months = _BULAN if language == "id" else _MONTHS
    return f"{d.day} {months[d.month - 1]} {d.year}"


def reply_language(answer: str) -> str:
    """Return the language of a shown reply: "id" when it reads as Indonesian, else "en"."""
    return "id" if detect(answer) == "id" else "en"


def source_line(doc_ids: list[str], language: str) -> str:
    """Return one line naming the policy documents of an answer; empty without sources."""
    parts = []
    for doc_id in doc_ids:
        doc = _DOCS.get(doc_id)
        if doc is None or doc.venue_id not in VENUES:
            continue  # only real documents are named
        venue = VENUES[doc.venue_id].name
        effective = _date(doc.effective, language)
        if language == "id":
            parts.append(f"Kebijakan {venue} ({doc_id}), berlaku {effective}")
        else:
            parts.append(f"{venue} policy ({doc_id}), effective {effective}")
    if not parts:
        return ""
    label = "Sumber" if language == "id" else "Source"
    return f"📄 {label}: " + "; ".join(parts)


def with_sources(output: Output) -> str:
    """Return the reply text to show: the answer plus its source line, if any."""
    answer = output["answer"]
    line = source_line(list(output["sourceDocumentIds"]), reply_language(answer))
    return f"{answer}\n\n*{line}*" if line else answer


def details_markdown(output: Output) -> str:
    """Return a readable reviewer view of the structured output (no raw JSON)."""
    sources = ", ".join(output["sourceDocumentIds"]) or "–"
    return (
        f"- **actionStatus:** `{output['actionStatus']}`\n"
        f"- **sourceDocumentIds:** {sources}\n"
        f"- **handoffReason:** {output['handoffReason'] or '–'}"
    )
