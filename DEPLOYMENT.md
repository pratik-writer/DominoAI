# Deployment Guide: Domino AI

This guide covers local development and deployment using Docker and docker-compose.

## Prerequisites

- Docker 20.10+ and Docker Compose 1.29+
- `.env` file configured with:
  - `LIGHTNING_API_KEY` (required)
  - `SEC_USER_AGENT` (required)

## Quick Start

### 1. Set up environment

```bash
# Copy the example env file
cp .env.example .env

# Edit .env with your credentials
# LIGHTNING_API_KEY=your_key_here
# SEC_USER_AGENT=Your Name your.email@example.com
```

### 2. Start services

```bash
# Build and run both backend API and frontend
docker-compose up

# On first run, this will:
# - Build the Python backend image (~3-5 min)
# - Install Node.js dependencies for frontend (~2-3 min)
# - Start both services
```

### 3. Access the application

- **Frontend UI:** http://localhost:3000
- **API Health:** http://localhost:8000/health
- **API Docs:** http://localhost:8000/docs (Swagger UI)

## Development Workflow

### Hot Reload

Both services support live reloading:

```bash
# Frontend changes: automatically refresh on save
# Backend changes: automatically restart uvicorn on save

# Watch logs
docker-compose logs -f api
docker-compose logs -f frontend
```

### Stopping Services

```bash
# Stop all containers
docker-compose down

# Stop and remove volumes (clears cached data)
docker-compose down -v
```

### Rebuilding

```bash
# Force rebuild (useful after dependency changes)
docker-compose up --build

# Rebuild specific service
docker-compose up --build api
docker-compose up --build frontend
```

## Manual Testing

### Test API directly

```bash
# Health check
curl http://localhost:8000/health

# Query the system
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

### View logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f api
docker-compose logs -f frontend

# Recent logs only
docker-compose logs --tail 50 api
```

## Production Deployment

### Docker Image Building

The backend image is multi-stage optimized:

```bash
# Build manually
docker build -t domino-ai:latest .

# Run manually
docker run \
  -p 8000:8000 \
  -e LIGHTNING_API_KEY=your_key \
  -e SEC_USER_AGENT="Your Name your@email.com" \
  -v $(pwd)/data:/app/data \
  domino-ai:latest
```

### Deploying to Cloud

For production deployment on AWS/GCP/Azure:

1. **Push image to registry**
   ```bash
   docker tag domino-ai:latest your-registry/domino-ai:latest
   docker push your-registry/domino-ai:latest
   ```

2. **Use with Kubernetes** (future)
   - Kubernetes manifests should be added to Phase 4+

3. **Environment Variables**
   - Store `LIGHTNING_API_KEY` in cloud secrets manager (not plaintext)
   - Mount secrets into containers at runtime

## Troubleshooting

### Port conflicts

If ports 3000 or 8000 are already in use:

```bash
# Change ports in docker-compose.yml
# Modify under each service's 'ports' section
ports:
  - "3001:3000"  # Frontend on 3001
  - "8001:8000"  # API on 8001
```

### Container won't start

```bash
# Check logs
docker-compose logs api

# Rebuild from scratch
docker-compose down
docker-compose up --build

# Or check if it's a networking issue
docker network ls
```

### API connection refused

```bash
# Ensure containers are running
docker-compose ps

# Check API health
docker-compose exec api curl http://localhost:8000/health

# Check frontend can reach API
docker-compose exec frontend curl http://api:8000/health
```

## Architecture

```
User Browser (http://localhost:3000)
         |
         |
    ┌────┴─────────────────────┐
    |                           |
    v                           v
Frontend (React)          Backend (FastAPI)
Port 3000                 Port 8000
    |                           |
    |                           v
    |                    data/semi_graph_cache.json
    └──── CORS allowed ─────────┘
         (localhost:3000 -> localhost:8000)
```

## Files

- **Dockerfile** - Multi-stage Python backend build
- **frontend/Dockerfile** - Node.js React build + serve
- **docker-compose.yml** - Local development orchestration
- **.dockerignore** - Files excluded from Docker context
- **api.py** - FastAPI with CORS middleware configured
- **frontend/src/** - React SPA source code

## Next Steps

- [ ] Add Kubernetes manifests for cloud deployment
- [ ] Set up CI/CD pipeline (GitHub Actions)
- [ ] Add authentication (OAuth2/JWT)
- [ ] Add database persistence (PostgreSQL)
- [ ] Add caching layer (Redis)
- [ ] Set up monitoring/logging (Prometheus, ELK)

## Support

For issues:

1. Check logs: `docker-compose logs -f`
2. Verify `.env` is configured correctly
3. Ensure ports 3000 and 8000 are available
4. Run `docker-compose down` and `docker-compose up --build` to reset
