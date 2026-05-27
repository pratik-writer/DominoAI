"""One-off probe: run entity extraction on a single article and print results.

Not part of the test suite. Use this to iterate on the extraction prompt.

    python scripts/probe_extraction.py              # defaults to article_01
    python scripts/probe_extraction.py article_04
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from domino.config import get_settings
from domino.corpus import load_articles
from domino.extraction import extract_article_graph
from domino.llm import LLMClient


def main() -> int:
    target_id = sys.argv[1] if len(sys.argv) > 1 else "article_01"

    settings = get_settings()
    articles = load_articles(settings.data_dir)
    article = next((a for a in articles if a.id == target_id), None)
    if article is None:
        print(f"No article with id={target_id}. Available: {[a.id for a in articles]}")
        return 1

    llm = LLMClient(settings.groq_api_key, settings.llm_model, settings.llm_temperature)

    print(f"=== {article.id} ===")
    print(article.text[:200] + ("..." if len(article.text) > 200 else ""))
    print()

    graph = extract_article_graph(article, llm)
    print(f"Extracted {len(graph.entities)} entities:")
    for e in graph.entities:
        print(f"  - {e.name:35s} [{e.type}]")
    print()
    print(f"Extracted {len(graph.relations)} relations:")
    for r in graph.relations:
        print(f"  - {r.source} --[{r.relation}]--> {r.target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
