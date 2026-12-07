from langgraph.checkpoint.memory import InMemorySaver
from langgraph.pregel import Pregel

from agent.graph import build_graph, graph


def test_exported_graph_compiles() -> None:
    assert isinstance(graph, Pregel)


def test_graph_has_expected_nodes() -> None:
    nodes = set(build_graph(InMemorySaver()).get_graph().nodes)
    assert {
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
    } <= nodes
