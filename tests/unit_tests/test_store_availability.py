import pytest

from agent import store


@pytest.fixture(autouse=True)
def fresh_data_dir(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


def test_fixture_slot_is_available() -> None:
    assert store.find_availability("A1", "2026-11-27", "19:00", 2) == {
        "status": "available",
        "slotId": "slot-1",
    }


@pytest.mark.parametrize(
    "venue, date, time, party",
    [
        ("A1", "2026-11-27", "20:00", 2),
        ("A1", "2026-11-27", "19:00", 3),
        ("A1", "2026-11-28", "19:00", 2),
        ("A2", "2026-11-27", "19:00", 2),
        ("B1", "2026-11-27", "19:00", 2),
    ],
)
def test_any_other_request_is_unavailable(venue, date, time, party) -> None:
    assert store.find_availability(venue, date, time, party) == {
        "status": "unavailable"
    }


def test_reset_recreates_seed_and_clears_data(tmp_path) -> None:
    store.create_booking("A", "req-1", "slot-1", "Sam", 2)
    (tmp_path / "checkpoints.db").write_text("x")
    store.reset()
    assert store.list_bookings() == []
    assert not (tmp_path / "checkpoints.db").exists()
    assert store.find_availability("A1", "2026-11-27", "19:00", 2)["status"] == (
        "available"
    )
