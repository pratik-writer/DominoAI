# Domino AI — Complete Study Guide

A hybrid RAG system for financial contagion analysis. Tracks how supply chain disruption, banking failures, and market events propagate through networked companies.

**Current Status:** Phase 4 complete. Fully functional locally with Docker containerization, React web UI, and SEC EDGAR data integration.

**Core Finding:** Vector search alone misses indirect exposure paths. Hybrid retrieval (vector search + knowledge graph) surfaces multi-hop contagion chains that pure LLM reasoning cannot discover reliably.

---

## Table of Contents

1. **Quick Start** — Run it locally in 5 minutes
2. **Architecture Overview** — How the pieces fit together
3. **Key Concepts** — Ideas that drove the design
4. **Implementation Deep Dive** — Each phase and what was learned
5. **How to Use** — API, web UI, and command line
6. **Understanding the Data** — What the system knows and how it learned it
7. **The Development Journey** — Why each design choice exists

---

## Quick Start

### Prerequisites
- Python 3.12+
- Node.js 20+ (for frontend)
- Docker & Docker Compose (optional, for containerized deployment)

### Local Setup (5 minutes)

```bash
# Clone the repo and cd into it
cd careerops

# Create Python virtual environment
python -m venv .venv
.venv\Scripts\activate                    # Windows
source .venv/bin/activate                 # macOS/Linux

# Install dependencies
pip install -e .

# Configure environment
cp .env.example .env
# Edit .env and add:
# LIGHTNING_API_KEY=your_key_here
# SEC_USER_AGENT=Your Name your.email@example.com
```

### Run the Backend API

```bash
# Start the backend server
uvicorn api:app --reload

# API is now at http://localhost:8000
# Swagger UI docs at http://localhost:8000/docs
```

### Run with Docker (Optional)

**On Windows PowerShell:**
```powershell
# Build and start both API and React frontend
docker compose up

# Frontend at http://localhost:3000
# API at http://localhost:8000
```

**On macOS/Linux:**
```bash
# Build and start both API and React frontend
docker-compose up
# or: docker compose up

# Frontend at http://localhost:3000
# API at http://localhost:8000
```

**First run:** ~5-10 minutes (builds images)
**Subsequent runs:** ~10 seconds (uses cache)

**To stop:**
```powershell
docker compose down
```

### Quick Test

**Test API (Windows PowerShell):**
```powershell
# In a new terminal, test the API
$body = @{query = "Who is exposed to TSMC?"} | ConvertTo-Json
Invoke-WebRequest -Uri "http://localhost:8000/ask" `
  -Method Post `
  -Headers @{"Content-Type"="application/json"} `
  -Body $body
```

**Test API (bash/curl):**
```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"query": "Who is exposed to TSMC?"}'

# Response format:
# {
#   "answer": "...",
#   "sources": [...],
#   "exposed_entities": [...]
# }
```

---

## Architecture Overview

### High-Level Data Flow

```
User Query
    ↓
[1] Vector Search (sentence-transformers)
    ↓
    [2] Graph Expansion (NetworkX)
    ↓
    [3] Hybrid Retrieval (combine signals)
    ↓
    [4] LLM Prompt Construction
    ↓
    [5] Lightning AI LLM Call
    ↓
Web UI / API Response
```

### System Components

```
Frontend (React)
├── Query Form
├── Results Display
└── API Client (fetch calls)
        ↓
        ↓ HTTP (CORS-enabled)
        ↓
Backend API (FastAPI)
├── /health          → system status
├── /ask             → main query endpoint
└── /docs            → Swagger UI
    ↓
    [Initialization at Startup]
    ├── Load SEC EDGAR filings (data/raw_filings/)
    ├── Embed documents (sentence-transformers)
    ├── Build knowledge graph (extract entities + relations via LLM)
    ├── Cache graph to disk (data/semi_graph_cache.json)
    └── Initialize retriever (hybrid vector + graph)
    ↓
    [Per Query]
    ├── Vector search (top-k similar documents)
    ├── Graph expansion (N-hop neighborhood of mentioned entities)
    ├── Fuse scores (weighted combination)
    ├── Build LLM prompt with retrieved documents
    ├── Call Lightning AI (gpt-5)
    └── Return answer + sources + entities
