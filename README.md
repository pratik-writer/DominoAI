# Domino AI

A hybrid RAG system for tracking financial contagion and supply chain disruption across connected companies. Built incrementally as a portfolio project, with deliberate engineering trade-offs documented at every step.

The premise: when a bank fails or a factory shuts down, the impact propagates through depositor relationships, supplier chains, VC portfolios, and insurance holdings. Pure text search and pure LLM reasoning both miss these indirect paths. Domino AI is being built in four phases to address that problem and to teach the underlying engineering along the way.

This README is a development journal as much as a project description. Read it top to bottom and you should be able to recover the full reasoning behind every file in the repo.

---

## Current Status

Phase 1 (minimal prototype) and Phase 2 (structured engineering) are complete. Phase 3 (knowledge graph integration) is next.

What works today:

- FastAPI HTTP service exposing `/ask` and `/health`
- Local embedding-based retrieval over a hand-curated banking-crisis corpus
- Groq LLM (Llama 3.3 70B) with grounded, citation-emitting prompts
- Pydantic settings and data models across every boundary
- 17 unit tests using fakes for the LLM and retriever
- Quantitative eval harness with retrieval-recall and entity-recall metrics

What does NOT yet work:

- No knowledge graph. Multi-hop reasoning relies entirely on LLM stitching context together.
- No real data ingestion. The corpus is 8 hand-written articles describing a fictional banking crisis scenario.
- No deployment. Local only.
- No authentication, rate limiting, or production hardening.

