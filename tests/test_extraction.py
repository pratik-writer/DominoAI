"""Tests for domino.extraction.

We use FakeLLM with canned JSON responses to test the parsing/validation logic
without making real Groq calls. The tests focus on what the *post-LLM* code
does: parse JSON, validate against Pydantic schemas, filter junk relations.
"""

import json

import pytest

from domino.extraction import (
    extract_article_graph,
    extract_entities,
    extract_relations,
)
from domino.models import Article, Entity

from tests.conftest import FakeLLM


ARTICLE = Article(id="art_test", text="Bank X has depositors.")


def test_extract_entities_parses_valid_response():
    llm = FakeLLM(json_responses=[
        json.dumps({"entities": [
            {"name": "Bank X", "type": "bank"},
            {"name": "Company Y", "type": "company"},
        ]}),
    ])
    entities = extract_entities(ARTICLE, llm)
    assert len(entities) == 2
    assert entities[0].name == "Bank X"
    assert entities[0].type == "bank"


def test_extract_entities_rejects_unknown_type():
    """Pydantic Literal must reject out-of-vocabulary entity types.

    This is the whole point of the typed schema: it's a guardrail against
    a bad prompt or hallucinated output silently corrupting the graph.
    """
    llm = FakeLLM(json_responses=[
        json.dumps({"entities": [{"name": "Foo", "type": "logistics"}]}),
    ])
    with pytest.raises(ValueError, match="invalid data"):
        extract_entities(ARTICLE, llm)


def test_extract_entities_handles_missing_entities_key():
    """Defensive: if the LLM returns {} or {"foo": []}, treat as no entities."""
    llm = FakeLLM(json_responses=[json.dumps({})])
    entities = extract_entities(ARTICLE, llm)
    assert entities == []


def test_extract_relations_filters_unknown_entity_names():
    """The LLM is told to use the provided entity list, but occasionally
    invents names. Those must be silently dropped (whitelist filter)."""
    entities = [
        Entity(name="Bank X", type="bank"),
        Entity(name="Company Y", type="company"),
    ]
    llm = FakeLLM(json_responses=[
        json.dumps({"relations": [
            {"source": "Company Y", "relation": "depositor_of", "target": "Bank X"},
            {"source": "Ghost Inc", "relation": "depositor_of", "target": "Bank X"},
        ]}),
    ])
    relations = extract_relations(ARTICLE, entities, llm)
    assert len(relations) == 1
    assert relations[0].source == "Company Y"


def test_extract_relations_filters_self_loops():
    entities = [Entity(name="Bank X", type="bank")]
    # Need 2+ entities for the LLM call to fire; add a second.
    entities.append(Entity(name="Company Y", type="company"))
    llm = FakeLLM(json_responses=[
        json.dumps({"relations": [
            {"source": "Bank X", "relation": "lends_to", "target": "Bank X"},
            {"source": "Company Y", "relation": "depositor_of", "target": "Bank X"},
        ]}),
    ])
    relations = extract_relations(ARTICLE, entities, llm)
    assert len(relations) == 1
    assert relations[0].source == "Company Y"


def test_extract_relations_short_circuits_with_one_entity():
    """No LLM call should be made if there are <2 entities — no relations
    are possible, so we save a Groq call."""
    entities = [Entity(name="Bank X", type="bank")]
    llm = FakeLLM(json_responses=[])  # empty queue: would crash if called
    relations = extract_relations(ARTICLE, entities, llm)
    assert relations == []
    assert llm.json_prompts == []


def test_extract_relations_rejects_unknown_relation_type():
    """Same as entities: Pydantic Literal rejects out-of-vocabulary relations."""
    entities = [
        Entity(name="A", type="bank"),
        Entity(name="B", type="company"),
    ]
    llm = FakeLLM(json_responses=[
        json.dumps({"relations": [
            {"source": "B", "relation": "banks_with", "target": "A"},
        ]}),
    ])
    with pytest.raises(ValueError, match="invalid data"):
        extract_relations(ARTICLE, entities, llm)


def test_extract_article_graph_composes_both_calls():
    """The orchestrator should call entity extraction once, then relation
    extraction once, and bundle the result into an ArticleGraph."""
    llm = FakeLLM(json_responses=[
        json.dumps({"entities": [
            {"name": "Bank X", "type": "bank"},
            {"name": "Company Y", "type": "company"},
        ]}),
        json.dumps({"relations": [
            {"source": "Company Y", "relation": "depositor_of", "target": "Bank X"},
        ]}),
    ])
    graph = extract_article_graph(ARTICLE, llm)
    assert graph.article_id == "art_test"
    assert len(graph.entities) == 2
    assert len(graph.relations) == 1
    assert len(llm.json_prompts) == 2  # entity prompt + relation prompt
