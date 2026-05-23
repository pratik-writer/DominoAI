"""
Domino AI - Phase 1 prototype.
Minimal RAG pipeline: load articles -> embed -> retrieve -> ask LLM.
"""

import os
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from groq import Groq
from sentence_transformers import SentenceTransformer

load_dotenv()

DATA_DIR = Path(__file__).parent / "data"
EMBED_MODEL = "all-MiniLM-L6-v2"
LLM_MODEL = "llama-3.3-70b-versatile"
TOP_K = 8


def load_articles(data_dir: Path) -> list[dict]:
    articles = []
    for path in sorted(data_dir.glob("*.txt")):
        articles.append({"id": path.stem, "text": path.read_text(encoding="utf-8")})
    return articles


def embed_texts(model: SentenceTransformer, texts: list[str]) -> np.ndarray:
    return model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)


def retrieve(query_vec: np.ndarray, doc_vecs: np.ndarray, k: int) -> tuple[list[int], list[float]]:
    scores = doc_vecs @ query_vec
    top_idx = np.argsort(-scores)[:k]
    return top_idx.tolist(), scores[top_idx].tolist()


def build_prompt(query: str, retrieved: list[dict]) -> str:
    context = "\n\n---\n\n".join(f"[{a['id']}]\n{a['text']}" for a in retrieved)
    return (
        "You are a financial risk analyst. Using ONLY the articles below, "
        "answer the user's question. Identify direct and indirect exposure "
        "paths. If the articles do not contain enough information, say so.\n\n"
        f"ARTICLES:\n{context}\n\n"
        f"QUESTION: {query}\n\nANSWER:"
    )


def ask_llm(client: Groq, prompt: str) -> str:
    resp = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    return resp.choices[0].message.content


def main():
    print("Loading embedding model...")
    embedder = SentenceTransformer(EMBED_MODEL)

    print("Loading articles...")
    articles = load_articles(DATA_DIR)
    print(f"Loaded {len(articles)} articles.")

    print("Embedding articles...")
    doc_vecs = embed_texts(embedder, [a["text"] for a in articles])

    groq_client = Groq(api_key=os.environ["GROQ_API_KEY"])

    query = input("\nAsk a risk question: ").strip()
    if not query:
        return

    query_vec = embed_texts(embedder, [query])[0]
    top_idx, scores = retrieve(query_vec, doc_vecs, TOP_K)

    all_scores=doc_vecs @ query_vec
    print("--Similarity scores across all docs--")
    for i,article in enumerate(articles):
        print(f"{article['id']} score={all_scores[i]:.3f}")


    print("\n--- Retrieved articles ---")
    retrieved = []
    for idx, score in zip(top_idx, scores):
        print(f"  {articles[idx]['id']}  (score={score:.3f})")
        retrieved.append(articles[idx])

    prompt = build_prompt(query, retrieved)
    print("\n--- LLM answer ---")
    print(ask_llm(groq_client, prompt))


if __name__ == "__main__":
    main()
