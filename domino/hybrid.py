"""Hybrid retriever: fuses dense vector similarity with graph-expansion membership.

Flow:
  1. extract entity names from the query by substring-matching known entity names
  2. expand those seeds N hops in the graph -> reachable entity set
  3. collect articles that mention any reachable entity -> graph-hit set
  4. ask the vector retriever for all articles' scores
  5. fuse: final = alpha * vector_score + (1 - alpha) * graph_score
     where graph_score is 1.0 if the article is in the graph-hit set, else 0.0
  6. return the top-k fused results

Substring matching is a deliberate cost/quality trade. Eval will tell us if it
fails on any case; the escape hatch is an LLM call to extract query entities.
"""

from __future__ import annotations

from typing import Protocol

from domino.graph import GraphStore
from domino.models import RetrievedDoc


class RetrieverProtocol(Protocol):
    def search(self, query: str, k: int) -> list[RetrievedDoc]: ...


class HybridRetriever:
    def __init__(
        self,
        retriever: RetrieverProtocol,
        graph: GraphStore,
        alpha: float = 0.5,
        hops: int = 2,
    ):
        if not 0.0 <= alpha <= 1.0:
            raise ValueError(f"alpha must be in [0, 1], got {alpha}")
        if hops < 0:
            raise ValueError(f"hops must be non-negative, got {hops}")
        self._retriever = retriever
        self._graph = graph
        self._alpha = alpha
        self._hops = hops

    def _seed_entities(self, query: str) -> list[str]:
        q_lower = query.lower()
        return [name for name in self._graph.entity_names if name.lower() in q_lower]

    def _graph_scores(self, query: str) -> dict[str, float]:
        seeds = self._seed_entities(query)
        if not seeds:
            return {}
        reachable = self._graph.expand(seeds, hops=self._hops)
        hit_articles = self._graph.articles_for(reachable)
        return {aid: 1.0 for aid in hit_articles}

    def search(self, query: str, k: int) -> list[RetrievedDoc]:
        if k <= 0:
            raise ValueError(f"k must be positive, got {k}")

        all_docs = self._retriever.search(query, k=10_000)
        graph_scores = self._graph_scores(query)

        fused: list[RetrievedDoc] = []
        for doc in all_docs:
            graph_score = graph_scores.get(doc.article_id, 0.0)
            final = self._alpha * doc.score + (1.0 - self._alpha) * graph_score
            fused.append(
                RetrievedDoc(
                    article_id=doc.article_id,
                    text=doc.text,
                    score=final,
                )
            )

        fused.sort(key=lambda d: d.score, reverse=True)
        return fused[: min(k, len(fused))]
