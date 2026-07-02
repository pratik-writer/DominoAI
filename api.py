"""FastAPI entrypoint. Builds the pipeline once at startup; serves /ask."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from domino.config import get_settings
from domino.corpus import load_articles
from domino.graph import GraphStore
from domino.graph_cache import build_graph_cache
from domino.hybrid import HybridRetriever
from domino.llm import LLMClient
from domino.models import Answer
from domino.pipeline import RAGPipeline
from domino.retrieval import Retriever


class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    articles = load_articles(settings.data_dir)
    retriever = Retriever(articles, settings.embed_model)
    llm = LLMClient.from_settings(settings)

    article_graphs = build_graph_cache(articles, llm, settings.graph_cache_path)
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
