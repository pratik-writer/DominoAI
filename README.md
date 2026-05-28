# Domino AI

A hybrid RAG system for tracking financial contagion and supply chain disruption across connected companies. Built incrementally as a portfolio project, with deliberate engineering trade-offs documented at every step.

The premise: when a bank fails or a factory shuts down, the impact propagates through depositor relationships, supplier chains, VC portfolios, and insurance holdings. Pure text search and pure LLM reasoning both miss these indirect paths. Domino AI is being built in four phases to address that problem and to teach the underlying engineering along the way.

This README is a development journal as much as a project description. Read it top to bottom and you should be able to recover the full reasoning behind every file in the repo.

---

## Current Status

Phase 1 (minimal prototype), Phase 2 (structured engineering), and Phase 3 (knowledge graph integration) are complete. Phase 4 (production polish) is next.

What works today:

- FastAPI HTTP service exposing `/ask` and `/health`
- Hybrid retrieval: dense vector search fused with knowledge-graph membership
- LLM-based entity and relation extraction with a fixed vocabulary, cached to disk
- NetworkX-backed graph store with undirected N-hop expansion
- Groq LLM (Llama 3.3 70B) with grounded, citation-emitting prompts
- Pydantic settings and data models across every boundary
- 17 unit tests using fakes for the LLM and retriever
- Quantitative eval harness; aggregate retrieval_recall improved 0.82 → 0.93 with Phase 3

What does NOT yet work:

- No real data ingestion. The corpus is 8 hand-written articles describing a fictional banking crisis scenario.
- No deployment. Local only.
- No authentication, rate limiting, or production hardening.
- No `pyproject.toml`; `eval/run_eval.py` still uses a `sys.path` hack.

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
│   └── graph_cache.json        # extracted entities/relations (auto-generated)
├── domino/                     # the library
│   ├── __init__.py
│   ├── config.py               # Pydantic Settings (env-driven)
│   ├── models.py               # Article, RetrievedDoc, Answer, Entity, Relation, ArticleGraph
│   ├── corpus.py               # load articles from disk
│   ├── retrieval.py            # sentence-transformers + cosine search
│   ├── llm.py                  # Groq client wrapper (answer + answer_json)
│   ├── extraction.py           # LLM-based entity + relation extraction
│   ├── graph.py                # NetworkX-backed graph store, expansion + lookups
│   ├── graph_cache.py          # disk cache for ArticleGraphs, hash-invalidated
│   ├── hybrid.py               # HybridRetriever fusing vector + graph signals
│   └── pipeline.py             # orchestrates retrieve -> prompt -> LLM
├── tests/
│   ├── conftest.py             # fakes + fixtures
│   ├── test_corpus.py
│   ├── test_pipeline.py
│   └── test_api.py
├── eval/
│   ├── queries.yaml            # gold-standard test cases
│   └── run_eval.py             # entity-recall + retrieval-recall harness
├── scripts/                    # one-off probes (not part of the test suite)
│   ├── probe_extraction.py
│   ├── probe_graph.py
│   └── probe_hybrid.py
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

### Phase 3 — Knowledge Graph Integration

Goal: build a knowledge graph from the article text, fuse graph membership with vector retrieval, and demonstrate that the multi-hop reasoning Phase 1 couldn't do now works deterministically. No new features outside that loop. Every design decision is anchored to a specific Phase 2 failure or a measurement taken in Phase 3 itself.

**Step 1 — Graph data models (`Entity`, `Relation`, `ArticleGraph`).**
- `EntityType` and `RelationType` are Pydantic `Literal` unions, not free-form strings. The whole reason for a fixed vocabulary is that open-ended LLM relations fragment the graph: `banks_with`, `deposits_at`, `holds_deposits_at` all describe the same edge but produce three disconnected node-pairs. Pydantic validation rejects any out-of-vocabulary type at parse time, which keeps a bad prompt from silently corrupting the graph.
- `Relation` uses entity *names* (strings), not nested `Entity` objects. Two reasons: (1) the LLM emits names, so this matches its output shape directly; (2) entities recur across articles — one canonical "Meridian Bank" node should exist regardless of which article asserted it. Name-as-key reflects that.
- `ArticleGraph` bundles entities + relations *per article*, not corpus-wide. The cache is per-article (Step 5), and edge provenance ("which article asserted this edge") is preserved for future "show evidence" features.

