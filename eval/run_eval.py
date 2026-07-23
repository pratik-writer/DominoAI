"""Evaluation harness for the Domino AI pipeline.

For each query in the selected query suite, run the pipeline and compute:
  - retrieval_recall: fraction of expected_articles that appear in citations
  - entity_recall:    fraction of expected_entities mentioned in the answer

Prints a per-case table and aggregate scores. Exits with code 1 if either
aggregate falls below the configured threshold (useful as a CI gate).

Usage:
  python eval/run_eval.py              # runs semiconductor suite (default)
  python eval/run_eval.py --suite semi # same
  python eval/run_eval.py --suite bank # original Meridian Bank suite
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

from domino.config import get_settings
from domino.graph import GraphStore
from domino.graph_cache import _load_cache
from domino.hybrid import HybridRetriever
from domino.llm import LLMClient
from domino.models import Answer, ArticleGraph, RetrievedDoc
from domino.pipeline import RAGPipeline


RECALL_THRESHOLD = 0.6


@dataclass
class EvalCase:
    name: str
    query: str
    expected_articles: list[str]
    expected_entities: list[str]


@dataclass
class CaseResult:
    name: str
    retrieval_recall: float
    entity_recall: float
    found_articles: set[str]
    missing_articles: set[str]
    found_entities: set[str]
    missing_entities: set[str]


def load_cases(path: Path) -> list[EvalCase]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [EvalCase(**case) for case in raw]


def score_case(case: EvalCase, answer: Answer) -> CaseResult:
    cited_ids = {c.article_id for c in answer.citations}
    expected_articles = set(case.expected_articles)
    found_articles = cited_ids & expected_articles
    missing_articles = expected_articles - cited_ids

    answer_lower = answer.answer.lower()
    found_entities = {e for e in case.expected_entities if e.lower() in answer_lower}
    missing_entities = set(case.expected_entities) - found_entities

    return CaseResult(
        name=case.name,
        retrieval_recall=len(found_articles) / len(expected_articles) if expected_articles else 1.0,
        entity_recall=len(found_entities) / len(case.expected_entities) if case.expected_entities else 1.0,
        found_articles=found_articles,
        missing_articles=missing_articles,
        found_entities=found_entities,
        missing_entities=missing_entities,
    )


class GraphRetriever:
    """Keyword retriever over graph entity/relation text (no embeddings needed)."""

    def __init__(self, article_graphs: list[ArticleGraph]):
        self._docs = []
        for g in article_graphs:
            lines = []
            for e in g.entities:
                lines.append(f"{e.name} ({e.type})")
            for r in g.relations:
                lines.append(f"{r.source} --[{r.relation}]--> {r.target}")
            if lines:
                self._docs.append(RetrievedDoc(
                    article_id=g.article_id,
                    text="\n".join(lines),
                    score=0.0,
                ))

    def search(self, query: str, k: int) -> list[RetrievedDoc]:
        q_lower = query.lower()
        scored = []
        for doc in self._docs:
            score = sum(1 for term in q_lower.split() if term in doc.text.lower())
            if score > 0:
                scored.append(RetrievedDoc(article_id=doc.article_id, text=doc.text, score=float(score)))
        scored.sort(key=lambda d: d.score, reverse=True)
        return scored[:k]


def build_pipeline() -> RAGPipeline:
    settings = get_settings()
    llm = LLMClient.from_settings(settings)

    cache = _load_cache(settings.graph_cache_path)
    article_graphs = [
        ArticleGraph.model_validate(entry["graph"])
        for entry in cache.values()
        if "graph" in entry
    ]

    retriever = GraphRetriever(article_graphs)
    graph = GraphStore(article_graphs)
    hybrid = HybridRetriever(retriever, graph, settings.hybrid_alpha, settings.hybrid_hops)
    return RAGPipeline(hybrid, llm, settings.top_k)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run evaluation suite")
    parser.add_argument("--suite", choices=["semi", "bank"], default="semi",
                        help="Query suite to run (default: semi)")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent.parent
    if args.suite == "semi":
        query_file = project_root / "eval" / "semi_queries.yaml"
    else:
        query_file = project_root / "eval" / "queries.yaml"

    cases = load_cases(query_file)
    print(f"Running {len(cases)} eval cases ({args.suite} suite)...\n")
    pipeline = build_pipeline()

    results: list[CaseResult] = []
    for case in cases:
        print(f"  [{case.name}] querying...", end="", flush=True)
        answer = pipeline.ask(case.query)
        result = score_case(case, answer)
        results.append(result)

        print(f" retrieval={result.retrieval_recall:.2f} entity={result.entity_recall:.2f}")
        if result.missing_articles:
            print(f"    missing articles: {sorted(result.missing_articles)}")
        if result.missing_entities:
            print(f"    missing entities: {sorted(result.missing_entities)}")

    avg_retrieval = sum(r.retrieval_recall for r in results) / len(results)
    avg_entity = sum(r.entity_recall for r in results) / len(results)

    print("\n" + "=" * 50)
    print(f"{'Case':<25} {'Retrieval':>10} {'Entity':>10}")
    print("-" * 50)
    for r in results:
        print(f"{r.name:<25} {r.retrieval_recall:>10.2f} {r.entity_recall:>10.2f}")
    print("-" * 50)
    print(f"{'AVERAGE':<25} {avg_retrieval:>10.2f} {avg_entity:>10.2f}")
    print(f"{'THRESHOLD':<25} {RECALL_THRESHOLD:>10.2f} {RECALL_THRESHOLD:>10.2f}")
    print("=" * 50)

    if avg_retrieval < RECALL_THRESHOLD or avg_entity < RECALL_THRESHOLD:
        print("\nFAIL: aggregate recall below threshold")
        return 1

    print("\nPASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
