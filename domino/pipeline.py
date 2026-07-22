"""End-to-end RAG pipeline: query -> retrieve -> prompt -> LLM -> Answer."""

from __future__ import annotations

from typing import Protocol

from domino.llm import LLMClient
from domino.models import Answer, RetrievedDoc


class RetrieverProtocol(Protocol):
    def search(self, query: str, k: int) -> list[RetrievedDoc]: ...


PROMPT_TEMPLATE = """You are a financial risk analyst. Using ONLY the articles below, answer the user's question. Identify direct and indirect exposure paths. Cite the article id (e.g. [article_03]) for each claim. If the articles do not contain enough information, say so.

ARTICLES:
{context}

QUESTION: {query}

ANSWER:"""


def build_prompt(query: str, docs: list[RetrievedDoc]) -> str:
    context = "\n\n---\n\n".join(f"[{d.article_id}]\n{d.text}" for d in docs)
    return PROMPT_TEMPLATE.format(context=context, query=query)


class RAGPipeline:
    def __init__(self, retriever: RetrieverProtocol, llm: LLMClient, top_k: int):
        self._retriever = retriever
        self._llm = llm
        self._top_k = top_k

    def ask(self, query: str) -> Answer:
        query = query.strip()
        if not query:
            raise ValueError("query must not be empty")

        docs = self._retriever.search(query, self._top_k)
        prompt = build_prompt(query, docs)
        answer_text = self._llm.answer(prompt)

        return Answer(query=query, answer=answer_text, citations=docs)
