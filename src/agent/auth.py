"""Synthetic token authentication."""

from __future__ import annotations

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
