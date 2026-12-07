"""Retrieval: filter by tenant and venue first, then rank sentences with BM25.

A small hand-written BM25 (no extra dependency). With only a few sentences per
venue, IDF is unstable, so unit tests pin the expected hits.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from agent.kb import Sentence, indexed_sentences

K1 = 1.5
B = 0.75
TOP_K = 3

# Common words and venue-name words carry no meaning after the venue filter.
_STOPWORDS = frozenset(
    """a an and are at be by can do does for from have i in is it its me my of on or
    our please tell the there this to what when where which who will with you your
    any about how much many harbor north south east venue restaurant""".split()
)
_TOKEN = re.compile(r"\d{1,2}:\d{2}|[a-z0-9]+")


def _stem(word: str) -> str:
    if word.isdigit() or ":" in word or len(word) <= 3:
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def tokenize(text: str) -> list[str]:
    """Lowercase, split into words and times, drop stopwords, light stemming."""
    return [_stem(t) for t in _TOKEN.findall(text.lower()) if t not in _STOPWORDS]


def search(tenant_id: str, venue_id: str, query: str, k: int = TOP_K) -> list[Sentence]:
    """Return up to ``k`` sentences of one venue that share a term with the query.

    The tenant and venue filter runs before any scoring, so sentences of other
    tenants or venues are never scored or returned. Empty list = NOT_FOUND.
    """
    pool = [
        s
        for s in indexed_sentences()
        if s.tenant_id == tenant_id and s.venue_id == venue_id
    ]
    q_terms = set(tokenize(query))
    if not pool or not q_terms:
        return []
    docs = [tokenize(s.text) for s in pool]
    n = len(docs)
    avgdl = sum(len(d) for d in docs) / n
    df = Counter(t for d in docs for t in set(d))
    scored: list[tuple[float, int]] = []
    for i, d in enumerate(docs):
        tf = Counter(d)
        score = 0.0
        for t in q_terms:
            if t not in tf:
                continue
            idf = math.log((n - df[t] + 0.5) / (df[t] + 0.5) + 1)
            score += (
                idf * tf[t] * (K1 + 1) / (tf[t] + K1 * (1 - B + B * len(d) / avgdl))
            )
        if score > 0:
            scored.append((score, i))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [pool[i] for _, i in scored[:k]]