**Step 2 — Entity extraction (`extract_entities`).**
- Strategy: Groq's `json_object` response mode + a prompt that gives one-line definitions of each entity type + Pydantic `TypeAdapter` validation on the parsed output. Three layers of error: invalid JSON → `json.JSONDecodeError`; wrong type value → `ValidationError`; both re-raised with the article id so debugging is fast.
- The prompt explicitly says **"if unsure, omit"** — biased toward high precision over high recall. A missing entity is recoverable on the next article; a wrongly typed entity poisons the graph topology forever (or until cache invalidation).
- A smoke test on three articles validated the prompt before any further work: article_01 → 1 entity (correct, the article only names Meridian); article_03 → 4 entities with all types correct; article_07 → 3 entities, correct. The fact that article_01 has degree 1 in the graph is exactly what the Meridian-is-a-hub story requires — the *crisis article* doesn't tell us about depositors; the *depositors' articles* do.

**Step 3 — Relation extraction (`extract_relations`).**
- A second LLM call, conditioned on the entities already extracted. Asking for entities and relations in one shot produced worse results because the LLM either invented new entities to fit a relation pattern, or forgot entities mid-emission. Two specialized prompts beat one general prompt.
- Fixed relation vocabulary (`depositor_of`, `supplier_of`, `customer_of`, `portfolio_company_of`, `insures`, `lends_to`) plus three post-LLM filters: (a) reject any relation whose source or target isn't in the provided entity list, (b) reject reflexive edges (`source == target`), (c) Pydantic rejects unknown relation types. These filters are silent — the LLM occasionally hallucinates `Meridian` (no "Bank") or self-loops; dropping them is correct, not a bug to surface.
- **The direction-reversal bug.** First run produced `Northwind Ventures --[portfolio_company_of]--> Helix Robotics`, which is reversed. Despite the prompt saying "source is a portfolio company of target", the LLM read the relation name left-to-right as "X has a portfolio company Y". Adding **two worked examples per direction-sensitive relation** to the prompt (showing different surface phrasings that map to the same source/target order) fixed it on the next run. Lesson: few-shot examples beat more rules. They prime the output distribution directly instead of asking the model to interpret a rule.

**Step 4 — Graph store (`GraphStore`).**
- NetworkX `MultiDiGraph` so multiple articles can independently assert the same `A --[rel]--> B` edge without one overwriting the other. Each edge carries an `article_id` attribute for provenance.
- Three indexes built in one pass over `ArticleGraph`s: the topology (nodes + edges), `_entity_to_articles` (which articles mention each entity), and `_entity_type` (for future filtering). Each query primitive — `expand`, `article_distances`, `articles_for` — is O(local neighborhood), not O(corpus).
- **`expand` walks the undirected view of the graph.** This is the single most important decision in the whole module. A query about Meridian needs to reach Cascade through Helix's `customer_of` edge. If we respected edge direction, BFS would stop at Helix because `Helix --depositor_of--> Meridian` points the wrong way. *Contagion is symmetric reachability, not directed paths.*

**Step 5 — Extraction cache (`graph_cache`).**
- Without it: every API restart re-runs ~16 Groq calls (~30–60 seconds). With it: ~1 second from the second run on. The dev loop becomes pleasant; the cost is one JSON file.
- Invalidation is **per-article SHA-256 of `article.text`**. Edit one article, that one re-extracts; the other seven reuse. Mtime would have lied (git resets timestamps, editors touch unmodified files). Hash is the exact question we care about.
- Silent fallback on cache corruption (`JSONDecodeError`, `ValidationError`, `OSError`) → rebuild. The cache is a performance optimization, not a source of truth; corruption must never crash the app. The recovery path is correct (re-extract), so silence is fine here.
- Round-tripping through `model_dump()` on every write means the on-disk format stays in sync with the current Pydantic schema. If we add a field to `Entity` later, the first run after the change rebuilds; subsequent runs load cleanly.