```

---

## Key Concepts

### 1. The Contagion Problem

When Meridian Bank failed (fictional), it impacted depositors directly. Those depositors then couldn't pay suppliers. Those suppliers couldn't serve customers. The shock ripples through the network.

**Vector search problem:** A query about "automakers affected by Meridian crisis" fails because:
- Most similar documents mention Meridian directly
- The bridge article (Cascade Manufacturing supplying automakers) *doesn't* mention Meridian
- Pure cosine similarity ranks Cascade 4th and misses it if `top_k=3`

**Solution:** Use graph structure to reach Cascade through the relationship chain:
`Meridian Bank → (depositor) Helix → (supplies) Cascade → (supplies) Automakers`

### 2. Entity Resolution & Canonicalization

Problem: LLM extraction produces name variants:
- "TSMC" vs "Taiwan Semiconductor Manufacturing Company"
- "ASML" vs "ASML Holding N.V."
- "Intel" vs "Intel Corporation"

These create disconnected graph nodes, fragmenting reachability analysis.

**Solution (Phase 4B):** Two-pass normalization:
1. **Mechanical:** Strip legal suffixes + punctuation
   - `Intel Corporation` → `Intel`
   - `ASML Holding N.V.` → `ASML`
2. **Alias seed:** Manual table for acronyms without substrings
   - `TSMC` ↔ `Taiwan Semiconductor Manufacturing Company`

Result: 291 raw names → 239 canonical nodes. Multi-hop reachability now works correctly.

### 3. Extraction Noise & Filtering

Problem: LLM extraction picked up entities that aren't semiconductor companies:
- News outlets (Bloomberg, Fortune, Barron's)
- Law firms (Wilson Sonsini Goodrich & Rosati)
- Government orgs (OECD)

**Solution:** Pattern-based filtering removes known noise at read time. Applied to both fresh LLM extractions and cached entries. Result: 440 → 431 entity mentions, cleaner graph.

### 4. Hybrid Retrieval

Instead of choosing between vector search and graph, do both and combine:

```
Score = α · (vector_similarity) + (1−α) · (graph_membership)
```

- **Vector similarity:** How much does the document look like the query? (0 to 1)
- **Graph membership:** Is this document relevant to entities the query mentions? (1.0 if yes, 0.0 if no)

The graph signal is binary (`{0, 1}`) but acts as a hard filter: graph-unreachable documents score 0 regardless of vector similarity.

### 5. Why Undirected Expansion?

The graph is directed: `A → B` means "A has relationship R to B".

But for contagion, we want to ask: "Who does A touch, directly or indirectly?"

With directed edges, BFS from A only reaches nodes B where A → ... → B. It would miss nodes C where C → ... → A.

**Solution:** Expand using the undirected view of the graph. This treats contagion as symmetric reachability.

---

## Implementation Deep Dive: What Was Built and Why

### Phase 1 — Minimal Working Prototype (Fictional Data)

**Goal:** End-to-end RAG pipeline with no architecture. Prove the concept works.

**What was built:**
- 8 hand-written banking-crisis articles (data/articles/)
- `embed_texts()` using sentence-transformers
- `retrieve(query, k)` as a single matrix-vector product
- `ask_llm(prompt)` calling Groq
- Combined into `main.py` (~80 lines)

**Key finding:** Query about "automakers affected by Meridian" failed at top-k=3 (retrieved 3 docs) but succeeded at top-k=8 (all docs). The LLM can reason through full data but not over partial retrieval. This justified Phase 3.

**What didn't work:**
- Pure vector search misses indirect relationships
- LLM alone produces plausible-sounding but unmoored answers

---

### Phase 2 — Structured Engineering (Real API)

**Goal:** Rebuild Phase 1 as a proper service with tests and observability. No new features, only foundation.

**What was built:**

1. **Config management** (`domino/config.py`)
   - Pydantic `Settings` loads from `.env`
   - Type-safe, with defaults

2. **Data models** (`domino/models.py`)
   - `Article`, `RetrievedDoc`, `Answer`, `Entity`, `Relation`, `ArticleGraph`
   - Pydantic validation at every boundary

3. **Corpus loading** (`domino/corpus.py`)
   - Explicit error handling instead of silent failures

4. **Vector retrieval** (`domino/retrieval.py`)
   - `Retriever` class (expensive model created once at startup)
   - Returns `RetrievedDoc` objects (text + score bundled)

5. **LLM client** (`domino/llm.py`)
   - Thin wrapper around Groq/Lightning AI
   - `answer(prompt)` for text
   - `answer_json(prompt)` for structured output

6. **RAG pipeline** (`domino/pipeline.py`)
   - `build_prompt()` - stateless, testable
   - `RAGPipeline.ask()` - orchestrates retrieval → prompt → LLM

7. **FastAPI service** (`api.py`)
   - `/health` endpoint
   - `/ask` endpoint with validation
   - Lifespan context for one-time initialization

8. **Unit tests** (`tests/`)
   - 17 tests using fakes (no real LLM calls)
   - ~1 second total runtime

**Key decision:** Dependency injection makes testing possible. `RAGPipeline` accepts its dependencies as constructor arguments.

**Result:** From 80 lines of prototype to a professional service, but the functionality is the same. The foundation is now solid for Phase 3.

---

### Phase 3 — Knowledge Graph Integration (Real Data + LLM Extraction)

**Goal:** Build a knowledge graph from articles, use graph structure to fix Phase 1's multi-hop failures.

**What was built:**

1. **LLM-based entity extraction** (`domino/extraction.py`)
   - Prompt with vocabulary definitions: company, bank, VC, insurer
   - Returns structured JSON
   - Pydantic validation rejects invalid types

2. **Relation extraction**
   - Second LLM call (entities first, then relations)
   - Fixed vocabulary: `depositor_of`, `supplier_of`, `customer_of`, `competitor_of`, `portfolio_company_of`, `lends_to`, `insures`
   - Few-shot examples (2 per direction) prevent LLM from reversing direction

3. **Graph store** (`domino/graph.py`)
   - NetworkX `MultiDiGraph` (directed, multiple edges per node pair)
   - **Crucially:** expand uses undirected view for contagion queries
   - Three indexes: topology, entity→articles mapping, entity types
   - Query methods: `expand()`, `expand_with_distance()`, `article_distances()`

4. **Disk caching** (`domino/graph_cache.py`)
   - Per-article SHA-256 hashing (not mtime)
   - Silent fallback on corruption
   - Enables fast dev loop (2-3 sec to built graph after first run)

5. **Hybrid retriever** (`domino/hybrid.py`)
   - Vector search + graph expansion
   - Fused score: `α · vector + (1−α) · graph`
   - Graph signal is binary (0/1 membership)

6. **Eval harness** (`eval/run_eval.py`, `eval/queries.yaml`)
   - 5 gold-standard contagion scenarios
   - Metrics: retrieval_recall, entity_recall
   - Drives all design decisions

**The critical experiment:** Multi-hop query "Which automakers might face supply chain disruption from the Meridian Bank crisis?"
- Phase 2 (vector-only): "I don't have enough information"
- Phase 3 (hybrid): "Direct path: Meridian → Helix → Cascade → automakers. Indirect path: Meridian → Northwind Ventures → Helix → Cascade → automakers."

**Results:**
```
Phase 2: retrieval_recall = 0.82
Phase 3: retrieval_recall = 0.93
```

The 0.93 is not the headline. The headline is: *multi-hop reasoning now works*. The LLM no longer smooths over missing retrieval; the graph surfaces the right documents.

---

### Phase 4A — Real SEC EDGAR Data Integration

**Goal:** Replace fictional articles with real 10-K/20-F filings from semiconductor supply chain.

**What was built:**

1. **SEC EDGAR integration** (`domino/edgar.py`)
   - `sec-edgar-downloader` library fetches filings by ticker
   - Configured for 12 major semiconductor companies (ASML, AMAT, LRCX, KLAC, TSM, INTC, MU, GFS, NVDA, AMD, QCOM, AVGO)
   - Fetches FY2022 10-K/20-F filings
   - Parsed with BeautifulSoup

2. **Chunk-based extraction**
   - Large filings split into chunks (500-word max)
   - Each chunk extracted independently for efficiency
   - 129 total chunks from 12 companies

3. **Lightning AI LLM integration** (`domino/llm.py`)
   - Migrated from Groq (free tier hit rate limits) to Lightning AI
   - OpenAI-compatible endpoint (https://lightning.ai/api/v1/chat/completions)
   - No rate limits, credit-based billing
   - Extraction runs complete in ~2-3 minutes (129 chunks)

4. **Result:** 440 entity mentions, 103 relations, 291 unique entity names extracted from real supply chain data.

**Key learning:** LLM extraction is powerful but noisy. Without post-processing, "news outlets" and "law firms" appear as entities. This motivated Phase 4B.

---

### Phase 4B — Entity Resolution & Noise Cleanup

**Goal:** Fix aliasing problem where "TSMC" and "Taiwan Semiconductor Manufacturing Company" were separate nodes.

**What was built:**

1. **Entity canonicalization** (`domino/entity_resolution.py`)
   - Two-pass normalization:
     a. Strip legal suffixes + punctuation mechanically
     b. Apply alias seed table for acronyms
   - Result: 291 raw names → 239 canonical nodes
   - TSMC's three variants now resolve to single canonical "TSMC"

2. **Noise filtering** (`domino/extraction.py`)
   - Pattern-based filter removes:
     - News outlets (Bloomberg, Fortune, Barron's, Reuters, WSJ, etc.)
     - Law firms (Wilson Sonsini, etc.)
     - Government orgs (OECD, UN, etc.)
   - Applied at read time to both fresh extractions and cached entries

3. **Updated GraphStore** (`domino/graph.py`)
   - Uses canonicalization map for entity lookup
   - Graph only contains canonical node names
   - Query methods (`expand()`, `has_entity()`) resolve seeds through the map

**Result:** Entity reachability now works correctly. TSMC and its variants reach 69 entities in 2 hops (previously fragmented across disconnected nodes).

---

### Phase 4C — Backtest Demo (Financial Contagion Analysis)

**Goal:** Demonstrate graph-based contagion analysis with a realistic scenario.

**What was built:**

1. **Backtest script** (`scripts/backtest_tsmc.py`)
   - Trigger: "TSMC faces supply chain disruption"
   - N-hop expansion from TSMC
   - Groups exposed entities by distance (1 hop, 2 hops, 3 hops)
   - Ranks by article coverage

2. **Output format:**
   ```
   Direct exposure (1 hop):
     NVIDIA (supplier_of) — 15 articles
     AMD (supplier_of) — 13 articles
     Intel (competitor_of) — 13 articles
     Lam Research (customer_of) — 10 articles
   
   Indirect exposure (2 hops):
     Samsung Electronics — 13 articles
     ASML — 12 articles
     KLA — 9 articles
     [63 more entities]
   
   Tertiary exposure (3 hops):
     [4 entities]
   
   Total: 72 exposed entities
   ```

3. **Finding:** NVIDIA and AMD are 1-hop suppliers to TSMC. Samsung and ASML are 2-hop neighbors. If TSMC faced disruption, these 72 companies would feel direct or indirect impact.

---

### Phase 4D — Docker & Web UI (Production Readiness)

**Goal:** Package system for local development and cloud deployment. Build web interface for querying.

**What was built:**

1. **Dockerfile** (multi-stage build)
   - Stage 1: Python 3.12-slim, install dependencies
   - Stage 2: Runtime image (~300MB, optimized)
   - Non-root user for security
   - Health check configured

2. **docker-compose.yml**
   - Backend API service (port 8000, hot reload)
   - Frontend React service (port 3000, hot reload)
   - Shared network, volume mounting for data
   - Environment variables from `.env`

3. **.dockerignore**
   - Excludes build artifacts, caches, node_modules
   - Optimizes build context

4. **React web UI** (`frontend/`)
   - Single-page app (SPA) built with Create React App
   - **Components:**
     - `QueryForm` - input field, submit button, example queries
     - `Results` - displays answer, supporting articles, exposed entities
     - `App` - layout, state management, API client
   - **Styling:**
     - Responsive design (mobile-friendly)
     - Gradient header (purple theme)
     - Article cards with IDs and excerpts
     - Entity grid showing reachable companies
   - **State management:**
     - `loading` - show spinner while awaiting response
     - `error` - display user-friendly error messages
     - `results` - parsed JSON from `/ask` endpoint

5. **CORS middleware** (`api.py`)
   - Allows frontend at localhost:3000 to call backend at localhost:8000
   - Configured for development (localhost + localhost:3000)

6. **Deployment documentation** (`DEPLOYMENT.md`)
   - Quick start with docker-compose
   - Manual Docker commands
   - Cloud deployment notes
   - Troubleshooting guide

**Result:** Entire system runs locally with `docker-compose up`. Frontend at localhost:3000, API at localhost:8000.

---

## How to Use

### Scenario 1: Via Web UI (Easiest)

```bash
docker-compose up
# Wait for "api | Uvicorn running on..."

