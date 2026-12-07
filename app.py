"""Chainlit UI: log in, pick a sessionId, chat, confirm offers with buttons.

The login decides the tenant: each demo account maps to one tenant token on
the server (``agent.auth``). The token never goes to the browser.

Run: ``uv run chainlit run app.py`` (needs ``CHAINLIT_AUTH_SECRET`` and the demo
passwords in ``.env``).
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

import chainlit as cl
from chainlit.input_widget import Select, Switch, TextInput
from chainlit.types import ThreadDict

from agent import ui_format, ui_history
from agent.auth import account_for, login
from agent.observability import configure_langsmith
from agent.service import run_turn_with_offer
from agent.state import Offer, Output

logger = logging.getLogger("app")
configure_langsmith()  # redacts LangSmith traces when LANGSMITH_REDACT=true (server)

FAULTS = ["none", "lost_response", "not_saved"]
WORD = re.compile(r"\S+\s*")
TYPING_SECONDS = 1.2  # total time to type out one reply


async def type_out(msg: cl.Message, text: str) -> None:
    """Show an already verified reply word by word (display only, not LLM streaming)."""
    words = WORD.findall(text) or [text]
    delay = min(0.03, TYPING_SECONDS / len(words))
    for i, word in enumerate(words):
        await msg.stream_token(word, is_sequence=(i == 0))
        await asyncio.sleep(delay)
    await msg.update()


@cl.password_auth_callback
async def auth_callback(username: str, password: str) -> cl.User | None:
    """Log in with a demo account; the tenant comes from the account."""
    account = login(username, password)
    if account is None:
        logger.info("login refused")  # never log the username or password
        return None
    return cl.User(identifier=account.username, metadata={"tenant": account.label})


def _current() -> tuple[str, str]:
    """Return the logged-in user's tenant token and the chosen sessionId."""
    user = cl.user_session.get("user")
    account = account_for(user.identifier) if user else None
    # No account means no token: run_turn refuses the turn.
    token = account.token if account else ""
    return token, cl.user_session.get("session_id") or ""


def _who() -> str:
    user = cl.user_session.get("user")
    account = account_for(user.identifier) if user else None
    return f"**{account.username}** ({account.label})" if account else "nobody"


async def _clear_buttons() -> None:
    """Remove the Confirm/Cancel buttons of the previous offer, if any.

    A chat resumed from the sidebar restores the session from saved metadata,
    where the buttons are no longer ``cl.Action`` objects, so skip those.
    """
    for action in cl.user_session.get("actions") or []:
        if isinstance(action, cl.Action):
            await action.remove()
    cl.user_session.set("actions", [])


async def _turn(text: str, confirm_hash: str | None = None) -> None:
    """Run one turn through ``run_turn_with_offer`` and show the reply."""
    await _clear_buttons()
    token, session_id = _current()
    fault = cl.user_session.get("booking_fault") or "none"
    # The reply is checked (citations, numbers, booking gate) before it is
    # shown, so the LLM is not streamed. Show progress, then type it out.
    msg = cl.Message(content="Working on it…")
    await msg.send()
    try:
        output, offer = await run_turn_with_offer(
            token, session_id, text, confirm_hash=confirm_hash, booking_fault=fault
        )
    except Exception as exc:  # never show internals; log without message text
        logger.error("turn failed: %s", type(exc).__name__)
        msg.content = "Sorry, something went wrong. Please try again."
        await msg.update()
        return
    await type_out(msg, _display_text(output))
    if output["actionStatus"] == "offered" and offer:
        await _offer_buttons(msg, offer)


def _display_text(output: Output) -> str:
    """Answer + source line; plus the reviewer details when the toggle is on.

    Everything is plain message text, so it also stays in the chat history.
    """
    text = ui_format.with_sources(output)
    if cl.user_session.get("show_output"):
        text += "\n\n---\n**Reviewer details**\n" + ui_format.details_markdown(output)
    return text


