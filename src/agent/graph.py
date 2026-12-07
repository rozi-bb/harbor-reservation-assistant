"""The reservation assistant graph (architecture §3 and §4).

``build_graph(checkpointer)`` is used by ``service.run_turn``. The exported
``graph`` has no checkpointer because LangGraph Studio brings its own.
"""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from agent import nodes
from agent.state import Context, State

TERMINAL_NODES = (
    "respond",
    "dont_know",
    "reject_booking",
    "make_offer",
    "booking_done",
    "handoff_staff",
)


def build_graph(checkpointer: Any = None) -> Any:
    """Build and compile the StateGraph."""
    builder = StateGraph(State, context_schema=Context)
    for name in (
        "check_token",
        "agent",
        "verify_citations",
        "respond",
        "dont_know",
        "tool_gate",
        "reject_booking",
        "check_slot",
        "make_offer",
        "confirm",
        "check_duplicate",
        "create_booking",
        "readback",
        "booking_done",
        "handoff_staff",
    ):
        builder.add_node(name, getattr(nodes, name))

    builder.add_edge(START, "check_token")
    builder.add_conditional_edges(
        "check_token", nodes.route_after_check_token, ["confirm", "agent"]
    )
    # policy answers
    builder.add_conditional_edges(
        "agent",
        nodes.route_after_agent,
        ["handoff_staff", "tool_gate", "verify_citations"],
    )
    builder.add_conditional_edges(
        "verify_citations", nodes.route_after_verify, ["respond", "dont_know"]
    )
    # booking: proposal -> offer
    builder.add_conditional_edges(
        "tool_gate",
        nodes.route_after_gate,
        ["check_slot", "handoff_staff", "reject_booking"],
    )
    builder.add_conditional_edges(
        "check_slot", nodes.route_after_slot, ["make_offer", "reject_booking"]
    )
    # booking: confirmation -> write
    builder.add_conditional_edges(
        "confirm",
        nodes.route_after_confirm,
        {"check_duplicate": "check_duplicate", "__end__": END},
    )
    builder.add_conditional_edges(
        "check_duplicate",
        nodes.route_after_duplicate,
        ["booking_done", "handoff_staff", "create_booking"],
    )
    builder.add_conditional_edges(
        "create_booking", nodes.route_after_create, ["booking_done", "readback"]
    )
    builder.add_conditional_edges(
        "readback", nodes.route_after_readback, ["booking_done", "handoff_staff"]
    )
    for name in TERMINAL_NODES:
        builder.add_edge(name, END)
    return builder.compile(checkpointer=checkpointer, name="reservation_assistant")


graph = build_graph()