# Open browser to http://localhost:3000
# Type query: "Who is exposed to TSMC?"
# See results instantly
```

### Scenario 2: Via API (Programmatic)

```bash
# Start API
uvicorn api:app --reload

# In another terminal
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"query": "Who has exposure to ASML?"}'

# Response:
{
  "answer": "ASML is a critical equipment vendor for semiconductor manufacturers...",
  "sources": [
    {
      "id": "asml_2022_rf_01",
      "title": "ASML 10-K excerpt",
      "excerpt": "..."
    }
  ],
  "exposed_entities": ["NVIDIA", "Intel", "Samsung", ...]
}
```

### Scenario 3: Via Python (Direct)

```python
from domino.config import get_settings
from domino.corpus import load_articles
from domino.graph_cache import build_graph_cache
from domino.graph import GraphStore
from domino.hybrid import HybridRetriever
from domino.llm import LLMClient
from domino.pipeline import RAGPipeline
from domino.retrieval import Retriever

settings = get_settings()

# Load articles
articles = load_articles(settings.data_dir)

# Build retriever + graph + hybrid
retriever = Retriever(articles, settings.embed_model)
llm = LLMClient.from_settings(settings)
article_graphs = build_graph_cache(articles, llm, settings.graph_cache_path)
graph = GraphStore(article_graphs)
hybrid = HybridRetriever(retriever, graph, settings.hybrid_alpha, settings.hybrid_hops)

