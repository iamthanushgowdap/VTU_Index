# VTU Academic Search Engine — Phase 1 Backend

An independent, modular, AI-assisted academic search engine backend dedicated to Visvesvaraya Technological University (VTU) students.

Phase 1 delivers the complete functional backend and search engine (no frontend UI yet).

## Features
- **Configurable Source Registry** (`config/sources.yaml` + DB) with dedicated plugin adapters for all 6 initial VTU sites and easy expansion to hundreds of future sources.
- **Respectful Discovery & Crawling Engine** with `robots.txt` checking, sitemap/sitemap-index parsing, internal link & pagination discovery, conditional GET (`ETag` / `Last-Modified`), per-domain rate limiting, persistent crawl checkpoints, and optional Playwright fallback.
- **Academic Classification Engine** extracting subject codes, schemes (`2018`, `2021`, `2022`, `2025`, extensible), branches, semesters, academic categories, exam dates, and per-field confidence scores — never inventing missing metadata.
- **Normalized 16-Table Database** (PostgreSQL primary, SQLite dev/test compatible) with Alembic migrations.
- **Multi-Tier Duplicate Detection** distinguishing exact duplicates, cross-source mirrors (preserving all valid source URLs), different editions, and similar titles without blind auto-merging.
- **Hybrid Search Engine** with PostgreSQL FTS support, abbreviation expansion, typo tolerance, exact subject-code boosting, availability-aware ranking, and multi-source results. Works completely without an LLM.
- **Provider-Independent AI Query Understanding** (`none`, `ollama`, `openai_compatible`) with graceful deterministic fallback.
- **URL Verification Service** using lightweight `HEAD` / header-only streamed `GET` requests.
- **FastAPI REST API** with OpenAPI docs, rate limiting on public endpoints, and API-key / Bearer auth on administrative endpoints.
- **Celery + Redis Background Scheduler** for incremental scans, verification, and reindexing.

## Quick Start

```powershell
# 1. Install dependencies (if not already installed)
pip install -r requirements.txt

# 2. Configure environment
copy .env.example .env

# 3. Apply migrations
python -m alembic upgrade head

# 4. Run live polite source investigation
python scripts/investigate_sources.py

# 5. Run a small permitted crawl across sources
python scripts/run_crawl.py --max-pages 5

# 6. Verify indexed URLs
python scripts/run_verify.py --limit 20

# 7. Start the API server
uvicorn app.main:app --reload
```

Interactive OpenAPI docs: `http://localhost:8000/api/v1/docs`

## Docker Compose (PostgreSQL + Redis + API + Celery)

```bash
docker compose up --build
```

## Running Tests

```powershell
python -m pytest -v
```
