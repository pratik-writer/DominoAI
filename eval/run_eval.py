"""Evaluation harness for the Domino AI pipeline.

For each query in eval/queries.yaml, run the pipeline and compute:
  - retrieval_recall: fraction of expected_articles that appear in citations
  - entity_recall:    fraction of expected_entities mentioned in the answer

Prints a per-case table and aggregate scores. Exits with code 1 if either
aggregate falls below the configured threshold (useful as a CI gate).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml

from domino.config import get_settings
from domino.corpus import load_articles
from domino.graph import GraphStore
from domino.graph_cache import build_graph_cache
from domino.hybrid import HybridRetriever
from domino.llm import LLMClient
from domino.models import Answer
from domino.pipeline import RAGPipeline
from domino.retrieval import Retriever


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
        retrieval_recall=len(found_articles) / len(expected_articles),
        entity_recall=len(found_entities) / len(case.expected_entities),
        found_articles=found_articles,
        missing_articles=missing_articles,
        found_entities=found_entities,
        missing_entities=missing_entities,
    )


def build_pipeline() -> RAGPipeline:
    settings = get_settings()
    articles = load_articles(settings.data_dir)
    retriever = Retriever(articles, settings.embed_model)
    llm = LLMClient(settings.groq_api_key, settings.llm_model, settings.llm_temperature)

    article_graphs = build_graph_cache(articles, llm, settings.graph_cache_path)
    graph = GraphStore(article_graphs)
    hybrid = HybridRetriever(retriever, graph, settings.hybrid_alpha, settings.hybrid_hops)
    return RAGPipeline(hybrid, llm, settings.top_k)


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    cases = load_cases(project_root / "eval" / "queries.yaml")

    print(f"Running {len(cases)} eval cases...\n")
    pipeline = build_pipeline()

    results: list[CaseResult] = []
    for case in cases:
        answer = pipeline.ask(case.query)
        result = score_case(case, answer)
        results.append(result)

        print(f"[{result.name}]")
        print(f"  retrieval_recall = {result.retrieval_recall:.2f}  "
              f"(missing: {sorted(result.missing_articles) or '-'})")
        print(f"  entity_recall    = {result.entity_recall:.2f}  "
              f"(missing: {sorted(result.missing_entities) or '-'})")
        print(f"  answer:")
        for line in answer.answer.splitlines():
            print(f"    {line}")
        print()

    avg_retrieval = sum(r.retrieval_recall for r in results) / len(results)
    avg_entity = sum(r.entity_recall for r in results) / len(results)

    print("=" * 50)
    print(f"AVG retrieval_recall = {avg_retrieval:.2f}")
    print(f"AVG entity_recall    = {avg_entity:.2f}")
    print(f"Threshold            = {RECALL_THRESHOLD:.2f}")

    if avg_retrieval < RECALL_THRESHOLD or avg_entity < RECALL_THRESHOLD:
        print("\nFAIL: aggregate recall below threshold")
        return 1

    print("\nPASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
