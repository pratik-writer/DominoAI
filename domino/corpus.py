"""Load the article corpus from disk."""

from pathlib import Path

from domino.models import Article


def load_articles(data_dir: Path) -> list[Article]:
    if not data_dir.exists():
        raise FileNotFoundError(f"Data directory not found: {data_dir}")

    articles: list[Article] = []
    for path in sorted(data_dir.glob("*.txt")):
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        articles.append(Article(id=path.stem, text=text))

    if not articles:
        raise ValueError(f"No articles found in {data_dir}")

    return articles