**Step 6 — Hybrid retriever (`HybridRetriever`).** This is where the design loop got interesting.

*First attempt: binary fusion.* `graph_score = 1.0` if the article is in the graph-expanded set, else `0.0`. Fused score = `α · vector_score + (1−α) · graph_score`. Substring-matched query against known entity names to find seeds (no LLM call needed; verbatim entity names appear in our eval queries). Decision to use `Retriever.search` with `k=10_000` to get all-article scores rather than refactor `Retriever` to expose them.

*Smoke test on the Phase 1 failure query.* "Which automakers might face supply chain disruption from the Meridian Bank crisis?" Result: hybrid top-5 was identical to vector top-5 with a uniform `+0.252` added to every score. **Graph signal collapsed to a constant.** Why? "Meridian Bank" appears in 7 of 8 articles, and 2-hop expansion reaches the 8th — every article is graph-reachable, so binary `{0, 1}` provides no relative ranking. Lesson: hybrid only discriminates when *some* candidates are graph-hit and others aren't.

*Second attempt: distance-weighted fusion.* Replaced binary with `graph_score = 1 / (1 + min_distance)`: seed itself → 1.0, direct neighbors → 0.5, two hops → 0.333. Theory: this gives the graph a gradient instead of a binary signal.

*The hub problem.* Result: **distance weighting made it worse.** Article_04 (Cascade — the multi-hop bridge we built the entire graph to reach) dropped *out* of the top 5. Article_05 (Pinecrest — off-topic for the automaker query) appeared. Why? Cascade's article doesn't mention Meridian by name, so its best distance is 1 (via Helix) → graph_score=0.5. Seven other articles mention Meridian directly → distance=0 → graph_score=1.0. The supposedly-finer gradient *demoted* the bridge article. Distance weighting only helps when reachable entities are *not* the hub. When the seed itself is a hub, it dominates.

*Third attempt: revert to binary, raise top_k from 5 to 6.* Same discipline as Phase 2: add complexity only when measurement justifies it. The cheap fix is to admit that with a small corpus and a hub-shaped seed, the right move is to widen the recall window rather than invent a cleverer fusion. Cascade reappears at rank 4. Article_02 (Helix direct depositor) still doesn't make the cut on this query — but article_03 and article_07 carry the same fact.

*Code preserved but unused.* `expand_with_distance` and `article_distances` remain on `GraphStore`. Distance weighting wasn't *wrong*; it was wrong *for this corpus and this fusion formula*. A reciprocal-rank-fusion (RRF) experiment in Phase 4 would likely use them.

**Step 7 — API + eval wiring.**
- `lifespan` now builds: corpus → vector retriever → LLM → graph cache → graph store → hybrid retriever → pipeline. The graph build is the only step that might be slow on first run; cache invalidation keeps the steady state at ~1s. `RAGPipeline` accepts the hybrid retriever unchanged because both `Retriever` and `HybridRetriever` share the same `search(query, k) -> list[RetrievedDoc]` signature. **Duck typing earned its keep here — zero changes to the pipeline.**
- `eval/run_eval.py` updated to build the same hybrid stack as the API, and to print the answer text for each case. Reading the answers matters because `retrieval_recall` is a proxy for "did the answer get there"; the answer is the thing.

### Phase 3 Results

```
Phase 2:  AVG retrieval_recall = 0.82,  AVG entity_recall = 1.00
Phase 3:  AVG retrieval_recall = 0.93,  AVG entity_recall = 1.00
```

Per case:

| Case | retrieval_recall | Notes |
|---|---|---|
| direct_depositors | 1.00 | full coverage |
| indirect_automakers | 0.67 | article_02 missing from citations; *answer is correct* |
| insurance_exposure | 1.00 | |
| regional_banking_contagion | 1.00 | |
| vc_portfolio_exposure | 1.00 | |

**The headline result is not the number — it's a sentence from the `indirect_automakers` answer:**

