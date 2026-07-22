"""Tests for domino.graph.GraphStore."""

from domino.graph import GraphStore
from domino.models import ArticleGraph, Entity, Relation


def test_builds_nodes_and_edges(sample_article_graphs):
    store = GraphStore(sample_article_graphs)
    assert set(store.entity_names) == {"Bank X", "Company Y", "Company Z", "Company W"}


def test_articles_for_unions_correctly(sample_article_graphs):
    store = GraphStore(sample_article_graphs)
    # Bank X is mentioned in article_01, _02, and _03.
    assert store.articles_for({"Bank X"}) == {"article_01", "article_02", "article_03"}
    # Company W is mentioned in article_03 (where it appears as supplier target) and article_04.
    assert store.articles_for({"Company W"}) == {"article_03", "article_04"}


def test_expand_undirected_reaches_supplier_chain(sample_article_graphs):
    """Bank X --[depositor_of in reverse]--> Company Z --[supplier_of]--> Company W.

    Following directed edges from Bank X would not reach W (incoming edges).
    Undirected expansion must, because contagion is symmetric.
    """
    store = GraphStore(sample_article_graphs)
    reach = store.expand(["Bank X"], hops=2)
    assert reach == {"Bank X", "Company Y", "Company Z", "Company W"}


def test_expand_zero_hops_returns_seeds_only(sample_article_graphs):
    store = GraphStore(sample_article_graphs)
    assert store.expand(["Bank X"], hops=0) == {"Bank X"}


def test_expand_unknown_seed_returns_empty(sample_article_graphs):
    store = GraphStore(sample_article_graphs)
    assert store.expand(["Nonexistent Inc"], hops=2) == set()


def test_expand_with_distance_is_min_distance(sample_article_graphs):
    store = GraphStore(sample_article_graphs)
    distances = store.expand_with_distance(["Bank X"], hops=2)
    assert distances == {
        "Bank X": 0,
        "Company Y": 1,
        "Company Z": 1,
        "Company W": 2,
    }


def test_article_distances_takes_min_across_entities(sample_article_graphs):
    """article_03 mentions both Company Z (dist 1 from Bank X) and Company W (dist 2).
    The article's distance should be 1 (the min)."""
    store = GraphStore(sample_article_graphs)
    article_dist = store.article_distances(["Bank X"], hops=2)
    assert article_dist["article_01"] == 0  # Bank X is in article_01
    assert article_dist["article_02"] == 0  # Bank X also in article_02
    assert article_dist["article_03"] == 0  # Bank X also in article_03
    assert article_dist["article_04"] == 2  # only Company W (dist 2)


def test_multiedge_preserves_provenance():
    """Two articles asserting the same edge should produce two parallel edges,
    each tagged with its source article."""
    graphs = [
        ArticleGraph(
            article_id="art_a",
            entities=[Entity(name="A", type="company"), Entity(name="B", type="bank")],
            relations=[Relation(source="A", relation="depositor_of", target="B")],
        ),
        ArticleGraph(
            article_id="art_b",
            entities=[Entity(name="A", type="company"), Entity(name="B", type="bank")],
            relations=[Relation(source="A", relation="depositor_of", target="B")],
        ),
    ]
    store = GraphStore(graphs)
    # MultiDiGraph: two edges between A and B, one per article.
    edges = list(store._graph.edges(data=True))
    assert len(edges) == 2
    article_ids = {data["article_id"] for _, _, data in edges}
    assert article_ids == {"art_a", "art_b"}
