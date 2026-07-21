"""Backtest demo: TSMC supply chain disruption scenario.

Traces financial contagion through the semiconductor knowledge graph:
"If TSMC faced supply chain disruption, who would be exposed?"

Shows exposure at each hop distance with relation types and article evidence.

    python scripts/backtest_tsmc.py
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from domino.config import get_settings
from domino.graph import GraphStore
from domino.graph_cache import _load_cache
from domino.models import ArticleGraph
from domino.extraction import _filter_noise_entities


def main() -> int:
    settings = get_settings()

    # Load cached graph
    cache_path = settings.data_dir / "semi_graph_cache.json"
    cache = _load_cache(cache_path)
    if not cache:
        print("ERROR: graph cache not found or empty")
        return 1

    # Build graph from cache
    article_graphs = []
    for article_id, entry in cache.items():
        try:
            graph = ArticleGraph.model_validate(entry["graph"])
            graph.entities = _filter_noise_entities(graph.entities)
            article_graphs.append(graph)
        except Exception:
            continue

    store = GraphStore(article_graphs)
    print(f"\n{'='*70}")
    print(f"Supply Chain Disruption Backtest: TSMC")
    print(f"{'='*70}\n")

    # Scenario setup
    seed = "TSMC"
    if not store.has_entity(seed):
        print(f"ERROR: {seed} not found in graph")
        return 1

    canonical_seed = store.canonical_name(seed)
    print(f"Trigger Entity: {canonical_seed}")
    print(f"Graph Size: {len(store.entity_names)} entities, exposure analysis follows...\n")

    # Expand to find exposed entities with distances
    distances = store.expand_with_distance([seed], hops=3)
    if seed in distances:
        del distances[seed]  # Remove seed itself

    # Get articles for the seed
    seed_articles = store.articles_for({canonical_seed})
    print(f"Seed entity appears in {len(seed_articles)} articles\n")

    # Group by distance and collect relation types
    by_distance: dict[int, list[tuple[str, int]]] = defaultdict(list)
    entity_to_relations: dict[str, set[str]] = defaultdict(set)

    for entity, dist in distances.items():
        by_distance[dist].append(entity)

        # Find relation types connecting seed <-> entity in the MultiDiGraph
        # Check both directions: seed -> entity and entity -> seed
        if store._graph.has_edge(canonical_seed, entity):
            edges = store._graph.get_edge_data(canonical_seed, entity)
            for edge_data in edges.values():
                entity_to_relations[entity].add(edge_data.get("relation", "unknown"))
        if store._graph.has_edge(entity, canonical_seed):
            edges = store._graph.get_edge_data(entity, canonical_seed)
            for edge_data in edges.values():
                entity_to_relations[entity].add(edge_data.get("relation", "unknown"))

    # Count articles per entity
    entity_article_counts = {}
    for entity in distances:
        articles = store.articles_for({entity})
        entity_article_counts[entity] = len(articles)

    # Print exposure by distance
    for hop in sorted(by_distance.keys()):
        entities = by_distance[hop]
        entities.sort(key=lambda e: entity_article_counts.get(e, 0), reverse=True)
        entities = [e for e in entities if entity_article_counts.get(e, 0) > 0]  # Skip noise

        if hop == 1:
            header = "DIRECT EXPOSURE (1 hop from TSMC):"
        elif hop == 2:
            header = "INDIRECT EXPOSURE (2 hops):"
        else:
            header = f"TERTIARY EXPOSURE ({hop} hops):"

        print(f"{header}")
        for entity in entities[:15]:  # Top 15 per distance level
            article_count = entity_article_counts.get(entity, 0)
            relations = ", ".join(sorted(entity_to_relations.get(entity, {"unknown"})))
            print(f"  {entity:40s} ({relations:20s}) {article_count:2d} articles")
        if len(entities) > 15:
            print(f"  ... and {len(entities) - 15} more entities")
        print()

    # Summary
    total_exposed = len(distances)
    by_hop_count = {h: len(by_distance[h]) for h in by_distance}
    print(f"{'='*70}")
    print(f"EXPOSURE SUMMARY")
    print(f"{'='*70}")
    print(f"Total exposed entities: {total_exposed}")
    for hop in sorted(by_distance.keys()):
        count = by_hop_count[hop]
        print(f"  Distance {hop} hops: {count:2d} entities")
    print()

    # Top 10 at-risk entities by article mention
    print(f"TOP 10 AT-RISK ENTITIES (by article coverage):")
    sorted_by_articles = sorted(
        entity_article_counts.items(),
        key=lambda x: -x[1]
    )
    for i, (entity, count) in enumerate(sorted_by_articles[:10], 1):
        dist = distances.get(entity, 0)
        relations = ", ".join(sorted(entity_to_relations.get(entity, {"unknown"})))
        print(f"  {i:2d}. {entity:35s} dist={dist} articles={count} ({relations})")

    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
