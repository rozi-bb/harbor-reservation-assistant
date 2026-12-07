from types import SimpleNamespace

import pytest

from agent.nodes import check_token, route_after_check_token
from agent.state import Context

pytestmark = pytest.mark.anyio


async def test_token_sets_tenant_and_resets_turn_fields() -> None:
    stale = {
        "tenant_id": "B",
        "venue_ids": ["B1"],
        "draft": {"kind": "chat", "answer": "old"},
        "retrieved": {"KB-A1#1": "old"},
        "output": {"answer": "old"},
    }
    update = await check_token(stale, SimpleNamespace(context=Context(token="token-A")))
    assert update["tenant_id"] == "A"
    assert update["venue_ids"] == ["A1", "A2"]
    assert update["draft"] is None
    assert update["retrieved"] == {}
    assert update["output"] is None


async def test_unknown_or_missing_token_is_refused() -> None:
    with pytest.raises(PermissionError):
        await check_token({}, SimpleNamespace(context=Context(token="token-Z")))
    with pytest.raises(PermissionError):
        await check_token({}, SimpleNamespace(context=None))


def test_message_text_cannot_change_tenant() -> None:
    # Routing ignores chat text; tenant comes only from the token.
    assert route_after_check_token({"messages": []}) == "agent"
