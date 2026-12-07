"""SQLite store for the brief's tools: slots, bookings and handoffs (``app.db``).

The four functions follow the fixture contract in the brief:
``find_availability``, ``create_booking`` (idempotent on ``request_id``, with
two injectable faults), ``get_booking_by_request`` and ``handoff``.

Reset: ``uv run python -m agent.store reset`` deletes both SQLite files,
recreates the schema and seeds ``slot-1``.
"""

from __future__ import annotations

import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from agent import clock
from agent.config import get_settings
from agent.state import BookingFault

SCHEMA = """
CREATE TABLE IF NOT EXISTS slots (
    slot_id TEXT PRIMARY KEY,
    venue_id TEXT NOT NULL,
    date TEXT NOT NULL,
    time TEXT NOT NULL,
    party_size INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    booking_id TEXT PRIMARY KEY,
    request_id TEXT UNIQUE NOT NULL,
    tenant_id TEXT NOT NULL,
    slot_id TEXT NOT NULL,
    guest_alias TEXT NOT NULL,
    party_size INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS handoffs (
    handoff_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    request_id TEXT UNIQUE,
    reason TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

# Fixture contract: A1 / 2026-11-27 / 19:00 / 2 -> slot-1. Anything else is unavailable.
SEED_SLOTS = [("slot-1", "A1", "2026-11-27", "19:00", 2)]


class BookingFaultError(Exception):
    """Raised for the ``not_saved`` fault: the write never reached the database."""


def _db_path() -> Path:
    return get_settings().app_db


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open ``app.db`` (WAL mode), creating and seeding it on first use."""
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT OR IGNORE INTO slots VALUES (?, ?, ?, ?, ?)", SEED_SLOTS
        )
        yield conn
    finally:
        conn.close()


def reset() -> None:
    """Delete the SQLite files (with WAL side files) and recreate the seed.

    Covers bookings/handoffs, the LangGraph checkpoints and the UI chat history.
    """
    settings = get_settings()
    for db in (
        settings.app_db,
        settings.checkpoint_db,
        settings.data_dir / "chainlit.db",
    ):
        for suffix in ("", "-wal", "-shm"):
            Path(f"{db}{suffix}").unlink(missing_ok=True)
    with connect():
        pass


# --- brief tools -----------------------------------------------------------


def find_availability(
    venue_id: str, date: str, time: str, party_size: int
) -> dict[str, Any]:
    """Exact match on ``slots`` -> ``{status: available, slotId}``, else unavailable."""
    with connect() as conn:
        row = conn.execute(
            "SELECT slot_id FROM slots WHERE venue_id=? AND date=? AND time=? AND party_size=?",
            (venue_id, date, time, party_size),
        ).fetchone()
    if row is None:
        return {"status": "unavailable"}
    return {"status": "available", "slotId": row["slot_id"]}


def _booking_row(conn: sqlite3.Connection, tenant_id: str, request_id: str) -> Any:
    return conn.execute(
        "SELECT * FROM bookings WHERE tenant_id=? AND request_id=?",
        (tenant_id, request_id),
    ).fetchone()


def create_booking(
    tenant_id: str,
    request_id: str,
    slot_id: str,
    guest_alias: str,
    party_size: int,
    fault: BookingFault = "none",
) -> dict[str, Any]:
    """Create one booking per ``request_id``.

    - First valid call -> ``booking-1``, later new request IDs -> ``booking-2``...
    - Repeat ``request_id`` -> the same result, never a second row.
    - Fault ``lost_response``: the row is saved but the caller gets ``unknown``.
    - Fault ``not_saved``: nothing is saved and the call fails.
    """
    if fault == "not_saved":
        raise BookingFaultError("injected fault: booking not saved")
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            existing = _booking_row(conn, tenant_id, request_id)
            if existing is not None:
                conn.execute("COMMIT")
                return {"status": "created", "bookingId": existing["booking_id"]}
            if (
                conn.execute(
                    "SELECT 1 FROM slots WHERE slot_id=?", (slot_id,)
                ).fetchone()
                is None
            ):
                raise ValueError("unknown slot")
            count = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
            booking_id = f"booking-{count + 1}"
            conn.execute(
                "INSERT INTO bookings VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    booking_id,
                    request_id,
                    tenant_id,
                    slot_id,
                    guest_alias,
                    party_size,
                    clock.now().isoformat(),
                ),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    if fault == "lost_response":
        return {"status": "unknown"}
    return {"status": "created", "bookingId": booking_id}


def get_booking_by_request(tenant_id: str, request_id: str) -> dict[str, Any]:
    """Row found -> ``{status: created, bookingId}``; else ``{status: unknown}``."""
    with connect() as conn:
        row = _booking_row(conn, tenant_id, request_id)
    if row is None:
        return {"status": "unknown"}
    return {"status": "created", "bookingId": row["booking_id"]}


def get_handoff_by_request(tenant_id: str, request_id: str) -> dict[str, Any] | None:
    """Return the handoff record for a ``request_id``, or ``None``."""
    with connect() as conn:
        row = conn.execute(
            "SELECT handoff_id, reason FROM handoffs WHERE tenant_id=? AND request_id=?",
            (tenant_id, request_id),
        ).fetchone()
    return dict(row) if row else None


def handoff(
    tenant_id: str, reason: str, summary: str, request_id: str | None = None
) -> dict[str, Any]:
    """Write a local handoff record (no external message). One per ``request_id``."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            if request_id is not None:
                row = conn.execute(
                    "SELECT handoff_id FROM handoffs WHERE tenant_id=? AND request_id=?",
                    (tenant_id, request_id),
                ).fetchone()
                if row is not None:
                    conn.execute("COMMIT")
                    return {"status": "recorded", "handoffId": row["handoff_id"]}
            count = conn.execute("SELECT COUNT(*) FROM handoffs").fetchone()[0]
            handoff_id = f"handoff-{count + 1}"
            conn.execute(
                "INSERT INTO handoffs VALUES (?, ?, ?, ?, ?, ?)",
                (
                    handoff_id,
                    tenant_id,
                    request_id,
                    reason,
                    summary,
                    clock.now().isoformat(),
                ),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return {"status": "recorded", "handoffId": handoff_id}


# --- inspection (eval and tests) -------------------------------------------


def list_bookings() -> list[dict[str, Any]]:
    """Return all booking rows."""
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM bookings ORDER BY rowid")]


def list_handoffs() -> list[dict[str, Any]]:
    """Return all handoff rows."""
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM handoffs ORDER BY rowid")]


if __name__ == "__main__":
    if sys.argv[1:] != ["reset"]:
        sys.exit("usage: python -m agent.store reset")
    reset()
    sys.stdout.write(
        f"Reset done: {get_settings().data_dir}/ (slot-1 seeded, chat history cleared)\n"
    )
