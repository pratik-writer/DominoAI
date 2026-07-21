"""Disk cache for extracted ArticleGraphs.

Stores a JSON file mapping article_id -> {hash, graph}. On load:
  - any article whose hash matches the cached hash is reused as-is
  - any article whose hash differs, or that is missing from the cache, is
    re-extracted via the LLM
  - any cached article id that no longer exists in the corpus is dropped

Failure to read the cache file is non-fatal: we treat it as empty and rebuild.
We write after every fresh extraction so an interrupted run preserves all
completed chunks (LLM calls are slow and rate-limited; losing them is
expensive).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import ValidationError

from domino.extraction import extract_article_graph, _filter_noise_entities
from domino.llm import LLMClient
from domino.models import Article, ArticleGraph


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load_cache(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def _save_cache(path: Path, cache: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    tmp.replace(path)


def build_graph_cache(
    articles: list[Article], llm: LLMClient, cache_path: Path
) -> list[ArticleGraph]:
    cache = _load_cache(cache_path)
    result: list[ArticleGraph] = []
    fresh_cache: dict[str, dict] = {}
    rebuilt = 0

    for article in articles:
        article_hash = _hash_text(article.text)
        cached = cache.get(article.id)

        if cached and cached.get("hash") == article_hash:
            try:
                graph = ArticleGraph.model_validate(cached["graph"])
                graph.entities = _filter_noise_entities(graph.entities)
            except (KeyError, ValidationError):
                graph = None
        else:
            graph = None

        was_fresh = graph is None
        if was_fresh:
            graph = extract_article_graph(article, llm)
            rebuilt += 1

        result.append(graph)
        fresh_cache[article.id] = {
            "hash": article_hash,
            "graph": graph.model_dump(),
        }

        # Persist after every fresh extraction. Reused entries don't need
        # writes — they're already on disk in `cache`.
        if was_fresh:
            _save_cache(cache_path, fresh_cache)

    _save_cache(cache_path, fresh_cache)
    print(f"[graph cache] reused {len(articles) - rebuilt}, rebuilt {rebuilt}")
    return result