# Create pipeline and ask
pipeline = RAGPipeline(hybrid, llm, settings.top_k)
answer = pipeline.ask("Who is exposed to TSMC?")

print(answer.answer)
for source in answer.sources:
    print(f"  - {source.id}")
```

### Scenario 4: Backtest Demo (Analysis)

```bash
python scripts/backtest_tsmc.py

# Output:
# ===== Supply Chain Disruption Backtest: TSMC =====
# 
# Trigger: TSMC
# Graph: 233 entities
#
# DIRECT EXPOSURE (1 hop):
#   NVIDIA (supplier_of) - 15 articles
#   AMD (supplier_of) - 13 articles
#   ...
#
# INDIRECT EXPOSURE (2 hops):
#   ...
```

---

## Understanding the Data

### What Data Exists?

The system currently uses SEC EDGAR 10-K and 20-F filings:

```
data/
├── raw_filings/
│   ├── ASML/
│   │   └── 2022/
│   │       ├── 10-F (20-F for non-US companies)
│   │       └── ...
│   ├── AMAT/
│   ├── LRCX/
│   ├── KLAC/
│   ├── TSM/
│   ├── INTC/
│   ├── MU/
│   ├── GFS/
│   ├── NVDA/
│   ├── AMD/
│   ├── QCOM/
│   └── AVGO/
└── semi_graph_cache.json  # Extracted entities + relations (cached)
```

### 12 Core Companies

| Ticker | Company | Role |
|--------|---------|------|
| ASML | ASML Holding | Equipment vendor (critical) |
| AMAT | Applied Materials | Equipment/materials supplier |
| LRCX | Lam Research | Equipment vendor |
| KLAC | KLA-Tencor | Process control equipment |
| TSM | Taiwan Semiconductor | Foundry (critical) |
| INTC | Intel | Integrated device manufacturer |
| MU | Micron | Memory manufacturer |
| GFS | GigaFoundries | Specialty foundry |
| NVDA | NVIDIA | GPU/chip design |
| AMD | Advanced Micro Devices | Processor design |
| QCOM | Qualcomm | Wireless SoC design |
| AVGO | Broadcom | Infrastructure semiconductor |

### Extraction Results

- **129 chunks** extracted from 12 companies' FY2022 filings
- **440 entity mentions** (raw)
- **291 unique entity names** (before canonicalization)
- **239 canonical entities** (after merging aliases)
- **103 relations** extracted:
  - 41 `competitor_of`
  - 40 `supplier_of`
  - 18 `customer_of`
  - 2 `portfolio_company_of`
  - 2 `lends_to`

### Entity Types

- **Company** (424 entities) - semiconductor makers, suppliers, customers
- **VC** (5 entities) - venture capital/private equity firms
- **Bank** (2 entities) - financial institutions

---

## The Development Journey: Why Each Design Choice Exists

### Why No Vector Database at This Scale?

With 129 documents, a numpy matrix-vector product (`O(n)`) is faster than any network round-trip to a database (`O(network latency + query time)`). A vector database adds value at ~100k+ documents. This project started small and validated the approach before scaling.

**Lesson:** Premature infrastructure kills early-phase projects. Scale the design as the problem grows.

### Why Two LLM Calls Instead of One?

Early attempts asked the LLM for entities and relations in a single call. Results were worse because:
1. The LLM would invent entities to fit a relation pattern
2. It would forget entities mid-relation
3. Direction errors were common

Two specialized calls (entities first, then relations given the entities) produced cleaner, more reliable output.

**Lesson:** Specialization beats generality. A system designed to do one thing well beats a system designed to do many things.

### Why Undirected Graph Expansion?

Initially, expansion used the graph's directed edges: `A → B` means the search can reach B from A.

But contagion is symmetric. If Meridian (bank) depends on Helix (robotics) for deposits, then Helix's crisis also impacts Meridian. Directed edges couldn't express this, so queries would get stuck at the wrong nodes.

Switching to undirected expansion made reachability symmetric without changing the graph's directed edges (which carry meaningful semantics: "Helix is a depositor of Meridian" is different from "Meridian is a depositor of Helix").

**Lesson:** The representation (what edges mean) and the query logic (how to traverse them) are separate. A directed edge can still support undirected queries.

### Why Canonicalization Matters

Without it, "TSMC", "Taiwan Semiconductor Manufacturing Company", and "TSMC Holding Ltd." became three separate graph nodes. The graph couldn't tell they were the same company, so reachability analysis broke.

The solution (mechanical suffix-stripping + manual alias seed) is simple but effective. 291 raw names collapsed to 239 canonical nodes. Complex coreference resolution would be overkill at this scale.

**Lesson:** Simple heuristics beat complex ML when they solve 95% of the problem. Keep the solution proportional to the problem size.

### Why Hybrid Retrieval Instead of Pure Graph?

Graph queries alone would miss relevant documents that aren't connected to the seed entity. Hybrid retrieval (vector search + graph expansion) combines the strengths:

- **Vector search:** Finds documents that *smell like* the query (synonyms, related concepts)
- **Graph search:** Finds documents that are *logically connected* to query entities

Together, they cover both similarity and structure.

**Lesson:** When two signals are orthogonal (vector similarity and graph membership), combining them beats choosing one.

### Why Lightning AI Instead of Groq?

Groq's free tier had a 100k tokens-per-day limit. With 129 chunks and extraction prompts, the project needed ~400k tokens. After hitting the limit, switching between multiple Groq keys became brittle.

Lightning AI offered:
- Credit-based billing (no daily rate limits)
- OpenAI-compatible API (easy to integrate)
- Enough free credits to complete the project

**Lesson:** When a free tier doesn't fit the scale, switch providers. Don't build workarounds that become technical debt.

### Why Pydantic at Every Boundary?

Early prototypes used dicts and implicit assumptions about structure. This led to bugs:

1. A numpy float leaked into JSON serialization (json encoder doesn't know numpy types)
2. The LLM returned an out-of-vocabulary relation type, silently corrupting the graph
3. A missing field in config caused a crash 10 layers deep in the pipeline

Pydantic catches all three at the boundary where they occur:

```python
# Before: crash at LLM processing layer
relation = llm.ask(prompt)  # returns dict
graph.add_edge(relation["source"], relation["target"], relation=relation["relation"])

