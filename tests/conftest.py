"""Shared pytest fixtures and fakes."""

from pathlib import Path

import pytest

from domino.models import Article, RetrievedDoc


class FakeLLM:
    """Stand-in for LLMClient. Records the last prompt; returns a canned answer."""

    def __init__(self, response: str = "canned answer with [article_01] citation."):
        self.response = response
        self.last_prompt: str | None = None

    def answer(self, prompt: str) -> str:
        self.last_prompt = prompt
        return self.response


class FakeRetriever:
    """Stand-in for Retriever. Returns pre-built RetrievedDoc list, slicing to k."""

    def __init__(self, docs: list[RetrievedDoc]):
        self._docs = docs

    def search(self, query: str, k: int) -> list[RetrievedDoc]:
        return self._docs[:k]


@pytest.fixture
def sample_articles() -> list[Article]:
    return [
        Article(id="article_01", text="Bank X faces a liquidity crisis."),
        Article(id="article_02", text="Company Y has deposits at Bank X."),
        Article(id="article_03", text="Unrelated article about weather."),
    ]


@pytest.fixture
def sample_retrieved_docs(sample_articles) -> list[RetrievedDoc]:
    return [
        RetrievedDoc(article_id=a.id, text=a.text, score=0.9 - 0.1 * i)
        for i, a in enumerate(sample_articles)
    ]


@pytest.fixture
def tmp_corpus_dir(tmp_path: Path) -> Path:
    (tmp_path / "a.txt").write_text("First article body.", encoding="utf-8")
    (tmp_path / "b.txt").write_text("Second article body.", encoding="utf-8")
    return tmp_path


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def fake_retriever(sample_retrieved_docs) -> FakeRetriever:
    return FakeRetriever(sample_retrieved_docs)
