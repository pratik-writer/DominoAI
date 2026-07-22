"""Load the article corpus from disk."""

import os
from pathlib import Path

from domino.models import Article


def load_articles(data_dir: Path, limit: int | None = None) -> list[Article]:
    """Load articles from directory, optionally limiting to first N files.

    Args:
        data_dir: Directory containing .txt files
        limit: Max articles to load (useful for dev/test). None = load all.
               Can also be set via DOMINO_CORPUS_LIMIT env var.
    """
    if not data_dir.exists():
        raise FileNotFoundError(f"Data directory not found: {data_dir}")

    # Allow override via environment variable (for Docker/CI)
    if limit is None:
        limit_str = os.getenv("DOMINO_CORPUS_LIMIT")
        if limit_str:
            limit = int(limit_str)

    articles: list[Article] = []
    for path in sorted(data_dir.glob("**/*.txt")):
        if limit and len(articles) >= limit:
            break
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        articles.append(Article(id=path.stem, text=text))

    if not articles:
        raise ValueError(f"No articles found in {data_dir}")

    return articles
