from datetime import date

from agent import clock


def test_default_clock_is_fixture_time_in_singapore(monkeypatch) -> None:
    monkeypatch.delenv("APP_NOW", raising=False)
    now = clock.now()
    assert now.isoformat() == "2026-11-27T12:00:00+08:00"
    assert str(now.tzinfo) == "Asia/Singapore"
    assert clock.today() == date(2026, 11, 27)


def test_app_now_is_converted_to_singapore(monkeypatch) -> None:
    monkeypatch.setenv("APP_NOW", "2026-11-27T20:00:00+00:00")
    assert clock.now().isoformat() == "2026-11-28T04:00:00+08:00"
    assert clock.today() == date(2026, 11, 28)


def test_naive_app_now_is_read_as_singapore(monkeypatch) -> None:
    monkeypatch.setenv("APP_NOW", "2026-11-27T09:30:00")
    assert clock.now().utcoffset().total_seconds() == 8 * 3600


def test_real_clock_is_aware(monkeypatch) -> None:
    monkeypatch.setenv("APP_NOW", "real")
    assert str(clock.now().tzinfo) == "Asia/Singapore"