# After: catch at extraction layer
relation = Relation.model_validate(json.loads(llm.answer_json(prompt)))
# ValidationError raised immediately if relation type not in vocabulary
```

**Lesson:** Invest in data validation at boundaries. The cost of defining a Pydantic model is repaid immediately.

### Why Eval Is First-Class

Without metrics, every Phase 3 design decision would have been faith-based:

- Should distance-weighted fusion be used? Tried it, eval showed it made things worse.
- Did canonicalization actually fix reachability? Eval confirmed it did.
- Is the system actually better than Phase 2? retrieval_recall 0.82 → 0.93 shows it is.

The eval harness (5 scenarios, 2 metrics) is the system's north star. It prevents optimization for the wrong thing.

**Lesson:** Quantitative eval > intuition. If you can't measure it, you can't improve it.

---

## Project Structure

```
careerops/
├── api.py                      # FastAPI entrypoint (55 lines)
├── main.py                     # Phase 1 prototype (kept as reference)
├── Dockerfile                  # Multi-stage production build
├── docker-compose.yml          # Local dev orchestration
├── .dockerignore                # Docker build context optimization
├── DEPLOYMENT.md               # Deployment guide
├── DEPLOYMENT_OLD.md           # [Deprecated, ignore]
├── pyproject.toml              # Package config + dependencies
├── .env.example                # Template for environment vars
├── .gitignore
│
├── domino/                     # Core library
│   ├── __init__.py
│   ├── config.py               # Pydantic Settings (env-driven config)
│   ├── models.py               # Pydantic data models (Article, Entity, Relation, etc.)
│   ├── corpus.py               # Load articles from disk
│   ├── retrieval.py            # Vector search (sentence-transformers + cosine)
│   ├── llm.py                  # Lightning AI client (OpenAI-compatible)
│   ├── extraction.py           # Entity + relation extraction, noise filtering
│   ├── entity_resolution.py    # Name canonicalization (alias merging)
│   ├── graph.py                # Knowledge graph (NetworkX-backed)
│   ├── graph_cache.py          # Disk cache for extracted graphs
│   ├── hybrid.py               # Hybrid retriever (vector + graph fusion)
│   ├── pipeline.py             # RAG orchestration (retrieve → prompt → LLM)
│   └── edgar.py                # SEC EDGAR integration
│
├── frontend/                   # React web UI
│   ├── Dockerfile
│   ├── package.json
│   ├── .gitignore
│   ├── public/
│   │   └── index.html          # SPA entry point
│   └── src/
│       ├── index.js            # React app bootstrap
│       ├── index.css           # Global styling
│       ├── App.jsx             # Main component (layout, state, API client)
│       ├── App.css
│       ├── components/
│       │   ├── QueryForm.jsx   # Query input form + examples
│       │   └── Results.jsx     # Results display (answer, sources, entities)
│       └── api.js              # [Optional] Separate API client
│
├── tests/                      # Unit test suite (53 tests, ~40s runtime)
│   ├── conftest.py             # Fakes + fixtures (FakeLLM, FakeRetriever, etc.)
│   ├── test_api.py
│   ├── test_corpus.py
│   ├── test_entity_resolution.py
│   ├── test_extraction.py
│   ├── test_graph.py
│   ├── test_graph_cache.py
│   ├── test_hybrid.py
│   └── test_pipeline.py
│
├── eval/                       # Evaluation harness
│   ├── run_eval.py             # Metric runner (retrieval_recall, entity_recall)
│   └── queries.yaml            # 5 gold-standard contagion scenarios
│
├── scripts/                    # One-off analysis & demo scripts
│   ├── fetch_filings.py        # Download SEC EDGAR filings by ticker
│   ├── build_semi_graph.py     # Build graph from cached extractions, report stats
│   ├── backtest_tsmc.py        # Contagion scenario demo (TSMC disruption)
│   ├── probe_graph.py          # Graph visualization + N-hop queries
│   ├── probe_hybrid.py         # Vector vs hybrid retrieval comparison
│   └── probe_extraction.py     # Entity/relation extraction probe
│
├── data/                       # Data directory
│   ├── raw_filings/            # SEC EDGAR 10-K/20-F filings (12 companies)
│   │   ├── ASML/
│   │   ├── AMAT/
│   │   ├── LRCX/
│   │   ├── KLAC/
│   │   ├── TSM/
│   │   ├── INTC/
│   │   ├── MU/
│   │   ├── GFS/
│   │   ├── NVDA/
│   │   ├── AMD/
│   │   ├── QCOM/
│   │   └── AVGO/
│   └── semi_graph_cache.json   # Extracted entities + relations (auto-generated, cached)
│
└── README.md                   # This file
```

---

## Key Metrics & Results

| Metric | Phase 2 | Phase 3 | Phase 4 |
|--------|---------|---------|---------|
| Retrieval Recall | 0.82 | 0.93 | 0.93 |
| Entity Recall | 1.00 | 1.00 | 1.00 |
| Test Suite | 17 tests | 17 tests | 53 tests |
| Entities (raw) | 8 | 8 | 440 |
| Entities (canonical) | 8 | 8 | 239 |
| Startup Time | ~6 sec | ~6 sec (with cache: ~1 sec 2nd run) | ~30 sec (129 chunks, first run; ~5 sec with cache) |
| Deployment | None | None | ✓ Docker + Compose |
| Web UI | None | None | ✓ React SPA |

---

## Running Tests

```bash
# Run all tests
pytest -v

