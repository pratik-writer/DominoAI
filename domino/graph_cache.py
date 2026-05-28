"""Disk cache for extracted ArticleGraphs.

Stores a JSON file mapping article_id -> {hash, graph}. On load:
  - any article whose hash matches the cached hash is reused as-is
  - any article whose hash differs, or that is missing from the cache, is
    re-extracted via the LLM
  - any cached article id that no longer exists in the corpus is dropped

Failure to read the cache file is non-fatal: we treat it as empty and rebuild.
Writing happens once at the end of build_graph_cache, never partially.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from domino.extraction import extract_article_graph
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
    path.write_text(json.dumps(cache, indent=2), encoding="utf-8")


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
            except (KeyError, ValidationError):
                graph = None
        else:
            graph = None

        if graph is None:
            graph = extract_article_graph(article, llm)
            rebuilt += 1

        result.append(graph)
        fresh_cache[article.id] = {
            "hash": article_hash,
            "graph": graph.model_dump(),
        }

    _save_cache(cache_path, fresh_cache)
    print(f"[graph cache] reused {len(articles) - rebuilt}, rebuilt {rebuilt}")
    return result
