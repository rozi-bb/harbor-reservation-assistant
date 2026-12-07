"""Demo logins: each maps to one tenant token; any failure returns None."""

from __future__ import annotations

import pytest

from agent.auth import DEMO_ACCOUNTS, account_for, login, resolve_token


@pytest.fixture(autouse=True)
def passwords(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEMO_PASSWORD_A", "test-pass-a")
    monkeypatch.setenv("DEMO_PASSWORD_B", "test-pass-b")


def test_known_logins_map_to_their_tenant() -> None:
    a = login("guest-a", "test-pass-a")
    b = login("guest-b", "test-pass-b")
    assert a is not None and resolve_token(a.token).tenant_id == "A"
    assert b is not None and resolve_token(b.token).tenant_id == "B"


def test_username_is_case_and_space_insensitive() -> None:
    account = login("  Guest-A ", "test-pass-a")
    assert account is not None and account.username == "guest-a"


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("guest-a", "test-pass-b"),  # the other tenant's password
        ("guest-b", "test-pass-a"),
        ("guest-a", ""),
        ("guest-a", "test-pass-a "),
        ("guest-c", "test-pass-a"),  # unknown user
        ("", ""),
        ("token-A", "test-pass-a"),  # a token is not a username
    ],
)
def test_bad_logins_refused(username: str, password: str) -> None:
    assert login(username, password) is None


def test_unset_password_cannot_log_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEMO_PASSWORD_A")
    assert login("guest-a", "") is None
    monkeypatch.setenv("DEMO_PASSWORD_A", "")
    assert login("guest-a", "") is None


def test_account_for_logged_in_user() -> None:
    assert account_for("guest-b") == DEMO_ACCOUNTS["guest-b"]
    assert account_for("someone-else") is None


def test_every_account_token_resolves() -> None:
    for account in DEMO_ACCOUNTS.values():
        assert resolve_token(account.token).tenant_id
