"""Synthetic token authentication and the demo logins that map to tokens."""

from __future__ import annotations

import hmac
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    """Who is calling: tenant and the venues the token may use."""

    tenant_id: str
    venue_ids: tuple[str, ...]


class AuthError(Exception):
    """Raised for an unknown token."""


_TOKENS: dict[str, Principal] = {
    "token-A": Principal(tenant_id="A", venue_ids=("A1", "A2")),
    "token-B": Principal(tenant_id="B", venue_ids=("B1",)),
}


def resolve_token(token: str) -> Principal:
    """Map a synthetic token to its principal. Unknown tokens are refused."""
    principal = _TOKENS.get(token)
    if principal is None:
        raise AuthError("unknown token")
    return principal


@dataclass(frozen=True)
class DemoAccount:
    """A demo login for the UI. The password comes from an env variable."""

    username: str
    token: str
    password_env: str
    label: str


DEMO_ACCOUNTS: dict[str, DemoAccount] = {
    "guest-a": DemoAccount(
        "guest-a",
        "token-A",
        "DEMO_PASSWORD_A",
        "tenant A: Harbor North (A1) and Harbor South (A2)",
    ),
    "guest-b": DemoAccount(
        "guest-b", "token-B", "DEMO_PASSWORD_B", "tenant B: Harbor East (B1)"
    ),
}


def login(username: str, password: str) -> DemoAccount | None:
    """Check a demo login. Return the account, or None for any failure.

    The tenant token stays on the server: the UI keeps only the username and
    maps it back with ``account_for``. An account whose password env variable
    is unset or empty cannot log in.
    """
    account = DEMO_ACCOUNTS.get((username or "").strip().lower())
    if account is None:
        return None
    expected = os.environ.get(account.password_env, "")
    if not expected or not hmac.compare_digest(
        password.encode("utf-8"), expected.encode("utf-8")
    ):
        return None
    return account


def account_for(username: str) -> DemoAccount | None:
    """Return the demo account of an already logged-in user, if any."""
    return DEMO_ACCOUNTS.get(username)
