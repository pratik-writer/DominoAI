"""In-memory knowledge graph over extracted entities and relations.

Holds a NetworkX MultiDiGraph plus an entity -> {article_ids} index.

Two query primitives:
  - expand(seed_names, hops): return all entity names reachable in <= N hops
    from any seed, treating edges as undirected for expansion
  - articles_for(entity_names): return article ids that mention any of these

The undirected-expansion choice matters: if Cascade is customer_of Helix
and Helix is depositor_of Meridian, then a query about Meridian should
reach Cascade. Following edge direction would stop at Helix.
"""

from __future__ import annotations

from collections import defaultdict

import networkx as nx

from domino.models import ArticleGraph


class GraphStore:
    def __init__(self, article_graphs: list[ArticleGraph]):
        self._graph: nx.MultiDiGraph = nx.MultiDiGraph()
        self._entity_to_articles: dict[str, set[str]] = defaultdict(set)
        self._entity_type: dict[str, str] = {}

        for ag in article_graphs:
            for entity in ag.entities:
                self._graph.add_node(entity.name, type=entity.type)
                self._entity_to_articles[entity.name].add(ag.article_id)
                self._entity_type[entity.name] = entity.type
            for rel in ag.relations:
                self._graph.add_edge(
                    rel.source,
                    rel.target,
                    relation=rel.relation,
                    article_id=ag.article_id,
                )

    @property
    def entity_names(self) -> list[str]:
        return list(self._graph.nodes)

    def has_entity(self, name: str) -> bool:
        return name in self._graph

    def expand(self, seed_names: list[str], hops: int) -> set[str]:
        seeds = {n for n in seed_names if n in self._graph}
        if not seeds or hops <= 0:
            return seeds
        undirected = self._graph.to_undirected(as_view=True)
        reachable: set[str] = set(seeds)
        frontier: set[str] = set(seeds)
        for _ in range(hops):
            next_frontier: set[str] = set()
            for node in frontier:
                next_frontier.update(undirected.neighbors(node))
            new_nodes = next_frontier - reachable
            if not new_nodes:
                break
            reachable.update(new_nodes)
            frontier = new_nodes
        return reachable

    def expand_with_distance(
        self, seed_names: list[str], hops: int
    ) -> dict[str, int]:
        """Return reachable entity names mapped to their min distance from any seed."""
        seeds = {n for n in seed_names if n in self._graph}
        if not seeds or hops < 0:
            return {n: 0 for n in seeds}
        undirected = self._graph.to_undirected(as_view=True)
        distances: dict[str, int] = {n: 0 for n in seeds}
        frontier: set[str] = set(seeds)
        for d in range(1, hops + 1):
            next_frontier: set[str] = set()
            for node in frontier:
                next_frontier.update(undirected.neighbors(node))
            new_nodes = next_frontier - distances.keys()
            if not new_nodes:
                break
            for n in new_nodes:
                distances[n] = d
            frontier = new_nodes
        return distances

    def article_distances(
        self, seed_names: list[str], hops: int
    ) -> dict[str, int]:
        """For each reachable article, the min distance from any seed to any
        entity that article mentions."""
        entity_dist = self.expand_with_distance(seed_names, hops)
        article_dist: dict[str, int] = {}
        for entity_name, dist in entity_dist.items():
            for article_id in self._entity_to_articles.get(entity_name, set()):
                prev = article_dist.get(article_id)
                if prev is None or dist < prev:
                    article_dist[article_id] = dist
        return article_dist

    def articles_for(self, entity_names: set[str]) -> set[str]:
        result: set[str] = set()
        for name in entity_names:
            result.update(self._entity_to_articles.get(name, set()))
        return result
