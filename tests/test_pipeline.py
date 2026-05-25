"""Tests for build_prompt and RAGPipeline.ask using fakes."""

import pytest

from domino.models import Answer
from domino.pipeline import RAGPipeline, build_prompt


def test_build_prompt_includes_query(sample_retrieved_docs):
    prompt = build_prompt("Who has exposure?", sample_retrieved_docs)
    assert "Who has exposure?" in prompt


def test_build_prompt_includes_all_article_ids(sample_retrieved_docs):
    prompt = build_prompt("anything", sample_retrieved_docs)
    for doc in sample_retrieved_docs:
        assert f"[{doc.article_id}]" in prompt


def test_build_prompt_includes_all_article_texts(sample_retrieved_docs):
    prompt = build_prompt("anything", sample_retrieved_docs)
    for doc in sample_retrieved_docs:
        assert doc.text in prompt


def test_pipeline_ask_returns_answer(fake_retriever, fake_llm):
    pipeline = RAGPipeline(fake_retriever, fake_llm, top_k=2)
    result = pipeline.ask("What happened?")
    assert isinstance(result, Answer)
    assert result.query == "What happened?"
    assert result.answer == fake_llm.response
    assert len(result.citations) == 2


def test_pipeline_passes_query_into_prompt(fake_retriever, fake_llm):
    pipeline = RAGPipeline(fake_retriever, fake_llm, top_k=2)
    pipeline.ask("specific test query")
    assert "specific test query" in fake_llm.last_prompt


def test_pipeline_empty_query_raises(fake_retriever, fake_llm):
    pipeline = RAGPipeline(fake_retriever, fake_llm, top_k=2)
    with pytest.raises(ValueError):
        pipeline.ask("   ")


def test_pipeline_strips_query(fake_retriever, fake_llm):
    pipeline = RAGPipeline(fake_retriever, fake_llm, top_k=1)
    result = pipeline.ask("  trimmed  ")
    assert result.query == "trimmed"
