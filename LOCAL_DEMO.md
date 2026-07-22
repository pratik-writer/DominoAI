# Domino AI - Local Demo Guide

**Complete guide to running the system locally and seeing everything work.**

---

## Step 1: Prerequisites Check (2 minutes)

Make sure you have:
- Python 3.12+ installed
- Node.js 20+ (optional, only if running React frontend)
- Your LIGHTNING_API_KEY from the .env file

```bash
python --version          # Should show 3.12+
node --version            # Optional, only needed for frontend
```

---

## Step 2: Setup Environment (3 minutes)

```bash
cd d:\careerops

# Create virtual environment
python -m venv .venv

# Activate it (Windows)
.venv\Scripts\activate

# Or for macOS/Linux:
# source .venv/bin/activate

# Install dependencies
pip install -e .

# Setup .env file
copy .env.example .env

# Edit .env and add your credentials:
# - LIGHTNING_API_KEY=your_key_here
# - SEC_USER_AGENT=Your Name your.email@example.com
```

---

## Step 3: Option A - Backend Only (Simplest, 2 minutes)

This runs just the API server. You can test via curl or Swagger UI.

```bash
# Terminal 1: Start backend
python -m uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

You'll see:
```
INFO:     Will watch for changes in these directories: ['D:\careerops']
INFO:     Uvicorn running on http://0.0.0.0:8000
INFO:     Started server process [1234]
INFO:     Application startup complete
```

**Test it:**

Open your browser to: **http://localhost:8000/docs**

You'll see the Swagger UI with endpoints:
- **GET /health** - System status
- **POST /ask** - Query the system

Try clicking `/ask` → "Try it out" and enter:
```json
{
  "query": "Who is exposed to TSMC?"
}
```

Click "Execute" and see the answer with supporting articles.

---

## Step 4: Option B - Full Stack (Backend + React UI, 5 minutes)

This runs the API backend and a React web interface.

### Terminal 1: Start Backend API

```bash
python -m uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

### Terminal 2: Setup and Run React Frontend

```bash
cd frontend

# Install dependencies (one time)
npm install

# Start development server
npm start
```

You'll see:
```
Compiled successfully!

You can now view domino-frontend in the browser.

  Local:            http://localhost:3000
  On Your Network:  http://192.168.x.x:3000
```

Open browser to: **http://localhost:3000**

You'll see:
- Purple gradient header: "Domino AI"
- Query form: "Ask about financial exposure"
- Example queries showing
- Ready to accept input

### Try a Query

Type in the form:
```
Who is exposed to TSMC?
```

Click "Analyze Exposure"

You'll see:
- Loading state appears briefly
- Answer text displays (from the backend)
- Supporting evidence section with article IDs
- Exposed entities grid showing related companies

---

## Step 5: Testing Different Queries

Try these example queries to see the system in action:

**Query 1: Direct Exposure**
```
Who has material exposure to ASML?
```
Expected: Companies that directly depend on ASML (customers, competitors)

**Query 2: Multi-hop Supply Chain**
```
Which companies would be affected if Taiwan Semiconductor faces disruption?
```
Expected: Direct suppliers, customers, and indirect reaches

**Query 3: Banking Exposure**
```
What is the exposure chain from semiconductor suppliers to manufacturers?
```
Expected: Traces relationships through the supply network

**Query 4: Backtest Scenario**
```
TSMC supply chain disruption - who is at risk?
```
Expected: Tiered risk analysis

---

## Step 6: Advanced Testing - Scripts & APIs

### Test Backend API Directly (via curl)

```bash
# Health check
curl http://localhost:8000/health

# Single query
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d "{\"query\": \"Who is exposed to TSMC?\"}"

# See formatted response
curl -s http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d "{\"query\": \"Who is exposed to TSMC?\"}" | python -m json.tool
```

### Run Backtest Demo

In a new terminal:

```bash
python scripts/backtest_tsmc.py
```

Output:
```
======================================================================
Supply Chain Disruption Backtest: TSMC
======================================================================

Trigger Entity: TSMC
Graph Size: 233 entities, exposure analysis follows...

DIRECT EXPOSURE (1 hop from TSMC):
  NVIDIA                                   (supplier_of         ) 15 articles
  AMD                                      (supplier_of         ) 13 articles
  Intel Corporation                        (competitor_of       ) 13 articles
  Lam Research Corporation                 (customer_of         ) 10 articles
  Applied Materials                        (customer_of, supplier_of)  7 articles

INDIRECT EXPOSURE (2 hops):
  Samsung Electronics Co., Ltd.            (unknown             ) 13 articles
  ASML                                     (unknown             ) 12 articles
  KLA                                      (unknown             )  9 articles
  [and 60 more entities...]

EXPOSURE SUMMARY
Total exposed entities: 72
  Distance 1 hops:  5 entities
  Distance 2 hops: 63 entities
  Distance 3 hops:  4 entities

TOP 10 AT-RISK ENTITIES (by article coverage):
   1. NVIDIA                              dist=1 articles=15 (supplier_of)
   2. AMD                                 dist=1 articles=13 (supplier_of)
   [and 8 more...]
```

### Run Unit Tests

```bash
pytest tests/ -v

# Run specific test
pytest tests/test_graph.py -v

# Run with coverage
pytest tests/ --cov=domino
```

### Probe the Graph

```bash
python scripts/probe_graph.py
```

Shows: Entity graph structure, N-hop expansion, reachability analysis

---

## Step 7: Understanding the Output

### API Response Format

