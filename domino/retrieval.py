"""Dense vector retriever: embed corpus once, search by cosine similarity."""

from __future__ import annotations

import numpy as np
from sentence_transformers import SentenceTransformer

from domino.models import Article, RetrievedDoc


class Retriever:
    def __init__(self, articles: list[Article], embed_model: str):
        self._model = SentenceTransformer(embed_model)
        self._articles = articles
        self._doc_vecs = self._embed([a.text for a in articles])

    def _embed(self, texts: list[str]) -> np.ndarray:
        return self._model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )

    def search(self, query: str, k: int) -> list[RetrievedDoc]:
        if k <= 0:
            raise ValueError(f"k must be positive, got {k}")
        k = min(k, len(self._articles))

        query_vec = self._embed([query])[0]
        scores = self._doc_vecs @ query_vec
        top_idx = np.argsort(-scores)[:k]

        return [
            RetrievedDoc(
                article_id=self._articles[i].id,
                text=self._articles[i].text,
                score=float(scores[i]),
            )
            for i in top_idx
        ]
