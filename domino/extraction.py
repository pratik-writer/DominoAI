"""LLM-based entity and relation extraction over articles.

Each function takes an Article and an LLMClient, asks for JSON, validates
with Pydantic, and returns the typed result. Validation errors propagate;
we'd rather see a bad prompt fail loudly than silently produce a wrong graph.
"""

from __future__ import annotations

import json

from pydantic import TypeAdapter, ValidationError

from domino.llm import LLMClient
from domino.models import Article, ArticleGraph, Entity, Relation


_ENTITY_PROMPT = """You are extracting named entities from a financial news article about semiconductor supply chains and electronics manufacturing.

Return ONLY a JSON object of the form:
{{"entities": [{{"name": "...", "type": "..."}}, ...]}}

Rules:
- type MUST be one of: "bank", "company", "vc", "insurer"
- "bank"     = a commercial or regional bank
- "company"  = semiconductor makers, equipment vendors, materials suppliers, chipmakers, foundries, semiconductor-related tech companies, or related manufacturers in the electronics/semiconductor ecosystem
- "vc"       = a venture capital firm or private equity fund
- "insurer"  = an insurance company
- Use the canonical name as it appears in the article (e.g. "Meridian Bank", not "the bank")
- Do NOT include: law firms, news outlets/media (Bloomberg, Fortune, Barron's, Reuters, WSJ, etc.), governments, international organizations (OECD, UN, etc.), people, products, currencies
- Do not duplicate entities — one entry per unique name
- If unsure of the type or if the entity is a media outlet, law firm, or government org, omit it entirely

Article id: {article_id}
Article text:
\"\"\"
{article_text}
\"\"\"
"""


def extract_entities(article: Article, llm: LLMClient) -> list[Entity]:
    prompt = _ENTITY_PROMPT.format(article_id=article.id, article_text=article.text)
    raw = llm.answer_json(prompt)
    payload = json.loads(raw)
    entities_raw = payload.get("entities", [])
    try:
        return TypeAdapter(list[Entity]).validate_python(entities_raw)
    except ValidationError as e:
        raise ValueError(f"entity extraction for {article.id} returned invalid data: {e}") from e


_RELATION_PROMPT = """You are extracting directed relationships between entities in a financial news article.

You are given a fixed list of entities already extracted from the article.
Return ONLY a JSON object of the form:
{{"relations": [{{"source": "...", "relation": "...", "target": "..."}}, ...]}}

Rules:
- "source" and "target" MUST be names from the provided entity list, copied exactly
- "relation" MUST be one of:
    - "depositor_of"          source holds deposits at target (target is a bank)
    - "supplier_of"           source supplies goods/services to target
    - "customer_of"           source buys goods/services from target
    - "competitor_of"         source competes with target in the same product market
    - "portfolio_company_of"  source is a portfolio company of target (target is a vc)
    - "insures"               source provides insurance to target
    - "lends_to"              source has extended credit/debt to target
- Only emit a relation if the article TEXT directly states or strongly implies it.
- Do NOT invent relations from general knowledge about these companies.
- Do NOT emit reflexive relations (source == target).
- If no relations are supported by the text, return {{"relations": []}}.

Worked examples (study the direction carefully):
- Article says "Acme Bank holds deposits for Foo Corp"
    -> {{"source": "Foo Corp", "relation": "depositor_of", "target": "Acme Bank"}}
- Article says "Foo Corp is a portfolio company of XYZ Ventures"
    -> {{"source": "Foo Corp", "relation": "portfolio_company_of", "target": "XYZ Ventures"}}
- Article says "XYZ Ventures' portfolio includes Foo Corp"  (same relationship, different phrasing)
    -> {{"source": "Foo Corp", "relation": "portfolio_company_of", "target": "XYZ Ventures"}}
- Article says "Foo Corp buys components from Bar Inc"
    -> {{"source": "Foo Corp", "relation": "customer_of", "target": "Bar Inc"}}
- Article says "Bar Inc supplies components to Foo Corp"  (same relationship, different phrasing)
    -> {{"source": "Bar Inc", "relation": "supplier_of", "target": "Foo Corp"}}

Entities in this article:
{entity_list}

Article id: {article_id}
Article text:
\"\"\"
{article_text}
\"\"\"
"""


def extract_relations(
    article: Article, entities: list[Entity], llm: LLMClient
) -> list[Relation]:
    if len(entities) < 2:
        return []

    entity_list = "\n".join(f"- {e.name} ({e.type})" for e in entities)
    prompt = _RELATION_PROMPT.format(
        article_id=article.id,
        article_text=article.text,
        entity_list=entity_list,
    )
    raw = llm.answer_json(prompt)
    payload = json.loads(raw)
    relations_raw = payload.get("relations", [])
    try:
        relations = TypeAdapter(list[Relation]).validate_python(relations_raw)
    except ValidationError as e:
        raise ValueError(f"relation extraction for {article.id} returned invalid data: {e}") from e

    valid_names = {e.name for e in entities}
    return [
        r for r in relations
        if r.source in valid_names and r.target in valid_names and r.source != r.target
    ]


_NOISE_PATTERNS = [
    "wilson", "sonsini", "law firm", "attorney",  # law firms
    "bloomberg", "fortune", "barron", "forbes", "reuters", "wsj", "associated press",  # news/media
    "oecd", "united nations", "un ",  # international orgs
]


def _is_noise_entity(name: str) -> bool:
    """Return True if entity name matches known noise patterns."""
    lower = name.lower()
    return any(pattern in lower for pattern in _NOISE_PATTERNS)


def _filter_noise_entities(entities: list[Entity]) -> list[Entity]:
    """Remove noise entities (law firms, news outlets, governments, etc.)."""
    return [e for e in entities if not _is_noise_entity(e.name)]


def extract_article_graph(article: Article, llm: LLMClient) -> ArticleGraph:
    entities = extract_entities(article, llm)
    entities = _filter_noise_entities(entities)
    relations = extract_relations(article, entities, llm)
    return ArticleGraph(article_id=article.id, entities=entities, relations=relations)
