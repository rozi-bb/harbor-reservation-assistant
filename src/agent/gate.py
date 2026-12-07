"""Booking gate: validates a model-proposed booking in code (architecture §12).

The checks run in a fixed order and the first failure decides. Nothing here
trusts the model: names, venues, numbers, dates and times are all re-checked.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from agent.state import GateResult
from agent.venues import VENUES

PROPOSAL_TOOL = "propose_booking"
BOOKING_FIELDS = ("venue_id", "date", "time", "party_size", "guest_alias")
ALLOWED_ARGS = frozenset({*BOOKING_FIELDS, "language"})

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME = re.compile(r"^(\d{1,2})[:.](\d{2})$")
_ALIAS = re.compile(r"^(?:[^\W\d_]|[ '\-]){1,40}$")


def _result(
    status: str, reason: str, missing: str | None = None, booking: dict | None = None
) -> GateResult:
    return {"status": status, "reason": reason, "missing": missing, "booking": booking}  # type: ignore[typeddict-item]


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def check_proposal(
    proposal: dict[str, Any] | None, venue_ids: list[str] | tuple[str, ...], today: date
) -> GateResult:
    """Validate a proposal ``{"tool": name, "args": {...}}`` for this token's venues."""
    # 1. Only propose_booking, with known fields only.
    if not proposal or proposal.get("tool") != PROPOSAL_TOOL:
        return _result("rejected", "unknown_tool")
    args = dict(proposal.get("args") or {})
    if set(args) - ALLOWED_ARGS:
        return _result("rejected", "unknown_field")

    # 2. Venue scope comes from the token. A one-venue token fills it in.
    venue_id = args.get("venue_id")
    if _blank(venue_id) and len(venue_ids) == 1:
        venue_id = venue_ids[0]
    if not _blank(venue_id) and venue_id not in venue_ids:
        return _result("rejected", "venue_out_of_scope")

    # 3. Required fields, asked one at a time.
    values = {**args, "venue_id": venue_id}
    for name in BOOKING_FIELDS:
        if _blank(values.get(name)):
            return _result("needs_info", "missing_field", missing=name)
    venue = VENUES[str(venue_id)]

    # 4. Party size: a real integer >= 1; above the venue maximum -> staff.
    party = values["party_size"]
    if isinstance(party, str) and party.strip().isdigit():
        party = int(party.strip())
    if isinstance(party, bool) or not isinstance(party, int) or party < 1:
        return _result("needs_info", "invalid_party_size", missing="party_size")
    if venue.max_party is not None and party > venue.max_party:
        return _result("party_too_large", "party_above_limit")

    # 5. Date: YYYY-MM-DD, real, not in the past, not a closed day.
    raw_date = str(values["date"]).strip()
    if not _DATE.match(raw_date):
        return _result("rejected", "invalid_date")
    try:
        day = date.fromisoformat(raw_date)
    except ValueError:
        return _result("rejected", "invalid_date")
    if day < today:
        return _result("rejected", "past_date")
    if day.weekday() in venue.closed_weekdays:
        return _result("rejected", "closed_day")

    # 6. Time: HH:MM inside dinner hours where the KB states them.
    m = _TIME.match(str(values["time"]).strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return _result("rejected", "invalid_time")
    hhmm = f"{int(m.group(1)):02d}:{m.group(2)}"
    if venue.dinner_start and venue.dinner_end:
        if not venue.dinner_start <= hhmm < venue.dinner_end:
            return _result("rejected", "outside_dinner_hours")

    # 7. Guest alias: 1-40 letters, spaces, ' or -.
    alias = " ".join(str(values["guest_alias"]).split())
    if not _ALIAS.match(alias):
        return _result("needs_info", "invalid_alias", missing="guest_alias")

    booking = {
        "venue_id": venue.venue_id,
        "date": raw_date,
        "time": hhmm,
        "party_size": party,
        "guest_alias": alias,
    }
    return _result("pass", "ok", booking=booking)