# Run specific test file
pytest tests/test_graph.py -v

# Run with coverage
pytest --cov=domino tests/

# Run evaluation harness (uses real LLM, slower)
python eval/run_eval.py
```

All tests use fakes (`FakeLLM`, `FakeRetriever`) — no real LLM calls in unit tests. This keeps the test suite fast (~40s) and deterministic.

---

## Frequently Asked Questions

### Q: Can I run this without Docker?

**A:** Yes! Install Python 3.12+, create a venv, `pip install -e .`, configure `.env`, then:

```bash
uvicorn api:app --reload    # API at localhost:8000
```

For the web UI without Docker, you'll need Node.js and npm:

```bash
cd frontend
npm install
npm start                     # Frontend at localhost:3000
```

### Q: What if my extraction is incomplete?

**A:** The cache stores per-article extraction results. Edit an article's text, and only that article re-extracts on the next run. To force full rebuild:

```bash
rm data/semi_graph_cache.json
```

### Q: Can I use a different LLM?

**A:** Yes! Edit `domino/llm.py` to add a new provider. The key methods are:
- `answer(prompt)` → returns string
- `answer_json(prompt)` → returns JSON string

The interface is minimal, so swapping providers is straightforward.

### Q: How does CORS work?

**A:** The FastAPI app includes:

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

This lets the React frontend at `localhost:3000` make fetch requests to the API at `localhost:8000`. For production, replace with your domain names.

### Q: How do I add more companies to the backtest?

**A:** Edit `scripts/backtest_tsmc.py`:

```python
# Change this line:
for seed in ["TSMC", "Taiwan Semiconductor Manufacturing Company", "ASML", "Intel"]:
    
