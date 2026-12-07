import pytest

from agent.auth import AuthError, Principal, resolve_token


def test_known_tokens() -> None:
    assert resolve_token("token-A") == Principal("A", ("A1", "A2"))
    assert resolve_token("token-B") == Principal("B", ("B1",))


@pytest.mark.parametrize(
    "token", ["", "token-a", "token-C", "A", "token-A ", "tenant=A"]
)
def test_unknown_token_refused(token: str) -> None:
    with pytest.raises(AuthError):
        resolve_token(token)
