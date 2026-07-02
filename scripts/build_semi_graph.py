"""Build the semiconductor cluster knowledge graph from real 10-K/20-F filings.

Runs the existing entity + relation extraction over the chunks produced by
scripts/fetch_filings.py. Per-chunk results are cached in
data/semi_graph_cache.json so re-runs only re-extract changed chunks.

    python scripts/build_semi_graph.py

Uses Lightning AI (credit-based, see LIGHTNING_API_KEY in .env) — no
free-tier rate limits to fight.
"""

from __future__ import annotations

from collections import Counter

from domino.config import get_settings
from domino.edgar import fetch_filings, filings_to_articles
from domino.graph import GraphStore
from domino.graph_cache import build_graph_cache
from domino.llm import LLMClient


def main() -> int:
    settings = get_settings()
    if not settings.sec_user_agent or "@" not in settings.sec_user_agent:
        print("ERROR: set SEC_USER_AGENT in .env")
        return 1

    print("Loading filings ...")
    filings = fetch_filings(settings.raw_filings_dir, settings.sec_user_agent)
    articles = filings_to_articles(filings)
    tickers = {a.id.split("_")[0] for a in articles}
    print(f"  {len(articles)} chunks across {len(tickers)} tickers\n")

    llm = LLMClient.from_settings(settings)
    cache_path = settings.data_dir / "semi_graph_cache.json"

    print(f"Extracting via {settings.llm_model} (cache: {cache_path.name}) ...")
    graphs = build_graph_cache(articles, llm, cache_path)
    print(f"  {len(graphs)} article graphs\n")

    all_entities = [e for g in graphs for e in g.entities]
    all_relations = [r for g in graphs for r in g.relations]
    print(f"Totals: {len(all_entities)} entity mentions, {len(all_relations)} relations\n")

    print("Entities by type:")
    for typ, n in Counter(e.type for e in all_entities).most_common():
        print(f"  {typ:12s} {n}")
    print()

    # Top entities — aliasing pain shows up here (TSMC vs Taiwan Semiconductor etc).
    entity_counts = Counter(e.name for e in all_entities)
    print(f"Unique entity names: {len(entity_counts)}")
    print("Top 30 by mention count:")
    for name, n in entity_counts.most_common(30):
        print(f"  {n:>4}  {name}")
    print()

    print("Relations by type:")
    for typ, n in Counter(r.relation for r in all_relations).most_common():
        print(f"  {typ:25s} {n}")
    print()

    store = GraphStore(graphs)
    print(f"GraphStore: {len(store.entity_names)} entity nodes "
          f"(collapsed from {len(entity_counts)} raw names)\n")

    merged = {}
    for raw in entity_counts:
        canon = store.canonical_name(raw)
        if canon != raw:
            merged.setdefault(canon, []).append(raw)
    if merged:
        print("Aliases collapsed:")
        for canon, variants in sorted(merged.items()):
            print(f"  {canon}  <-  {', '.join(sorted(variants))}")
        print()

    for seed in ["TSMC", "Taiwan Semiconductor Manufacturing Company", "ASML", "Intel"]:
        if store.has_entity(seed):
            reach2 = store.expand([seed], hops=2)
            print(f"  '{seed}' reaches {len(reach2)} entities in 2 hops")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