> Direct path: Meridian Bank crisis → Helix Robotics (via BlueTrail Logistics) → Cascade Manufacturing → Fortune 500 automakers.
> Indirect path: Meridian Bank crisis → Northwind Ventures → Helix Robotics → Cascade Manufacturing → Fortune 500 automakers.

This is the multi-hop reasoning Phase 1 produced "I don't have enough information" for. Phase 3 traces both exposure paths with citations.

A subtler win: on the automaker query, article_05 (Pinecrest contagion) ended up in the top-6 citations, but the LLM *did not use it* in the answer. It correctly recognized Pinecrest as regional-banking contagion, not a supply-chain link. That kind of grounding discipline comes from good retrieval + a citation-required prompt; bad retrieval would have let the LLM smooth Pinecrest into a fake exposure path.

### Why We Did NOT Chase 0.95

The Phase 3 success criterion was `retrieval_recall ≥ 0.95`. We hit 0.93 and stopped. The reasoning:

- The single sub-1.00 case (`indirect_automakers`) has a *correct* answer. The "missing" article_02's only contribution would have been the fact "Helix is a Meridian depositor", which is already asserted by article_03 (in citations) and article_07 (also in citations). Adding article_02 would not improve the answer.
- The lever to pull (RRF, or a seed-exclusion fix to distance weighting) is a real piece of engineering, not a one-line tweak. Building it to push 0.93 → 0.95 on a metric that's already overshooting the capability would be metric optimization, not capability improvement.
- Same discipline as Phase 1 and Phase 2: measurement drives complexity. The measurement says the system works. Stop.

This is also a lesson in **knowing what the metric is for**. `retrieval_recall` was instrumented to detect a Phase 2 failure mode (LLM-smoothing-over-bad-retrieval) — and on that failure mode, Phase 3 closed the gap from 0.82 to 0.93 *plus* produced qualitatively correct multi-hop answers. Treating the metric as the goal in itself would invert means and ends.

### Phase 3 Problems and How They Were Resolved

**Problem 1: LLM reversed relation direction on `portfolio_company_of`.** First relation-extraction run emitted `Northwind --[portfolio_company_of]--> Helix`, which is backwards. The prompt rule "source is a portfolio company of target" wasn't enough — the LLM pattern-matched the relation name left-to-right.

Resolution: added two worked JSON examples per direction-sensitive relation, showing different English phrasings mapping to the same `source`/`target` order. Fixed on the next run with no other changes. Lesson: few-shot examples prime the output distribution; rules ask the model to interpret prose.

**Problem 2: Binary graph fusion collapsed to a uniform constant.** Hybrid top-5 was identical to vector top-5 on the multi-hop query, because every article in the top 5 was graph-reachable. The graph signal was correct (those articles *are* relevant) but contributed nothing to ranking.

Resolution: this wasn't a bug to fix in isolation; it was a diagnostic for "what kind of fusion does this corpus topology need?" Led to Problem 3.

**Problem 3: Distance-weighted fusion demoted the bridge article.** Replacing binary with `1/(1+distance)` dropped article_04 (Cascade) from the top 5 because Cascade doesn't mention Meridian by name. Seven other articles that *do* mention Meridian got distance=0 → graph_score=1.0, dominating the ranking.

Resolution: reverted to binary, raised `top_k` from 5 to 6. The fix isn't "smarter fusion"; it's "wider window, then let vector rank within." Distance weighting may be useful in a corpus without hub entities, or combined with seed-exclusion — left for Phase 4 if eval pressure demands it.

**Problem 4: Cache versus correctness.** `graph_cache.json` could go stale if an article's content changed under it. Mtime-based invalidation would have lied; some kind of content-derived signal was needed.

Resolution: SHA-256 of `article.text` stored alongside the cached `ArticleGraph`. Per-article, not corpus-wide, so editing one article re-extracts one article. Silent fallback to "rebuild" on any read failure, because the cache is a performance optimization, not a source of truth.

---

## Key Engineering Decisions

