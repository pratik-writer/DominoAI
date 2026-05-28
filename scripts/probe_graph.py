"""One-off probe: build the full graph cache for the corpus.

First run extracts everything (~16 Groq calls). Second run should report
"reused N, rebuilt 0". Edit one article and re-run: "reused N-1, rebuilt 1".
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from domino.config import get_settings
from domino.corpus import load_articles
from domino.graph import GraphStore
from domino.graph_cache import build_graph_cache
from domino.llm import LLMClient


def main() -> int:
    settings = get_settings()
    articles = load_articles(settings.data_dir)
    llm = LLMClient(settings.groq_api_key, settings.llm_model, settings.llm_temperature)

    cache_path = settings.data_dir / "graph_cache.json"
    article_graphs = build_graph_cache(articles, llm, cache_path)
    store = GraphStore(article_graphs)

    print()
    print(f"Graph: {len(store.entity_names)} entities")
    for name in sorted(store.entity_names):
        articles_for = store.articles_for({name})
        print(f"  - {name:35s} (in {len(articles_for)} article{'s' if len(articles_for) != 1 else ''})")

    print()
    print("Sample expansions (undirected, hops=2):")
    for seed in ["Meridian Bank", "Cascade Manufacturing"]:
        if store.has_entity(seed):
            reach = store.expand([seed], hops=2)
            print(f"  {seed} -> {sorted(reach)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
