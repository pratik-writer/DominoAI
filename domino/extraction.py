"""LLM-based entity and relation extraction over articles.

Each function takes an Article and an LLMClient, asks for JSON, validates
with Pydantic, and returns the typed result. Validation errors propagate;
we'd rather see a bad prompt fail loudly than silently produce a wrong graph.
"""

from __future__ import annotations

import json

from pydantic import TypeAdapter, ValidationError

from domino.llm import LLMClient
from domino.models import Article, Entity


_ENTITY_PROMPT = """You are extracting named entities from a financial news article.

Return ONLY a JSON object of the form:
{{"entities": [{{"name": "...", "type": "..."}}, ...]}}

Rules:
- type MUST be one of: "bank", "company", "vc", "insurer"
- "bank"     = a commercial or regional bank
- "company"  = any non-financial operating business (manufacturers, logistics, tech, etc.)
- "vc"       = a venture capital firm or private equity fund
- "insurer"  = an insurance company
- Use the canonical name as it appears in the article (e.g. "Meridian Bank", not "the bank")
- Do not include people, products, currencies, or governments
- Do not duplicate entities — one entry per unique name
- If unsure of the type, omit the entity entirely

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
