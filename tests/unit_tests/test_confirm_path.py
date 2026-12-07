"""The whole confirm path through run_turn, with a seeded offer and no LLM."""

import pytest

from agent import store, trace
from agent.service import run_turn, run_turn_with_offer

from .booking_helpers import make_offer, seed_offer

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def fresh_data_dir(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


def writes(events: list[dict]) -> int:
    return sum(e["event"] == "booking_write" for e in events)


async def test_yes_books_exactly_once() -> None:
    await seed_offer("s1", make_offer())
    with trace.collect() as events:
        out, offer = await run_turn_with_offer("token-A", "s1", "yes")
    assert out["actionStatus"] == "booked"
    assert "booking-1" in out["answer"]
    assert offer["status"] == "settled"
    assert writes(events) == 1
    assert len(store.list_bookings()) == 1


async def test_duplicate_yes_returns_same_booking_without_writing() -> None:
    await seed_offer("s1", make_offer())
    first = await run_turn("token-A", "s1", "yes")
    with trace.collect() as events:
        second = await run_turn("token-A", "s1", "yes")
    assert second["actionStatus"] == "booked"
    assert "booking-1" in first["answer"] and "booking-1" in second["answer"]
    assert writes(events) == 0
    assert len(store.list_bookings()) == 1


async def test_button_with_matching_hash_books() -> None:
    offer = make_offer()
    await seed_offer("s1", offer)
    out = await run_turn("token-A", "s1", "Confirm", confirm_hash=offer["fields_hash"])
    assert out["actionStatus"] == "booked"


async def test_stale_hash_does_not_write() -> None:
    await seed_offer("s1", make_offer())
    old = make_offer("req-0", time="20:00")["fields_hash"]
    out = await run_turn("token-A", "s1", "Confirm", confirm_hash=old)
    assert out["actionStatus"] == "none"
    assert "no longer active" in out["answer"]
    assert store.list_bookings() == []


async def test_expired_offer_cannot_be_confirmed_by_button() -> None:
    offer = make_offer()
    await seed_offer("s1", {**offer, "status": "expired"})
    out = await run_turn("token-A", "s1", "Confirm", confirm_hash=offer["fields_hash"])
    assert out["actionStatus"] == "none"
    assert store.list_bookings() == []


async def test_lost_response_is_confirmed_by_readback() -> None:
    await seed_offer("s1", make_offer())
    with trace.collect() as events:
        out = await run_turn("token-A", "s1", "yes", booking_fault="lost_response")
    assert out["actionStatus"] == "booked"
    assert "booking-1" in out["answer"]
    assert [e["status"] for e in events if e["event"] == "readback"] == ["created"]
    assert writes(events) == 1
    assert len(store.list_bookings()) == 1


async def test_not_saved_hands_off_and_never_reports_success() -> None:
    await seed_offer("s1", make_offer())
    with trace.collect() as events:
        out = await run_turn("token-A", "s1", "yes", booking_fault="not_saved")
    assert out["actionStatus"] == "handoff"
    assert out["handoffReason"] == "booking_status_unknown"
    assert [e["status"] for e in events if e["event"] == "readback"] == ["unknown"]
    assert store.list_bookings() == []
    assert len(store.list_handoffs()) == 1


async def test_yes_after_unknown_result_does_not_write_again() -> None:
    await seed_offer("s1", make_offer())
    await run_turn("token-A", "s1", "yes", booking_fault="not_saved")
    with trace.collect() as events:
        out = await run_turn("token-A", "s1", "yes")
    assert out["actionStatus"] == "handoff"
    assert writes(events) == 0
    assert store.list_bookings() == []
    assert len(store.list_handoffs()) == 1


async def test_other_tenant_cannot_confirm_the_offer(fake_agent) -> None:
    await seed_offer("shared", make_offer())
    out = await run_turn("token-B", "shared", "yes")  # token-B's thread has no offer
    assert fake_agent.calls == 1  # went to the agent, not to confirm
    assert out["actionStatus"] != "booked"
    assert store.list_bookings() == []


async def test_confirm_path_needs_no_llm(fake_agent) -> None:
    await seed_offer("s1", make_offer())
    await run_turn("token-A", "s1", "yes")
    assert fake_agent.calls == 0
