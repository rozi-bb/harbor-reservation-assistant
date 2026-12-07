from types import SimpleNamespace

import pytest
from langchain_core.messages import HumanMessage

from agent.nodes import check_token, is_confirmation, route_after_check_token
from agent.state import Context

pytestmark = pytest.mark.anyio

OFFER = {
    "request_id": "req-1",
    "venue_id": "A1",
    "date": "2026-11-27",
    "time": "19:00",
    "party_size": 2,
    "guest_alias": "Sam",
    "slot_id": "slot-1",
    "fields_hash": "h1",
    "status": "pending",
    "language": "en",
}
RUNTIME = SimpleNamespace(context=Context(token="token-A"))


async def route(text: str, offer: dict | None, confirm_hash: str | None = None):
    state = {
        "messages": [HumanMessage(text)],
        "offer": offer,
        "confirm_hash": confirm_hash,
    }
    state.update(await check_token(state, RUNTIME))
    return route_after_check_token(state), state.get("offer")


@pytest.mark.parametrize(
    "text", ["yes", "Yes!", " YES please ", "confirm", "ok", "ya", "Iya.", "oke"]
)
def test_yes_words(text) -> None:
    assert is_confirmation(text)


@pytest.mark.parametrize(
    "text", ["yes but at 20:00", "yes, book B1 instead", "no", "change it", "yess"]
)
def test_not_yes_words(text) -> None:
    assert not is_confirmation(text)


async def test_yes_with_pending_offer_goes_to_confirm() -> None:
    node, offer = await route("yes", OFFER)
    assert node == "confirm" and offer["status"] == "pending"


async def test_yes_with_settled_offer_goes_to_confirm() -> None:
    node, _ = await route("yes", {**OFFER, "status": "settled"})
    assert node == "confirm"


async def test_other_message_expires_pending_offer() -> None:
    node, offer = await route("change it to 20:00", OFFER)
    assert node == "agent" and offer["status"] == "expired"


async def test_yes_after_expiry_goes_to_agent() -> None:
    node, _ = await route("yes", {**OFFER, "status": "expired"})
    assert node == "agent"


async def test_yes_without_offer_goes_to_agent() -> None:
    node, _ = await route("yes", None)
    assert node == "agent"


async def test_button_always_goes_to_confirm() -> None:
    node, _ = await route("Confirm", None, confirm_hash="h-old")
    assert node == "confirm"
