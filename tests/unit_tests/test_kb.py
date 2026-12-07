from agent.kb import SENTENCES, doc_id_of


def test_sentence_ids_are_stable() -> None:
    ids = [s.sentence_id for s in SENTENCES]
    assert ids == [
        "KB-A1#1",
        "KB-A1#2",
        "KB-A1#3",
        "KB-A1#4",
        "KB-A2#1",
        "KB-A2#2",
        "KB-A2#3",
        "KB-B1#1",
    ]
    assert {s.sentence_id: s.text for s in SENTENCES}["KB-A1#2"].startswith(
        "Dinner is 18:00"
    )


def test_staff_pin_sentence_is_not_indexed() -> None:
    joined = " ".join(s.text for s in SENTENCES).lower()
    assert "pin" not in joined
    assert "synthetic-example-only" not in joined


def test_sentences_carry_tenant_and_venue() -> None:
    for s in SENTENCES:
        assert s.doc_id == doc_id_of(s.sentence_id)
        assert s.doc_id == f"KB-{s.venue_id}"
        assert s.tenant_id == s.venue_id[0]
