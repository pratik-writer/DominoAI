"""Tests for domino.hybrid.HybridRetriever.

We use a FakeRetriever (returns hand-built scored docs) and a real GraphStore
(its behavior is already covered by test_graph.py). No LLM, no embeddings.
"""

import pytest

from domino.graph import GraphStore
from domino.hybrid import HybridRetriever
from domino.models import RetrievedDoc

from tests.conftest import FakeRetriever


def make_docs(scores: dict[str, float]) -> list[RetrievedDoc]:
    return [
        RetrievedDoc(article_id=aid, text=f"text of {aid}", score=score)
        for aid, score in scores.items()
    ]


def test_search_includes_graph_reachable_articles(sample_article_graphs):
    """A graph-hit article with a low vector score should beat a non-hit
    article with a moderately higher score, given alpha=0.5."""
    docs = make_docs({
        "article_01": 0.50,  # mentions Bank X (graph-reachable)
        "article_04": 0.30,  # mentions Company W (graph-reachable via Z)
        "article_99": 0.55,  # mentions nothing in graph
    })
    retriever = FakeRetriever(docs)
    graph = GraphStore(sample_article_graphs)
    hybrid = HybridRetriever(retriever, graph, alpha=0.5, hops=2)

    results = hybrid.search("about Bank X", k=3)
    ranked = [r.article_id for r in results]
    # article_99 has highest vector but no graph signal -> drops to last.
    assert ranked[-1] == "article_99"
    # The two graph-hit articles rank above it.
    assert set(ranked[:2]) == {"article_01", "article_04"}


def test_alpha_one_collapses_to_vector_only(sample_article_graphs):
    docs = make_docs({"article_01": 0.50, "article_99": 0.55})
    retriever = FakeRetriever(docs)
    graph = GraphStore(sample_article_graphs)
    hybrid = HybridRetriever(retriever, graph, alpha=1.0, hops=2)

    results = hybrid.search("about Bank X", k=2)
    # alpha=1.0 means graph contributes nothing; original vector order preserved.
    assert [r.article_id for r in results] == ["article_99", "article_01"]


def test_alpha_zero_collapses_to_graph_only(sample_article_graphs):
    """All graph-hit articles tie at score 1.0; non-hits at 0.0.
    Within the tie, original order is preserved by stable sort."""
    docs = make_docs({"article_99": 0.99, "article_01": 0.10, "article_04": 0.05})
    retriever = FakeRetriever(docs)
    graph = GraphStore(sample_article_graphs)
    hybrid = HybridRetriever(retriever, graph, alpha=0.0, hops=2)

    results = hybrid.search("about Bank X", k=3)
    ranked = [r.article_id for r in results]
    # Both graph-hits rank above the non-hit, regardless of vector score.
    assert ranked[0] in {"article_01", "article_04"}
    assert ranked[1] in {"article_01", "article_04"}
    assert ranked[2] == "article_99"


def test_no_seed_match_falls_back_to_vector_only(sample_article_graphs):
    """If the query mentions no known entity name, graph_score is 0 for all
    docs, so fused score = alpha * vector_score. Order is preserved."""
    docs = make_docs({"article_01": 0.50, "article_99": 0.55})
    retriever = FakeRetriever(docs)
    graph = GraphStore(sample_article_graphs)
    hybrid = HybridRetriever(retriever, graph, alpha=0.5, hops=2)

    # No graph entity name appears in this query.
    results = hybrid.search("a vague unrelated query", k=2)
    assert [r.article_id for r in results] == ["article_99", "article_01"]


def test_seed_match_is_case_insensitive(sample_article_graphs):
    docs = make_docs({"article_01": 0.30, "article_99": 0.50})
    retriever = FakeRetriever(docs)
    graph = GraphStore(sample_article_graphs)
    hybrid = HybridRetriever(retriever, graph, alpha=0.5, hops=2)

    results = hybrid.search("about bank x and its trouble", k=2)
    ranked = [r.article_id for r in results]
    # Lowercase mention of "bank x" should still match Bank X in the graph.
    assert ranked[0] == "article_01"


def test_top_k_bounds_results(sample_article_graphs):
    docs = make_docs({"article_01": 0.5, "article_02": 0.4, "article_03": 0.3})
    retriever = FakeRetriever(docs)
    graph = GraphStore(sample_article_graphs)
    hybrid = HybridRetriever(retriever, graph, alpha=0.5, hops=2)

    assert len(hybrid.search("Bank X", k=2)) == 2
    assert len(hybrid.search("Bank X", k=10)) == 3  # capped at corpus size


def test_invalid_alpha_raises(sample_article_graphs):
    retriever = FakeRetriever([])
    graph = GraphStore(sample_article_graphs)
    with pytest.raises(ValueError, match="alpha"):
        HybridRetriever(retriever, graph, alpha=1.5, hops=2)


def test_invalid_k_raises(sample_article_graphs):
    retriever = FakeRetriever([])
    graph = GraphStore(sample_article_graphs)
    hybrid = HybridRetriever(retriever, graph, alpha=0.5, hops=2)
    with pytest.raises(ValueError, match="k"):
        hybrid.search("Bank X", k=0)
