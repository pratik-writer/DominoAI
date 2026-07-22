"""Tests for the FastAPI app using TestClient and a fake pipeline."""

import os
import pytest
from fastapi.testclient import TestClient

from domino.models import Answer, RetrievedDoc


class FakePipeline:
    def ask(self, query: str) -> Answer:
        return Answer(
            query=query,
            answer="fake answer",
            citations=[RetrievedDoc(article_id="a", text="t", score=0.5)],
        )


@pytest.fixture
def client():
    """Build a TestClient, skipping file loading for speed."""
    # Set env var to skip loading raw SEC filings
    os.environ["DOMINO_NO_LOAD_FILES"] = "1"

    import api as api_module

    with TestClient(api_module.app) as c:
        api_module.app.state.pipeline = FakePipeline()
        yield c

    # Clean up
    del os.environ["DOMINO_NO_LOAD_FILES"]


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_ask_returns_answer(client):
    r = client.post("/ask", json={"query": "real question"})
    assert r.status_code == 200
    body = r.json()
    assert body["query"] == "real question"
    assert body["answer"] == "fake answer"
    assert len(body["citations"]) == 1


def test_ask_rejects_empty_query(client):
    r = client.post("/ask", json={"query": ""})
    assert r.status_code == 422


def test_ask_rejects_oversized_query(client):
    r = client.post("/ask", json={"query": "x" * 2000})
    assert r.status_code == 422


def test_ask_rejects_missing_field(client):
    r = client.post("/ask", json={})
    assert r.status_code == 422