# To:
for seed in ["TSMC", "ASML", "Intel", "Lam Research", "Applied Materials"]:
```

Then run the script again.

---

## Next Steps (Phase 4+)

- [ ] **Kubernetes manifests** — Deploy to cloud (AWS EKS, GCP GKE)
- [ ] **CI/CD pipeline** — GitHub Actions for automated testing + deployment
- [ ] **Authentication** — OAuth2/JWT for API security
- [ ] **Rate limiting** — Prevent abuse
- [ ] **Monitoring & logging** — Structured logging, Prometheus metrics
- [ ] **Database persistence** — PostgreSQL for query history, feedback loops
- [ ] **Redis caching** — Cache embeddings + LLM responses
- [ ] **Advanced graph analysis** — Centrality metrics, community detection
- [ ] **Real-time updates** — WebSocket support for live graph changes

---

## The Bottom Line

**What this system does:**
- Combines vector search (what's similar?) with knowledge graphs (what's related?)
- Extracts entities and relations from documents using LLMs
- Canonicalizes names to avoid fragmented graphs
- Filters noise to keep graphs clean
- Traces multi-hop contagion paths in supply chains
- Serves a web UI + REST API for querying

**Why it matters:**
- Pure vector search misses indirect relationships
- Pure LLM reasoning is slow and unverifiable at scale
- Hybrid retrieval surfaces paths neither could find alone
- Financial contagion is real; the system models it concretely

**How to think about it:**
Imagine a financial analyst asking: "If TSMC faced supply disruption, who would be impacted?" The system builds a map of relationships (TSMC supplies NVIDIA, NVIDIA competes with AMD, AMD supplies Broadcom, etc.) and surfaces all reachable companies in seconds. No manual research needed.

---

## Troubleshooting

### Docker/Docker Compose Issues

#### Error: `docker-compose : The term 'docker-compose' is not recognized`

**On Windows PowerShell:**

Modern Docker Desktop for Windows uses `docker compose` (as a subcommand, not a standalone tool). The hyphenated `docker-compose` command is from an older standalone tool.

**Fix — Choose one:**

**Option 1: Use `docker compose` (recommended for Windows)**
```powershell
# Instead of: docker-compose up
# Use:
docker compose up
```

**Option 2: Install standalone docker-compose**
```powershell
# Via Chocolatey (if installed)
choco install docker-compose

