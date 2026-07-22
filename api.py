"""FastAPI entrypoint. Builds the pipeline once at startup; serves /ask."""

# from __future__ import annotations

# import os
# from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from domino.config import get_settings
from domino.corpus import load_articles
from domino.graph import GraphStore
from domino.graph_cache import build_graph_cache, _load_cache
from domino.hybrid import HybridRetriever
from domino.llm import LLMClient
from domino.models import Answer, ArticleGraph, RetrievedDoc
from domino.pipeline import RAGPipeline


class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)


class GraphRetriever:
    """Retriever that builds context from graph entities/relations when no raw text is available."""

    def __init__(self, article_graphs: list[ArticleGraph]):
        self._graphs = {g.article_id: g for g in article_graphs}
        self._all_docs = self._build_docs()

    def _build_docs(self) -> list[RetrievedDoc]:
        docs = []
        for g in self._graphs.values():
            lines = []
            for e in g.entities:
                lines.append(f"{e.name} ({e.type})")
            for r in g.relations:
                lines.append(f"{r.source} --[{r.relation}]--> {r.target}")
            if lines:
                docs.append(RetrievedDoc(
                    article_id=g.article_id,
                    text="\n".join(lines),
                    score=0.0,
                ))
        return docs

    def search(self, query: str, k: int) -> list[RetrievedDoc]:
        q_lower = query.lower()
        scored = []
        for doc in self._all_docs:
            score = sum(1 for term in q_lower.split() if term in doc.text.lower())
            if score > 0:
                scored.append(RetrievedDoc(article_id=doc.article_id, text=doc.text, score=float(score)))
        scored.sort(key=lambda d: d.score, reverse=True)
        return scored[:k]


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    articles = []

    if os.getenv("DOMINO_LOAD_FILES"):
        try:
            articles = load_articles(settings.raw_filings_dir)
        except Exception:
            pass

    llm = LLMClient.from_settings(settings)

    if articles:
        article_graphs = build_graph_cache(articles, llm, settings.graph_cache_path)
    else:
        cache = _load_cache(settings.graph_cache_path)
        article_graphs = [
            ArticleGraph.model_validate(entry["graph"])
            for entry in cache.values()
            if "graph" in entry
        ]

    if articles:
        from domino.retrieval import Retriever
        retriever = Retriever(articles, settings.embed_model)
    else:
        retriever = GraphRetriever(article_graphs)

    graph = GraphStore(article_graphs)
    hybrid = HybridRetriever(retriever, graph, settings.hybrid_alpha, settings.hybrid_hops)

    app.state.pipeline = RAGPipeline(hybrid, llm, settings.top_k)
    app.state.corpus_size = len(articles)
    yield


app = FastAPI(title="Domino AI", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "corpus_size": app.state.corpus_size}


@app.post("/ask", response_model=Answer)
def ask(request: AskRequest) -> Answer:
    try:
        return app.state.pipeline.ask(request.query)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
