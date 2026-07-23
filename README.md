# Domino AI

Financial contagion analysis through supply chain knowledge graphs. Given a disruption event (e.g. "TSMC supply shortage"), the system identifies which companies are exposed — directly and through multi-hop supply chain dependencies.

**Key insight:** Vector search alone misses indirect exposure paths. Hybrid retrieval (dense vectors + knowledge graph traversal) surfaces contagion chains that pure LLM reasoning cannot discover reliably.

---

## How It Works

```
Query: "Who is exposed to TSMC?"
                │
                ▼
┌──────────────────────────────┐
│  Hybrid Retriever            │
│  ┌────────┐  ┌────────────┐ │
│  │ Vector │  │ Graph BFS  │ │
│  │ Search │  │ (N-hop)    │ │
│  └───┬────┘  └─────┬──────┘ │
│      └──── fuse ────┘        │
└──────────────┬───────────────┘
               ▼
┌──────────────────────────────┐
│  LLM (GPT-5 via Lightning)  │
│  Prompted with graph context │
└──────────────┬───────────────┘
               ▼
     Structured answer with
     citations and exposure paths
```

The knowledge graph is built from SEC EDGAR 10-K/20-F filings using LLM-based entity extraction. Entities (companies, banks) and relationships (supplier_of, customer_of, competitor_of) are cached as JSON — no database required.

---

## Quick Start

```bash
# Install
pip install -e .
cp .env.example .env   # add your LIGHTNING_API_KEY

# Run API
uvicorn api:app --reload
# → http://localhost:8000/docs

# Run with Docker (API + React frontend)
docker compose up
# → http://localhost:3000
```

---

## Evaluation Results

```
$ python eval/run_eval.py --suite semi

Case                       Retrieval     Entity
--------------------------------------------------
tsmc_direct_customers           1.00       1.00
nvidia_suppliers                1.00       1.00
asml_competitors                1.00       1.00
amd_supply_chain                1.00       1.00
lam_research_competitors        1.00       1.00
--------------------------------------------------
AVERAGE                         1.00       1.00
```

| Metric | Value |
|--------|-------|
| Retrieval Recall | 1.00 |
| Entity Recall | 1.00 |
| Knowledge Graph | 233 entities, 103 relationships |
| Data Source | SEC EDGAR 10-K/20-F (16 semiconductor companies) |
| Unit Tests | 53 passing |

---

## Architecture

```
domino/
├── corpus.py          # Load articles from disk
├── retrieval.py       # Dense vector search (sentence-transformers)
├── graph.py           # Knowledge graph store + BFS expansion
├── graph_cache.py     # Disk cache for extracted graphs
├── extraction.py      # LLM-based entity/relation extraction
├── entity_resolution.py  # Deduplication (legal suffixes, aliases)
├── hybrid.py          # Fuses vector + graph scores
├── pipeline.py        # RAG: retrieve → prompt → LLM → answer
├── llm.py             # Lightning AI API client
├── edgar.py           # SEC EDGAR filing downloader
└── config.py          # Settings via pydantic-settings

api.py                 # FastAPI server (/ask, /health)
eval/                  # Benchmark queries + scoring harness
tests/                 # 53 unit tests (all faked, no LLM calls)
frontend/              # React SPA (query form + results)
```

---

## Example Output

**Query:** "Who is exposed to TSMC?"

**Response (abbreviated):**

> **Direct exposure:**
> - NVIDIA — TSMC is a supplier [nvda_2022_rf_05]
> - AMD — TSMC is a supplier [amd_2022_rf_07]
>
> **Indirect exposure via NVIDIA's dependence on TSMC:**
> - Samsung, SK Hynix, Micron (co-suppliers whose shipments depend on NVIDIA's TSMC-manufactured chips)
> - Intel, Qualcomm, Broadcom (competitors affected by NVIDIA's access to TSMC capacity)

---

## Running Tests

```bash
# Unit tests (no API key needed, ~2s)
pytest tests/ -v

# Evaluation benchmark (requires LIGHTNING_API_KEY, ~5 min)
PYTHONPATH=. python eval/run_eval.py --suite semi
```

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI, sentence-transformers, Pydantic
- **LLM:** GPT-5 via Lightning AI (OpenAI-compatible endpoint)
- **Frontend:** React 18
- **Deployment:** Docker, docker-compose
- **Data:** SEC EDGAR XBRL filings

---

## Design Decisions

**Why knowledge graphs over vanilla RAG?**
Vector similarity finds documents mentioning TSMC. But it can't discover that Company X → supplies NVIDIA → depends on TSMC. Graph BFS traversal finds these multi-hop paths, then the hybrid scorer ranks them.

**Why cache-only mode?**
Raw SEC filings are 386MB+. Loading them crashes low-memory systems. The extracted graph cache (76KB) contains all the relationship data needed for queries. Raw files are only needed when rebuilding the graph.

**Why Protocol types instead of concrete imports?**
`sentence-transformers` imports TensorFlow (2GB allocation). Using Protocol-based typing in `hybrid.py` and `pipeline.py` means TensorFlow only loads when actually embedding articles — not on every startup.
