"""Tests for domino.graph_cache.

Verifies hash-based invalidation, selective rebuild, and graceful recovery
from a corrupt cache file. Uses FakeLLM to avoid real Groq calls.
"""

import json
from pathlib import Path

from domino.graph_cache import build_graph_cache
from domino.models import Article

from tests.conftest import FakeLLM


ENTITIES_JSON = json.dumps({"entities": [{"name": "Bank X", "type": "bank"}]})
ENTITIES_TWO_JSON = json.dumps({"entities": [
    {"name": "Bank X", "type": "bank"},
    {"name": "Company Y", "type": "company"},
]})
RELATIONS_JSON = json.dumps({"relations": [
    {"source": "Company Y", "relation": "depositor_of", "target": "Bank X"},
]})
EMPTY_RELATIONS_JSON = json.dumps({"relations": []})


def test_first_run_extracts_all(tmp_path: Path):
    articles = [
        Article(id="a", text="content of a"),
        Article(id="b", text="content of b"),
    ]
    llm = FakeLLM(json_responses=[ENTITIES_JSON, ENTITIES_JSON])
    cache_path = tmp_path / "cache.json"

    graphs = build_graph_cache(articles, llm, cache_path)
    assert len(graphs) == 2
    assert cache_path.exists()
    cached = json.loads(cache_path.read_text())
    assert set(cached.keys()) == {"a", "b"}


def test_second_run_with_unchanged_articles_reuses_cache(tmp_path: Path):
    articles = [Article(id="a", text="content of a")]
    cache_path = tmp_path / "cache.json"

    # First run: extraction happens.
    llm1 = FakeLLM(json_responses=[ENTITIES_JSON])
    build_graph_cache(articles, llm1, cache_path)

    # Second run: empty queue would crash if extraction ran, but cache hit.
    llm2 = FakeLLM(json_responses=[])
    graphs = build_graph_cache(articles, llm2, cache_path)
    assert len(graphs) == 1
    assert llm2.json_prompts == []


def test_edited_article_triggers_selective_rebuild(tmp_path: Path):
    """Edit one article; that one re-extracts, the other reuses."""
    articles = [
        Article(id="a", text="original content of a"),
        Article(id="b", text="content of b"),
    ]
    cache_path = tmp_path / "cache.json"

    llm1 = FakeLLM(json_responses=[ENTITIES_JSON, ENTITIES_JSON])
    build_graph_cache(articles, llm1, cache_path)

    # Edit article 'a' only.
    articles[0] = Article(id="a", text="EDITED content of a")

    # Only one extraction should fire; FakeLLM crashes if extra calls happen.
    llm2 = FakeLLM(json_responses=[ENTITIES_JSON])
    graphs = build_graph_cache(articles, llm2, cache_path)
    assert len(graphs) == 2
    assert len(llm2.json_prompts) == 1


def test_removed_article_dropped_from_cache(tmp_path: Path):
    """If an article is removed from the corpus, its cache entry is dropped."""
    articles = [
        Article(id="a", text="content of a"),
        Article(id="b", text="content of b"),
    ]
    cache_path = tmp_path / "cache.json"
    llm1 = FakeLLM(json_responses=[ENTITIES_JSON, ENTITIES_JSON])
    build_graph_cache(articles, llm1, cache_path)

    # Drop article 'b'.
    smaller = [Article(id="a", text="content of a")]
    llm2 = FakeLLM(json_responses=[])
    build_graph_cache(smaller, llm2, cache_path)

    cached = json.loads(cache_path.read_text())
    assert set(cached.keys()) == {"a"}


def test_corrupt_cache_file_triggers_rebuild(tmp_path: Path):
    """If the cache file is unreadable JSON, treat as empty and rebuild."""
    articles = [Article(id="a", text="content of a")]
    cache_path = tmp_path / "cache.json"
    cache_path.write_text("{not valid json", encoding="utf-8")

    llm = FakeLLM(json_responses=[ENTITIES_JSON])
    graphs = build_graph_cache(articles, llm, cache_path)
    assert len(graphs) == 1
    assert len(llm.json_prompts) == 1  # extracted, did not crash


def test_relations_round_trip_through_cache(tmp_path: Path):
    """An ArticleGraph with relations should survive a cache write+read."""
    articles = [Article(id="a", text="content of a")]
    cache_path = tmp_path / "cache.json"

    llm1 = FakeLLM(json_responses=[ENTITIES_TWO_JSON, RELATIONS_JSON])
    graphs1 = build_graph_cache(articles, llm1, cache_path)
    assert len(graphs1[0].relations) == 1

    # Reload from cache; relation should still be there.
    llm2 = FakeLLM(json_responses=[])
    graphs2 = build_graph_cache(articles, llm2, cache_path)
    assert len(graphs2[0].relations) == 1
    assert graphs2[0].relations[0].source == "Company Y"
