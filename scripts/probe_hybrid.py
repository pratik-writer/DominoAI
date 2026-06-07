"""One-off probe: compare vector-only vs hybrid retrieval on the multi-hop query.

This is the query that failed in Phase 1 (Cascade scored 0.435 vs cutoff 0.451)
and that motivated the entire knowledge graph. We expect hybrid to surface
article_04 (Cascade) in the top results because the graph reaches it from
'Meridian' via Helix.
"""

from __future__ import annotations

import sys

from domino.config import get_settings
from domino.corpus import load_articles
from domino.graph import GraphStore
from domino.graph_cache import build_graph_cache
from domino.hybrid import HybridRetriever
from domino.llm import LLMClient
from domino.retrieval import Retriever


QUERY = "Which automakers might face supply chain disruption from the Meridian Bank crisis?"


def main() -> int:
    settings = get_settings()
    articles = load_articles(settings.data_dir)
    retriever = Retriever(articles, settings.embed_model)
    llm = LLMClient(settings.groq_api_key, settings.llm_model, settings.llm_temperature)

    article_graphs = build_graph_cache(articles, llm, settings.graph_cache_path)
    graph = GraphStore(article_graphs)
    hybrid = HybridRetriever(retriever, graph, settings.hybrid_alpha, settings.hybrid_hops)

    print(f"Query: {QUERY}\n")

    print("=== Vector-only top 6 ===")
    for d in retriever.search(QUERY, k=6):
        print(f"  {d.article_id}  score={d.score:+.3f}")
    print()

    print(f"=== Hybrid (alpha={settings.hybrid_alpha}, hops={settings.hybrid_hops}) top 6 ===")
    for d in hybrid.search(QUERY, k=6):
        print(f"  {d.article_id}  fused={d.score:+.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
