"""Shared pytest fixtures and fakes."""

from pathlib import Path

import pytest

from domino.models import Article, ArticleGraph, Entity, Relation, RetrievedDoc


class FakeLLM:
    """Stand-in for LLMClient.

    `answer` returns a canned string and records the last prompt.
    `answer_json` pops responses from a queue, in the order they were enqueued.
    Tests that exercise extraction enqueue an entities-JSON then a relations-JSON.
    """

    def __init__(
        self,
        response: str = "canned answer with [article_01] citation.",
        json_responses: list[str] | None = None,
    ):
        self.response = response
        self.last_prompt: str | None = None
        self._json_queue: list[str] = list(json_responses) if json_responses else []
        self.json_prompts: list[str] = []

    def answer(self, prompt: str) -> str:
        self.last_prompt = prompt
        return self.response

    def answer_json(self, prompt: str) -> str:
        self.json_prompts.append(prompt)
        if not self._json_queue:
            raise AssertionError("FakeLLM.answer_json called with empty queue")
        return self._json_queue.pop(0)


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
def sample_article_graphs() -> list[ArticleGraph]:
    """A small graph: Bank X depositors are Y and Z; Z supplies W; W is unrelated to bank.

    Topology:
        Bank X <-- Company Y
        Bank X <-- Company Z
        Company Z --supplier_of--> Company W

    Distances from Bank X:  Y=1, Z=1, W=2.
    """
    return [
        ArticleGraph(
            article_id="article_01",
            entities=[Entity(name="Bank X", type="bank")],
            relations=[],
        ),
        ArticleGraph(
            article_id="article_02",
            entities=[
                Entity(name="Company Y", type="company"),
                Entity(name="Bank X", type="bank"),
            ],
            relations=[
                Relation(source="Company Y", relation="depositor_of", target="Bank X"),
            ],
        ),
        ArticleGraph(
            article_id="article_03",
            entities=[
                Entity(name="Company Z", type="company"),
                Entity(name="Bank X", type="bank"),
                Entity(name="Company W", type="company"),
            ],
            relations=[
                Relation(source="Company Z", relation="depositor_of", target="Bank X"),
                Relation(source="Company Z", relation="supplier_of", target="Company W"),
            ],
        ),
        ArticleGraph(
            article_id="article_04",
            entities=[Entity(name="Company W", type="company")],
            relations=[],
        ),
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