async def _offer_buttons(msg: cl.Message, offer: Offer) -> None:
    """Add Confirm/Cancel buttons carrying the offer hash (not the fields)."""
    actions = [
        cl.Action(
            name="confirm_offer",
            payload={"hash": offer["fields_hash"]},
            label="Confirm",
        ),
        cl.Action(name="cancel_offer", payload={}, label="Cancel"),
    ]
    msg.actions = actions
    await msg.update()
    cl.user_session.set("actions", actions)


@cl.data_layer
def get_data_layer() -> Any:
    """Return the chat-history data layer (``data/chainlit.db``); needs the login."""
    return ui_history.data_layer()


async def _send_settings(session_id: str) -> None:
    """Show the settings panel and reset the per-chat settings."""
    await cl.ChatSettings(
        [
            TextInput(
                id="session_id",
                label="sessionId",
                initial=session_id,
                description="Same sessionId = same conversation (per tenant). "
                "Each chat in the sidebar keeps its own sessionId.",
            ),
            Select(
                id="booking_fault",
                label="Demo: booking write fault",
                values=FAULTS,
                initial_value="none",
                description="lost_response: booking saved but the reply is lost (readback confirms it). "
                "not_saved: booking not saved (staff handoff).",
            ),
            Switch(
                id="show_output",
                label="Reviewer: show technical details",
                initial=False,
                description="Show actionStatus, sourceDocumentIds and handoffReason "
                "under each reply (the structured output). Not meant for guests.",
            ),
        ]
    ).send()
    # Saved by Chainlit as thread metadata, so a resumed chat gets its sessionId back.
    cl.user_session.set("session_id", session_id)
    cl.user_session.set("booking_fault", "none")
    cl.user_session.set("show_output", False)
    cl.user_session.set("actions", [])


@cl.on_chat_start
async def start() -> None:
    """Start a new chat with a fresh sessionId (a new conversation for the agent)."""
    session_id = ui_history.new_session_id()
    await _send_settings(session_id)
    await cl.Message(
        content=f"Logged in as {_who()}, sessionId `{session_id}`. "
        "Change the sessionId in the settings panel (gear icon next to the "
        "message box). Log out and log in as the other guest to switch tenant."
    ).send()


@cl.on_chat_resume
async def resume(thread: ThreadDict) -> None:
    """Continue a chat reopened from the sidebar with its own sessionId."""
    await _send_settings(ui_history.session_id_from_thread(dict(thread)))


@cl.on_settings_update
async def settings_update(settings: dict) -> None:
    """Store the chosen sessionId, fault and display setting."""
    cl.user_session.set("session_id", (settings.get("session_id") or "").strip())
    fault = settings.get("booking_fault")
    cl.user_session.set("booking_fault", fault if fault in FAULTS else "none")
    cl.user_session.set("show_output", bool(settings.get("show_output")))
    _, session_id = _current()
    fault = cl.user_session.get("booking_fault")
    note = f", demo fault `{fault}`" if fault != "none" else ""
    await cl.Message(content=f"Settings saved (sessionId `{session_id}`{note}).").send()


@cl.on_message
async def on_message(message: cl.Message) -> None:
    """Send the typed guest message through the graph."""
    await _turn(message.content)


@cl.action_callback("confirm_offer")
async def on_confirm(action: cl.Action) -> None:
    """Confirm button: the hash must match the active offer, else nothing is booked."""
    await cl.Message(content="Confirm", author="You", type="user_message").send()
    await _turn("Confirm", confirm_hash=str(action.payload.get("hash", "")) or None)


@cl.action_callback("cancel_offer")
async def on_cancel(action: cl.Action) -> None:
    """Cancel button: a normal message, which expires the pending offer."""
    await cl.Message(content="Cancel", author="You", type="user_message").send()
    await _turn("No, cancel that offer.")
