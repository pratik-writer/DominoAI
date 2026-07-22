# Quick Start Guide — Domino AI

Get the system running in 5 minutes.

---

## Option A: Local (No Docker, Fastest)

### Step 1: Activate Environment
```powershell
cd d:\careerops
.\.venv\Scripts\activate
```

### Step 2: Configure Keys
```powershell
notepad .env
```
Add:
```
LIGHTNING_API_KEY=sk-lit-your-key-here
SEC_USER_AGENT=Your Name your.email@example.com
```

### Step 3: Start API
```powershell
uvicorn api:app --reload
```

### Step 4: Test It
- Open http://localhost:8000/docs in browser
- Click "Try it out" on the `/ask` endpoint
- Enter query: `{"query": "Who is exposed to TSMC?"}`
- Click "Execute"

**Result:** Full answer with citations

---

## Option B: Docker (Containerized)

### Step 1: Configure Keys
```powershell
notepad .env
```
Add same keys as above.

### Step 2: Start Everything
```powershell
docker compose up
```

First time: ~5-10 minutes
Next time: ~10 seconds

### Step 3: Access

**Frontend UI:** http://localhost:3000
- Type a question
- Click "Analyze Exposure"
- See results with evidence

**API Docs:** http://localhost:8000/docs

### Step 4: Stop
```powershell
docker compose down
```

---

## Troubleshooting

### Error: "docker-compose is not recognized"

Use: `docker compose` (not `docker-compose`)

```powershell
docker compose up   # Correct for Windows
```

### Error: "Address already in use"

```powershell
netstat -ano | findstr :8000
taskkill /PID <PID> /F
```

### Error: "LIGHTNING_API_KEY is not set"

```powershell
Copy-Item .env.example .env
notepad .env
# Add your keys
```

---

## Try These Queries

- "Who has direct exposure to TSMC?"
- "Which companies would be affected if ASML faced supply disruption?"
- "What is the exposure chain from semiconductor suppliers to end manufacturers?"

---

## See the System Work

```powershell
# Run backtest demo
$env:PYTHONPATH = "."
python scripts\backtest_tsmc.py

# Run all tests
pytest tests/ -v
```

---

## What You Have

- Backend: FastAPI with hybrid retrieval
- Frontend: React web UI
- Cache: 129 pre-extracted semiconductor filing chunks
- Graph: 233 entities, 103 relationships
- Tests: 53 unit tests

---

**For detailed documentation, see README.md**
