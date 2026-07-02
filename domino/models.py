"""Data models passed between layers of the pipeline."""

from typing import Literal

from pydantic import BaseModel, Field


class Article(BaseModel):
    id: str
    text: str


class RetrievedDoc(BaseModel):
    article_id: str
    text: str
    score: float = Field(..., description="cosine similarity in [-1, 1]")


class Answer(BaseModel):
    query: str
    answer: str
    citations: list[RetrievedDoc]


EntityType = Literal["bank", "company", "vc", "insurer"]
RelationType = Literal[
    "depositor_of",
    "supplier_of",
    "customer_of",
    "competitor_of",
    "portfolio_company_of",
    "insures",
    "lends_to",
]


class Entity(BaseModel):
    name: str = Field(..., description="canonical entity name as it appears in text")
    type: EntityType


class Relation(BaseModel):
    source: str = Field(..., description="entity name on the tail of the edge")
    relation: RelationType
    target: str = Field(..., description="entity name on the head of the edge")


class ArticleGraph(BaseModel):
    """Entities and relations extracted from a single article."""
    article_id: str
    entities: list[Entity]
    relations: list[Relation]