# Or via direct download from: 
# https://github.com/docker/compose/releases
```

**Option 3: Use the npm-based docker-compose**
```powershell
npm install -g docker-compose
```

**Verify Docker works:**
```powershell
docker --version
docker compose version
```

---

#### Error: `Address already in use`

**Problem:** Ports 3000 (frontend) or 8000 (API) are already in use.

**Solution:**
1. **Option A:** Kill the process using that port
   ```powershell
   # Find what's using port 8000
   netstat -ano | findstr :8000
   
   # Kill it (replace PID with actual number)
   taskkill /PID <PID> /F
   ```

2. **Option B:** Change the port in `docker-compose.yml`
   ```yaml
   services:
     api:
       ports:
         - "8001:8000"  # Changed from 8000 to 8001
     frontend:
       ports:
         - "3001:3000"  # Changed from 3000 to 3001
   ```
   Then access at http://localhost:3001 (frontend) and http://localhost:8001 (API)

---

#### Error: `LIGHTNING_API_KEY is not set`

**Problem:** `.env` file is missing or keys aren't configured.

**Solution:**
```powershell
# Copy the example
Copy-Item .env.example .env

# Edit .env with your credentials
# Open in notepad or VS Code:
notepad .env
```

Add these lines:
```
LIGHTNING_API_KEY=sk-lit-your-actual-key-here
SEC_USER_AGENT=Your Name your.email@example.com
```

---

#### Error: `Cannot find module or package`

**Problem:** Dependencies aren't installed.

**Local setup:**
```powershell
pip install -e .
```

**Docker:**
```powershell
# Force rebuild
docker compose up --build
```

---

### Local (Non-Docker) Issues

#### ModuleNotFoundError: No module named 'domino'

**Problem:** Python can't find the package.

**Solution:**
```powershell
# Make sure you're in the project root
cd d:\careerops

# Activate virtual environment
.\.venv\Scripts\activate

# Install in editable mode
pip install -e .
```

Then always set PYTHONPATH when running scripts:
```powershell
$env:PYTHONPATH = "."
python scripts\backtest_tsmc.py
```

---

#### Tests fail with import errors

**Solution:**
```powershell
# Ensure PYTHONPATH is set
$env:PYTHONPATH = "."

# Run tests
pytest tests/ -v
```

---

### Frontend Issues

#### Frontend can't reach API (CORS error)

**Error in browser console:** `Access to XMLHttpRequest blocked by CORS policy`

**Solution:** API must be running and CORS must be configured.

1. **Verify API is running:**
   ```powershell
   curl http://localhost:8000/health
   # Should return: {"status":"ok","corpus_size":...}
   ```

2. **CORS is already configured in `api.py`** — it allows `localhost:3000`

3. **If still getting CORS error:** 
   - Check browser console for exact error
   - Make sure both services are running: `docker compose ps`
   - Restart services: `docker compose down && docker compose up`

---

### Performance Issues

#### System is slow on first startup

**Normal behavior:**
- First run downloads embedding model (~200MB): 30-60 seconds
- First extraction run: ~30 seconds (LLM calls)
- Subsequent runs: ~1-2 seconds (cached)

**To speed up:**
- Use SSD (better than HDD)
- Pre-download model: `python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"`

---

#### Docker build takes forever

**Normal behavior:** First build downloads base images and installs dependencies.

**To speed up:**
```powershell
# Build in the background while doing something else
docker compose up --build

# Or rebuild just backend or frontend
docker compose up --build api
docker compose up --build frontend
```

---

## Technologies Used

- **Python 3.12** — Language
- **FastAPI** — Web framework
- **Pydantic** — Data validation
- **NetworkX** — Graph structure
- **sentence-transformers** — Vector embeddings
- **Lightning AI** — LLM provider (gpt-5 equivalent)
- **sec-edgar-downloader** — SEC filing ingestion
- **BeautifulSoup4 + lxml** — HTML parsing
- **React 18** — Web UI
- **Docker** — Containerization
- **Pytest** — Testing

---

## Learning Path

Read this in order:

1. **Quick Start** — Get it running locally (15 min)
2. **Architecture Overview** — Understand the data flow (20 min)
3. **Key Concepts** — Learn why design choices matter (30 min)
4. **Implementation Deep Dive** — See each phase and what was learned (60 min)
5. **How to Use** — Try different interaction patterns (15 min)
6. **Understanding the Data** — Know what the system knows (20 min)
7. **Development Journey** — Internalize the "why" behind each choice (30 min)

Total: ~3 hours to understand the entire system from concept to implementation.

---

**Built as a portfolio project to teach hybrid systems, incremental validation, and measurement-driven design.**

For questions or suggestions, open an issue or reach out.

Happy exploring!