A short list of choices that are worth understanding because they shaped the rest of the codebase:

- **No LangChain or LlamaIndex.** Built directly on the Groq SDK, sentence-transformers, and NetworkX. This trades a few extra lines of code for full visibility into what the system actually does.
- **No vector database at this scale.** With 8 documents, a single numpy matrix-vector product is faster than any network round-trip to a vector DB. A vector DB will be added when corpus size justifies it (probably around 100k+ docs).
- **NetworkX over Neo4j.** Same reasoning: at 8 articles and ~8 entities, an in-memory `MultiDiGraph` is a dict-of-dicts read in microseconds. Neo4j would add network latency, deployment complexity, and a configuration surface for zero benefit. The `GraphStore` class hides NetworkX behind a narrow API; swapping in Neo4j later is a single-file change.
- **Fixed relation vocabulary.** Open-ended LLM relations produce synonyms (`banks_with`, `holds_deposits_at`, `deposits_at`) that fragment the graph. Pydantic `Literal` types enforce the vocabulary at parse time.
- **Two LLM calls for extraction, not one.** Entities and relations get separate prompts because asking for both in one shot lets the model invent entities to fit relations or forget entities mid-relation. Specialization beats generality.
- **Undirected expansion in the graph.** Contagion is symmetric: if `A → B`, a query about either should reach the other. Respecting edge direction would have stopped BFS at the wrong nodes.
- **Hybrid via duck typing.** `HybridRetriever.search(query, k) -> list[RetrievedDoc]` has the same signature as `Retriever.search`. `RAGPipeline` doesn't know or care which it has. Same idea as Phase 2 dependency injection, extended to the retrieval layer.
- **Dependency injection over global singletons.** `RAGPipeline` accepts `Retriever` and `LLMClient` as constructor arguments. This is what makes the unit tests possible and made the Phase 3 retriever swap a one-line change.
- **Fakes over mocks.** Test doubles are explicit classes (`FakeLLM`, `FakeRetriever`), not `unittest.mock.MagicMock`. More readable, more maintainable.
- **Pydantic at every boundary.** Config, models, request bodies, response models, *and* LLM JSON outputs. The cost of a `BaseModel` definition pays for itself the first time someone sends malformed input, a numpy float leaks into JSON, or the LLM hallucinates an out-of-vocabulary relation type.
- **Eval is a first-class artifact.** Without quantitative metrics, every Phase 3 design iteration would have been faith-based. The binary→distance→binary fusion loop was driven entirely by what the eval and probes revealed.

---

## Roadmap

### Phase 4 — Production and Portfolio Polish

- `pyproject.toml` packaging, remove the `sys.path` hack from `eval/run_eval.py`.
- Unit tests for the Phase 3 modules (`extraction`, `graph`, `graph_cache`, `hybrid`) using a `FakeLLM` that returns canned JSON.
- Reciprocal Rank Fusion experiment: does it lift the one remaining sub-1.00 case without hurting the others?
- Structured logging with request IDs and timing.
- Docker image and a deployment target (Fly.io, Railway, or AWS).
- Real data ingestion path (probably SEC EDGAR 10-K risk factors as a starting source). At real scale (~100k+ docs), the vector-DB and Neo4j decisions get revisited under fresh measurement.
- Backtest against a historical event (SVB collapse, March 2023) — feed in news from one week before the crisis and verify the system surfaces the right contagion paths.
- A minimal web UI for the demo.
- Final README rewrite into a polished portfolio document with the backtest result as the headline finding.

---

## A Note on the Corpus

The current 8 articles in `data/` are fictional. Company names like Meridian Bank, Helix Robotics, Cascade Manufacturing, Northwind Ventures, etc. do not refer to real entities. The scenario is designed to mimic the structure of the SVB-era regional banking crisis (March 2023) without using real company names, both to keep the project legally clean and because the goal in Phase 1 was to exercise the *pipeline*, not the data.

Phase 4 will replace this with real data — almost certainly SEC EDGAR 10-K filings, where supplier and customer relationships are stated explicitly and the language is dense enough to stress the graph extraction step.