---

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS/Linux
pip install -r requirements.txt
cp .env.example .env            # then fill in GROQ_API_KEY
```

The first run downloads the `all-MiniLM-L6-v2` sentence-transformer model (~80MB) into your local Hugging Face cache.

---

## Usage

Phase 1 CLI prototype (kept as a reference):

```bash
python main.py
```

Phase 2 HTTP API:

```bash
uvicorn api:app --reload
# Then visit http://127.0.0.1:8000/docs for Swagger UI
```

Run the test suite:

```bash
pytest -v
```

Run the evaluation harness against the real pipeline (hits Groq):

```bash
python eval/run_eval.py
```

---

## Project Structure

```
careerops/
├── data/                       # corpus: 8 fictional banking-crisis articles
├── domino/                     # the library
│   ├── __init__.py
│   ├── config.py               # Pydantic Settings (env-driven)
│   ├── models.py               # Article, RetrievedDoc, Answer
│   ├── corpus.py               # load articles from disk
│   ├── retrieval.py            # sentence-transformers + cosine search
│   ├── llm.py                  # Groq client wrapper
│   └── pipeline.py             # orchestrates retrieve -> prompt -> LLM
├── tests/
│   ├── conftest.py             # fakes + fixtures
│   ├── test_corpus.py
│   ├── test_pipeline.py
│   └── test_api.py
├── eval/
│   ├── queries.yaml            # gold-standard test cases
│   └── run_eval.py             # entity-recall + retrieval-recall harness
├── api.py                      # FastAPI entrypoint
├── main.py                     # Phase 1 prototype (preserved)
├── requirements.txt
├── .env.example
└── README.md                   # this file
```

---

## Development Journey

The system was built in deliberate phases. The point of the phasing is to keep complexity proportional to what's been validated. Each phase ends with a clearly documented set of discoveries that motivate the next phase.

### Phase 0 — Project Critique

Before writing code, the original README idea (vector DB + knowledge graph for risk propagation) was evaluated honestly:

- The domain (financial contagion, supply chain risk) is genuinely interesting and resume-defensible.
- The architecture as originally described risked becoming a tutorial clone (LangChain + Neo4j + ChromaDB) with no novelty.
- The serious work lives in three places: graph construction from unstructured text, retrieval fusion strategy, and evaluation against historical events. Without those, the project is shallow.

Decisions taken at Phase 0:

- Build from raw SDKs (Groq, sentence-transformers, numpy). No LangChain.
- Use Groq for low-friction LLM access (free tier, fast).
- Focus on a regional-banking-crisis scenario (SVB-era contagion patterns) as the differentiated narrative.
- Build in phases, validate at each step, only add complexity where the previous phase proved it was needed.

### Phase 1 — Minimal Working Prototype

Goal: end-to-end RAG with no architecture. A single `main.py`, ~80 lines, ~5 dependencies.

What was built:

- 8 hand-written news articles in `data/`, designed with a hidden multi-hop contagion network: `Meridian Bank -> Helix Robotics (depositor) -> Cascade Manufacturing (customer of Helix) -> Fortune 500 automakers`.
- `load_articles` reads `.txt` files into dicts.
- `embed_texts` wraps sentence-transformers with `normalize_embeddings=True` so cosine similarity reduces to a dot product.
- `retrieve` does a single matrix-vector product over the 8 embedded documents — no vector database. At this scale, a vector DB would be net-negative engineering.
- `build_prompt` injects retrieved articles into a financial-analyst prompt with explicit "use ONLY these articles" and "say so if you don't know" instructions.
- `ask_llm` calls Groq with `temperature=0.2` for low randomness.

Two real experiments were run to stress-test the system:

**Query 1 (direct exposure):** *"Who has direct deposit exposure to Meridian Bank?"*

Result: with `TOP_K=3`, the answer was partial — it mentioned Helix and BlueTrail only as Northwind portfolio companies, not via their own direct-deposit articles. The articles that most directly answered the question scored below the threshold. **The failure was retrieval-side, not generation-side.**

**Query 2 (multi-hop exposure):** *"Which automakers might face supply chain disruption from the Meridian Bank crisis?"*

Result: the LLM correctly said it didn't have enough information. The article that contained the answer (Cascade Manufacturing supplying Fortune 500 automakers) was ranked 4th in similarity and missed the `TOP_K=3` cutoff. Score: 0.435 vs the cutoff of 0.451. Missed by 0.016.

Two follow-up experiments confirmed the diagnosis:

1. With `TOP_K=8` (all articles), the LLM correctly chained Meridian -> Helix -> Cascade -> automakers, and even surfaced a second path via BlueTrail Logistics.
2. Logging all-doc similarity scores revealed that `article_03` (Northwind), which mentions "Meridian" five times, outscored `article_04` (Cascade), which mentions "Meridian" zero times — even though Cascade is logically *more* relevant to the automaker question.

**The fundamental insight from Phase 1:** vector similarity finds documents that *look like* the query, not documents that are *logically necessary* to answer it. The LLM can sometimes patch this with implicit reasoning when given the full corpus, but that workaround breaks down at scale (cost, context limits, unverifiable reasoning chains).

This is the empirical justification for adding a knowledge graph in Phase 3.

### Phase 2 — Structured Engineering

Goal: take the same functionality from Phase 1 and rebuild it as a proper, testable, observable service. No new features. The point is to create a foundation that Phase 3 can extend without making a mess.

The build order was bottom-up: data shapes first, then atomic components, then composition, then interface, then tests, then evaluation.

**Step 1 — `config.py` + `models.py`**
- `Settings(BaseSettings)` validates env vars at startup, with absolute `.env` path resolution so config works regardless of cwd.
- `Article`, `RetrievedDoc`, `Answer` Pydantic models replace the loose dicts from Phase 1.

**Step 2 — `corpus.py`**
- Explicit `FileNotFoundError` and `ValueError` checks. The Phase 1 prototype silently returned an empty list if the data directory was deleted or empty; Phase 2 fails loudly at the boundary.

**Step 3 — `retrieval.py`**
- `Retriever` class encapsulates the expensive model + embedded corpus. Created once at app startup, reused across requests.
- `search(query, k)` returns `list[RetrievedDoc]` with both text and score bundled — callers no longer juggle parallel arrays.
- Explicit cast `float(scores[i])` to avoid `numpy.float32` leaking through the Pydantic boundary into JSON serialization.

**Step 4 — `llm.py`**
- Thin Groq wrapper, deliberately minimal. No retry logic, no streaming, no provider abstraction. Added only when a real need appears.
- `or ""` guard against `content` being `None` (rare, but possible under content filtering).

**Step 5 — `pipeline.py`**
- `build_prompt` is a free function (stateless, pure, trivially testable).
- `RAGPipeline.ask()` is the orchestrator: validate query, retrieve, build prompt, call LLM, return `Answer` with citations.
- Prompt now explicitly asks for `[article_03]`-style citations in the output, making each claim attributable.

**Step 6 — `api.py`**
- FastAPI app using the modern `lifespan` context manager (not the deprecated `on_event`).
- Pipeline built once at startup, stored on `app.state`, reused per request — avoids 6+ seconds of model-load latency on every call.
- `AskRequest` Pydantic model validates incoming JSON: `min_length=1`, `max_length=1000`. Bad input bounces with HTTP 422 at the boundary, never reaches the pipeline.
- `response_model=Answer` auto-generates Swagger docs and validates outgoing responses.

**Step 7 — `tests/`**
- 17 tests, ~1 second total runtime.
- Fake classes (`FakeLLM`, `FakeRetriever`, `FakePipeline`) replace network calls and model loading. No real Groq calls in unit tests.
- Tests verify: corpus loading edge cases, prompt construction, pipeline orchestration, API request validation, API response serialization.
- Demonstrates dependency injection: `RAGPipeline` accepts its dependencies as constructor arguments, which is what makes it testable without real keys or models.

**Step 8 — `eval/`**
- `queries.yaml` defines five gold-standard cases including direct exposure, multi-hop indirect exposure, and contagion-through-market-sentiment.
- `run_eval.py` computes two metrics:
  - `retrieval_recall` = fraction of expected articles found in citations
  - `entity_recall` = fraction of expected entities mentioned in the answer
- Exit code 1 if either aggregate falls below threshold (0.6), so this can gate CI.

### Problems Encountered and How They Were Resolved

**Problem 1: Python `sys.path` and the eval script.** Running `python eval/run_eval.py` failed with `ModuleNotFoundError: No module named 'domino'` because Python only adds the script's directory to `sys.path`, not the project root.

Resolution: added `sys.path.insert(0, str(Path(__file__).resolve().parent.parent))` at the top of `run_eval.py`. This is a pragmatic hack. The proper fix in Phase 4 will be `pyproject.toml` + `pip install -e .` so the package is importable everywhere.

**Problem 2: Swagger UI default placeholder.** During the first manual API test, sending the default `"query": "string"` from the Swagger UI produced a coherent-looking answer despite the meaningless query. The cosine scores were near zero or negative.

Diagnosis: even with garbage retrieval, the LLM stitched together a generic answer using whatever articles happened to be returned. This is a real production failure mode — the LLM smoothing over bad retrieval — that produces plausible-but-unmoored output. Logged as a motivation for the eval harness.

**Problem 3: Eval reveals entity recall is a leaky metric.** The eval ran with:

```
AVG retrieval_recall = 0.82
AVG entity_recall    = 1.00
```

On the surface, this is a pass. But looking case-by-case, every time retrieval missed an expected article, entity recall was still 100% because the relevant entity (e.g., BlueTrail Logistics) happened to be name-dropped in a *different* retrieved article. The system mentions the entity without actually knowing the facts in its own article.

This is the same LLM-smoothing-over-bad-retrieval failure mode as Problem 2, but caught quantitatively. It justifies Phase 3 with hard numbers: we need explicit, queryable relationships between entities so that retrieval surfaces the right articles instead of relying on the LLM to compensate.

---

## Key Engineering Decisions

A short list of choices that are worth understanding because they shaped the rest of the codebase:

- **No LangChain or LlamaIndex.** Built directly on the Groq SDK and sentence-transformers. This trades a few extra lines of code for full visibility into what the system actually does.
- **No vector database at this scale.** With 8 documents, a single numpy matrix-vector product is faster than any network round-trip to a vector DB. A vector DB will be added when corpus size justifies it (probably around 100k+ docs).
- **Dependency injection over global singletons.** `RAGPipeline` accepts `Retriever` and `LLMClient` as constructor arguments. This is what makes the unit tests possible.
- **Fakes over mocks.** Test doubles are explicit classes (`FakeLLM`, `FakeRetriever`), not `unittest.mock.MagicMock`. More readable, more maintainable.
- **Pydantic at every boundary.** Config, models, request bodies, response models. The cost of a `BaseModel` definition pays for itself the first time someone sends malformed input or a numpy float leaks into JSON.
- **Eval is a first-class artifact.** The `eval/` folder is not optional. Without quantitative metrics, every "improvement" in Phase 3 would be faith-based.

---

## Roadmap

### Phase 3 — Knowledge Graph Integration

The eval gap (retrieval_recall < 1.0 on multi-hop cases) gives Phase 3 a concrete target. Planned work:

- LLM-based entity extraction over each article (companies, banks, VC firms).
- LLM-based relation extraction (depositor_of, supplier_of, portfolio_company_of, customer_of).
- Graph storage (probably NetworkX in-memory first; Neo4j only if scale demands it).
- Query-time graph expansion: when the user asks about Meridian, traverse the graph N hops and pull all articles whose entities fall in that subgraph, regardless of vector similarity.
- A hybrid retrieval module that fuses vector scores with graph distance into a single ranking signal.
- Expanded eval that measures whether claims are grounded in retrieved articles, not just whether entity names appear.

Success criterion for Phase 3: aggregate `retrieval_recall` >= 0.95 on the current eval set without breaking the existing test suite.

### Phase 4 — Production and Portfolio Polish

- `pyproject.toml` packaging, remove the `sys.path` hack from `eval/run_eval.py`.
- Structured logging with request IDs and timing.
- Docker image and a deployment target (Fly.io, Railway, or AWS).
- Real data ingestion path (probably SEC EDGAR 10-K risk factors as a starting source).
- Backtest against a historical event (SVB collapse, March 2023) — feed in news from one week before the crisis and verify the system surfaces the right contagion paths.
- A minimal web UI for the demo.
- Final README rewrite into a polished portfolio document with the backtest result as the headline finding.

---

## A Note on the Corpus

The current 8 articles in `data/` are fictional. Company names like Meridian Bank, Helix Robotics, Cascade Manufacturing, Northwind Ventures, etc. do not refer to real entities. The scenario is designed to mimic the structure of the SVB-era regional banking crisis (March 2023) without using real company names, both to keep the project legally clean and because the goal in Phase 1 was to exercise the *pipeline*, not the data.

Phase 4 will replace this with real data — almost certainly SEC EDGAR 10-K filings, where supplier and customer relationships are stated explicitly and the language is dense enough to stress the graph extraction step.
