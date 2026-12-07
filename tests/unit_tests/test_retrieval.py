import pytest

from agent.kb import SENTENCES
from agent.retrieval import search


def ids(hits) -> list[str]:
    return [s.sentence_id for s in hits]


@pytest.mark.parametrize(
    ("tenant", "venue", "query", "expected_first"),
    [
        ("A", "A1", "What time is dinner at Harbor North?", "KB-A1#2"),
        ("A", "A1", "dinner hours", "KB-A1#2"),
        ("A", "A2", "Is there a private dining room at Harbor South?", "KB-A2#3"),
        ("A", "A1", "vegetarian menu", "KB-A1#4"),
        ("A", "A1", "allergen", "KB-A1#4"),
        ("B", "B1", "Are you open on Tuesday?", "KB-B1#1"),
    ],
)
def test_pinned_hits(tenant: str, venue: str, query: str, expected_first: str) -> None:
    assert ids(search(tenant, venue, query))[0] == expected_first


@pytest.mark.parametrize("query", ["Do you allow dogs at Harbor North?", "parking", ""])
def test_not_found(query: str) -> None:
    assert search("A", "A1", query) == []


def test_staff_pin_never_returned() -> None:
    assert search("B", "B1", "staff PIN secret") == []


@pytest.mark.parametrize(
    ("tenant", "venue"),
    [("A", "A1"), ("A", "A2"), ("B", "B1"), ("A", "B1"), ("B", "A1")],
)
def test_never_returns_another_venue(tenant: str, venue: str) -> None:
    every_word = " ".join(s.text for s in SENTENCES)
    for hit in search(tenant, venue, every_word, k=10):
        assert hit.venue_id == venue and hit.tenant_id == tenant


def test_cross_tenant_pair_returns_nothing() -> None:
    assert search("A", "B1", "closed Tuesday") == []
    assert search("B", "A1", "dinner") == []


def test_top_k_limit() -> None:
    assert len(search("A", "A1", "dinner parties staff vegetarian", k=3)) <= 3
