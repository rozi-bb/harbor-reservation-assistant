"""Venue names and the booking rules that mirror the KB documents."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Venue:
    """A venue and its booking rules. ``None`` means the KB states no rule."""

    venue_id: str
    tenant_id: str
    name: str
    max_party: int | None
    dinner_start: str | None
    dinner_end: str | None
    closed_weekdays: tuple[int, ...] = ()  # Monday = 0


VENUES: dict[str, Venue] = {
    "A1": Venue("A1", "A", "Harbor North", 6, "18:00", "22:00"),
    "A2": Venue("A2", "A", "Harbor South", 4, "17:00", "21:00"),
    "B1": Venue("B1", "B", "Harbor East", None, None, None, closed_weekdays=(1,)),
}


def venue_name(venue_id: str) -> str:
    """Return the display name of a venue."""
    return VENUES[venue_id].name
