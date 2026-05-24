"""Data models passed between layers of the pipeline."""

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
