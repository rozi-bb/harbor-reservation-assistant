import pytest

from agent import store


@pytest.fixture(autouse=True)
def fresh_data_dir(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


def create(request_id: str = "req-1", fault: str = "none") -> dict:
    return store.create_booking("A", request_id, "slot-1", "Sam", 2, fault=fault)


def test_first_call_creates_booking_1_and_new_requests_count_up() -> None:
    assert create("req-1") == {"status": "created", "bookingId": "booking-1"}
    assert create("req-2") == {"status": "created", "bookingId": "booking-2"}


def test_repeat_request_id_returns_same_booking_without_a_second_row() -> None:
    first = create("req-1")
    again = create("req-1")
    assert again == first
    assert len(store.list_bookings()) == 1


def test_lost_response_saves_the_row_but_returns_unknown() -> None:
    assert create(fault="lost_response") == {"status": "unknown"}
    assert len(store.list_bookings()) == 1
    assert store.get_booking_by_request("A", "req-1") == {
        "status": "created",
        "bookingId": "booking-1",
    }


def test_not_saved_raises_and_saves_nothing() -> None:
    with pytest.raises(store.BookingFaultError):
        create(fault="not_saved")
    assert store.list_bookings() == []
    assert store.get_booking_by_request("A", "req-1") == {"status": "unknown"}


def test_readback_is_tenant_scoped() -> None:
    create("req-1")
    assert store.get_booking_by_request("B", "req-1") == {"status": "unknown"}


def test_unknown_slot_is_not_written() -> None:
    with pytest.raises(ValueError):
        store.create_booking("A", "req-x", "slot-99", "Sam", 2)
    assert store.list_bookings() == []


def test_handoff_is_one_record_per_request_id() -> None:
    first = store.handoff("A", "booking_status_unknown", "venue=A1", "req-1")
    again = store.handoff("A", "booking_status_unknown", "venue=A1", "req-1")
    assert first == again
    store.handoff("A", "party_above_limit", "venue=A1 party=8")
    assert [h["reason"] for h in store.list_handoffs()] == [
        "booking_status_unknown",
        "party_above_limit",
    ]
    assert store.get_handoff_by_request("A", "req-1")["reason"] == (
        "booking_status_unknown"
    )
