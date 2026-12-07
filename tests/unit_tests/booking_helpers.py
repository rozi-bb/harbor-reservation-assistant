"""Seed a pending offer into a thread so the confirm path runs without an LLM."""

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent.config import get_settings
from agent.graph import build_graph
from agent.nodes import fields_hash
from agent.service import thread_id_for

FIELDS = {
    "venue_id": "A1",
    "date": "2026-11-27",
    "time": "19:00",
    "party_size": 2,
    "guest_alias": "Sam",
    "slot_id": "slot-1",
}


def make_offer(request_id: str = "req-1", **overrides) -> dict:
    fields = {**FIELDS, **overrides}
    return {
        "request_id": request_id,
        **fields,
        "fields_hash": fields_hash(request_id, fields),
        "status": "pending",
        "language": "en",
    }


async def seed_offer(session_id: str, offer: dict, tenant_id: str = "A") -> None:
    settings = get_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(settings.checkpoint_db)) as saver:
        graph = build_graph(saver)
        config = {"configurable": {"thread_id": thread_id_for(tenant_id, session_id)}}
        await graph.aupdate_state(
            config,
            {
                "messages": [
                    HumanMessage("Book Harbor North 27 Nov 19:00 for 2, name Sam."),
                    AIMessage("Here is the booking I can make: ..."),
                ],
                "offer": offer,
            },
            as_node="make_offer",
        )