```json
{
  "answer": "TSMC is a leading semiconductor manufacturer. Direct customers include NVIDIA (GPU chips), AMD (processors)...",
  "sources": [
    {
      "id": "tsm_2022_rf_01",
      "title": "Taiwan Semiconductor Manufacturing Company 10-K",
      "excerpt": "Our primary products include..."
    },
    {
      "id": "nvda_2022_rf_02",
      "title": "NVIDIA 10-K",
      "excerpt": "We rely on Taiwan Semiconductor..."
    }
  ],
  "exposed_entities": [
    "NVIDIA",
    "AMD",
    "Intel Corporation",
    "Qualcomm",
    "Broadcom",
    ...
  ]
}
```

**Understanding each section:**
- **answer:** LLM's response based on retrieved documents
- **sources:** Articles supporting the answer (with IDs, titles, excerpts)
- **exposed_entities:** Companies identified as having exposure/relationships

---

## Step 8: Live Debugging

### See what the system is thinking:

**Check what entities exist:**
```bash
python -c "
from domino.config import get_settings
from domino.graph_cache import _load_cache
from domino.models import ArticleGraph
from domino.graph import GraphStore
import json

settings = get_settings()
cache = _load_cache(settings.data_dir / 'semi_graph_cache.json')
graphs = [ArticleGraph.model_validate(e['graph']) for e in cache.values()]
store = GraphStore(graphs)

print(f'Total entities: {len(store.entity_names)}')
print(f'\\nTop 10 entities by mentions:')
for entity in store.entity_names[:10]:
    print(f'  - {entity}')
"
```

**Check graph reachability:**
```bash
python -c "
from domino.config import get_settings
from domino.graph_cache import _load_cache
from domino.models import ArticleGraph
from domino.graph import GraphStore

settings = get_settings()
cache = _load_cache(settings.data_dir / 'semi_graph_cache.json')
graphs = [ArticleGraph.model_validate(e['graph']) for e in cache.values()]
store = GraphStore(graphs)

# Check TSMC reach
reach = store.expand(['TSMC'], hops=2)
print(f'TSMC reaches {len(reach)} entities in 2 hops')
print(f'Direct neighbors:')
for entity in list(reach)[:10]:
    print(f'  - {entity}')
"
```

**See extracted entities from a specific company:**
```bash
python -c "
from domino.config import get_settings
from domino.graph_cache import _load_cache
from domino.models import ArticleGraph
from collections import Counter

settings = get_settings()
cache = _load_cache(settings.data_dir / 'semi_graph_cache.json')

# Get all entities
all_entities = []
for entry in cache.values():
    graph = ArticleGraph.model_validate(entry['graph'])
    all_entities.extend([e.name for e in graph.entities])

entity_counts = Counter(all_entities)
print('Top 20 entities by mention:')
for name, count in entity_counts.most_common(20):
    print(f'  {count:2d}x  {name}')
"
```

---

## Step 9: Common Issues & Fixes

### Issue: "ModuleNotFoundError: No module named 'domino'"
**Fix:** Make sure you activated the venv and ran `pip install -e .`
```bash
.venv\Scripts\activate
pip install -e .
```

### Issue: "LIGHTNING_API_KEY not found"
**Fix:** Create .env file with your credentials
```bash
copy .env.example .env
# Edit .env and add your key
```

### Issue: Frontend can't connect to backend
**Fix:** Make sure backend is running on port 8000
```bash
# Check if port is in use
netstat -ano | findstr :8000

# Kill process if needed (on Windows)
taskkill /PID <PID> /F
```

### Issue: Slow first startup
**Expected:** First run takes 30-60 seconds (loading models, extracting graph)
**Subsequent runs:** ~5 seconds (cached data)

### Issue: Out of memory
**Fix:** The model is ~500MB. Make sure you have 2GB+ RAM free.

---

## Step 10: Exploring the Codebase

Once you see it working, explore:

1. **API Layer** (`api.py`)
   - How requests are handled
   - CORS configuration

2. **Pipeline** (`domino/pipeline.py`)
   - How query → retrieval → LLM works

3. **Graph** (`domino/graph.py`)
   - How N-hop expansion works
   - How reachability is computed

4. **Extraction** (`domino/extraction.py`)
   - How entities and relations are extracted from text

5. **Entity Resolution** (`domino/entity_resolution.py`)
   - How name canonicalization works

---

## Step 11: Clean Shutdown

**To stop the backend:**
```
Press CTRL+C in the terminal running uvicorn
```

**To stop the frontend:**
```
Press CTRL+C in the terminal running npm start
```

**To clear cache and start fresh:**
```bash
rm data/semi_graph_cache.json
# Next run will rebuild the graph (slower, ~30-60 seconds)
```

---

## Next: Try Everything

1. **Backend only:**
   - Start API server
   - Test via Swagger UI at http://localhost:8000/docs

2. **Full stack:**
   - Start API server
   - Start React frontend
   - Query via http://localhost:3000

3. **Scripts:**
   - Run backtest: `python scripts/backtest_tsmc.py`
   - Run tests: `pytest tests/`
   - Probe graph: `python scripts/probe_graph.py`

4. **Direct API:**
   - Use curl to test endpoints
   - Python SDK usage for programmatic access

---

## You're Ready!

You now have a fully functional, locally-running financial contagion analysis system. 

**The system:**
- ✅ Extracts entities and relationships from SEC filings
- ✅ Builds a knowledge graph of supply chains
- ✅ Answers queries about multi-hop exposure
- ✅ Shows evidence articles
- ✅ Provides a web UI

Start with the simplest option (Backend only via Swagger UI), then try the full stack with React.

Happy exploring!
