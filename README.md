<div align="center">

# VtuIndex

**AI-Powered Unified Academic Search Engine for VTU Students**

Discover notes, question papers, syllabus, question banks, and lab manuals across **7 VTU portals** through a single fast, explainable, source-attributed search engine — deployed live on **Vercel + Neon PostgreSQL**.

[![Live Demo](https://img.shields.io/badge/Live_Demo-vtuindex.vercel.app-0284c7?style=for-the-badge&logo=vercel&logoColor=white)](https://vtuindex.vercel.app/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://vtuindex.vercel.app/api/v1/docs)
[![PostgreSQL](https://img.shields.io/badge/Neon_PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://neon.tech/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/Pytest-25%2F25_passing-10b981?style=for-the-badge&logo=pytest&logoColor=white)](#testing--evaluation)

[Live App](https://vtuindex.vercel.app/) · [OpenAPI Docs](https://vtuindex.vercel.app/api/v1/docs) · [Health Check](https://vtuindex.vercel.app/api/v1/health) · [Prometheus Metrics](https://vtuindex.vercel.app/api/v1/metrics)

</div>

---

## Why VtuIndex?

VTU (Visvesvaraya Technological University) students typically jump between half a dozen websites just to find one subject's notes, question banks, or syllabus. **VtuIndex** acts as an independent **search index** (similar to Google Search, not a PDF mirror):

- **Search once, browse by website:** Results are grouped into a clean, expandable **hierarchical tree** per source portal — click a website to view its matching pages and jump straight to the original resource.
- **Zero PDF hosting or mirroring:** Stores only factual metadata (title, subject code, branch, semester, scheme, category, short description) and attributes every link back to its original page.
- **Works with or without an LLM:** Deterministic query parsing + dual-space TF-IDF semantic search + Reciprocal Rank Fusion (RRF) deliver fast, accurate results even when `AI_PROVIDER=none`.

---

## Index Snapshot

| Metric | Value |
|---|---|
| **Active VTU Sources** | **7** (`robots.txt`-compliant) |
| **Pages Crawled** | **2,192** |
| **Indexed Rows / Unique Source Pages** | **4,312** / **1,941** *(API deduplicates per page)* |
| **Unique VTU Subjects** | **611** |
| **Database Schema** | **16** normalized tables (PostgreSQL / SQLite) |
| **Automated Test Suite** | **25 / 25** passing (`pytest`) |

### Indexed Source Portals

| Source | Base URL | Indexed Rows |
|---|---|---:|
| **VTU GO** | `https://vtugo.in/` | 1,874 |
| **VTU Wise** | `https://vtuwise.in/` | 1,150 |
| **VTU Mate** | `https://www.vtumate.in/` | 544 |
| **VTU Sync** | `https://vtusync.in/` | 342 |
| **VTU Adda** | `https://vtuadda.com/` | 235 |
| **Take It Easy Engineers** | `https://takeiteasyengineers.com/` | 152 |
| **VTU Circle** | `https://vtucircle.com/` | 15 |

*(Adding a new source requires only a YAML entry in `config/sources.yaml` — no search engine rewrites.)*

---

## Architecture

```mermaid
flowchart LR
    A["config/sources.yaml<br/>(Source Registry & Policies)"] --> B["Plugin Source Adapters<br/>(WordPress / Next.js / Custom SSR)"]
    B --> C["Polite Discovery & Crawler<br/>(robots.txt, Sitemap, ETag, Checkpoints)"]
    C --> D["Academic Classifier<br/>(Code, Scheme, Branch, Sem, Confidence)"]
    D --> E["Multi-Tier Deduplication<br/>(Exact, Mirror, Edition, Similar)"]
    E --> F[("Neon PostgreSQL<br/>(16 Normalized Tables)")]
    F --> G["Hybrid Search Engine<br/>(Keyword + Dual TF-IDF + RRF)"]
    F --> H["URL Verifier & Workers<br/>(HEAD / Streamed GET)"]
    G --> I["AI Query Understanding<br/>(Optional: Ollama / OpenAI-Compatible)"]
    I --> J["FastAPI REST API<br/>(/search, /ask, /suggest, /metrics)"]
    J --> K["Responsive Web UI<br/>(Mobile · Tablet · Laptop)"]
```

---

## Key Features

- **Plugin-Based Source Registry & Polite Crawler**
  - Dedicated adapters supporting WordPress (`sitemap_index.xml`), Next.js SSR (`sitemap-index.xml`), and custom SSR portals.
  - Enforces `robots.txt`, per-domain crawl delays, conditional GET (`ETag` / `Last-Modified`), SHA-256 content hashes, and persistent crawl checkpoints.
  - Ignores boilerplate `<nav>`, `<header>`, `<footer>`, and `<aside>` document links to prevent site-wide menu PDFs from polluting unrelated subject pages.
- **Rule-Based Academic Metadata Classifier**
  - Extracts subject codes (`BIS703`, `BCS502`, `BEC755C`, `21CS61`, etc.), extensible schemes (`2018`, `2021`, `2022`, `2025`), branches, semesters, academic categories, and exam dates with per-field confidence scores.
  - Never fabricates missing metadata — unknown fields stay `null`.
- **Multi-Tier Deduplication**
  - Distinguishes `exact_duplicate`, `same_document_diff_source` (preserves mirror URLs), `different_edition` (e.g., 2021 vs. 2022 scheme), and `similar_title_different_doc`.
  - Search results deduplicate redundant `Download PDF · Set N` button entries per source page URL, preferring the real HTML page title.
- **Hybrid Search & Explainable Ranking**
  - Fuses structured keyword/subject-code rules with **dual-space word (1–2 gram) + character (`char_wb` 3–5 gram) TF-IDF** cosine similarity via **weighted Reciprocal Rank Fusion (RRF)**.
  - Supports `search_mode=keyword | semantic | neural | hybrid` (optional lazy-loaded `sentence-transformers` neural hook).
  - Handles abbreviations (`DBMS`, `ML`, `CN`, `DSA`), typos (`MongoDB` ↔ `MangoDB`), live facet counts, TTL+LRU caching, and per-factor `score_breakdown` explainability.
- **Grounded Citation Q&A (`/api/v1/ask`)**
  - Answers natural-language academic questions by citing **only** real indexed resource IDs and verified source URLs — zero hallucinated links.
- **Production-Ready API & Observability**
  - FastAPI REST API with OpenAPI docs, sliding-window rate limiting, `X-API-Key` / Bearer-protected admin routes, and Prometheus-compatible `/api/v1/metrics`.
- **Mobile-First Responsive Web Interface**
  - Full-bleed **1080p compressed hero video** (`1.53 MB`, `Cache-Control: immutable`) with clean light editorial theme.
  - Progressive expanding `Launch Search` bar, custom dropdowns, clickable facet rail, and expandable **website-tree results**.

---

## API Reference

Base URL: `https://vtuindex.vercel.app/api/v1` · Interactive docs: [`/api/v1/docs`](https://vtuindex.vercel.app/api/v1/docs)

### Public Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service, database, and AI provider health |
| `GET` | `/search` | Hybrid search (`q`, `search_mode`, `branch`, `semester`, `scheme`, `category`, `source`, `file_format`, `page`, `page_size`) |
| `GET` | `/ask` | Grounded citation Q&A strictly backed by indexed resources |
| `GET` | `/suggest` | Prefix & fuzzy autocomplete + `did_you_mean` |
| `GET` | `/resources/{id}` | Full resource metadata |
| `GET` | `/resources/{id}/sources` | Primary & alternative source URLs |
| `GET` | `/sources` · `/sources/{id}` | Configured source registry & policies |
| `GET` | `/branches` · `/semesters` · `/schemes` · `/categories` · `/subjects` | Academic taxonomy |
| `GET` | `/statistics` | Live index counts by source, category & verification status |
| `GET` | `/metrics` | Prometheus-format counters, latency histograms & cache hit ratio |

### Admin Endpoints *(require `X-API-Key` or `Authorization: Bearer <ADMIN_API_KEY>`)*

`GET /admin/adapters` · `POST /admin/sources` · `PATCH /admin/sources/{id}` · `POST /admin/sources/{id}/crawl` · `GET /admin/crawl-jobs` · `POST /admin/resources/{id}/verify` · `PATCH /admin/resources/{id}` · `POST /admin/reindex`

---

## Testing & Evaluation

### Automated Tests (`pytest`)
```bash
python -m pytest -v
```
**Result:** `25 passed, 0 failed` (covers URL normalization, sitemap/HTML extraction, academic classification, deduplication, deterministic query parsing, ambiguity detection, RRF hybrid ranking, `score_breakdown`, AI fallback, autocomplete, grounded Q&A, caching, metrics, and admin auth).

### 58-Query Adversarial Retrieval Benchmark
Evaluated via `python scripts/eval_search.py` (cache disabled during timing; 252-resource snapshot):

| Mode | MRR | NDCG@10 | Hit@1 | Precision@5 | Recall@10 | Median | p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `keyword` | `0.8362` | `0.7773` | `0.8276` | `0.7279` | `0.7113` | `15.29 ms` | `80.01 ms` |
| `semantic` | `1.0000` | `1.0000` | `1.0000` | `0.7489` | `0.9060` | `20.34 ms` | `72.14 ms` |
| **`hybrid` (RRF)** | **`0.9384`** | **`0.9424`** | **`0.9138`** | **`0.7351`** | **`0.8995`** | **`27.73 ms`** | **`111.7 ms`** |

*(Pure `semantic` maximizes offline text-match NDCG@10, while production `hybrid` intentionally demotes broken/restricted links and boosts verified working resources.)*

---

## Project Structure

```text
├── api/index.py                 # Vercel serverless FastAPI entrypoint
├── vercel.json                  # Vercel caching headers & config
├── pyproject.toml               # uv / pytest / ruff config & dependencies
├── requirements.txt             # Lean serverless dependencies (Vercel)
├── requirements-worker.txt      # Celery + Redis extras (Docker workers)
├── config/sources.yaml          # Configurable source registry & crawl policies
├── alembic/                     # Database migrations (16 tables)
├── app/
│   ├── ai/                      # Provider-independent LLM interface (none | ollama | openai_compatible)
│   ├── api/v1/                  # FastAPI routers (search, ask, suggest, resources, taxonomy, sources, admin)
│   ├── classifier/              # Rule-based VTU academic metadata extractor + confidence scores
│   ├── core/                    # Config, logging, security, rate limiter, cache, Prometheus metrics
│   ├── crawler/                 # Robots checker, sitemap parser, polite fetcher, HTML/doc extractor
│   ├── db/                      # SQLAlchemy models, session pooling (NullPool on Vercel), seeding
│   ├── deduplication/           # Multi-tier duplicate detection engine
│   ├── search/                  # Query parser, ranking, TF-IDF semantic, neural hook, RRF fusion
│   ├── sources/                 # Plugin source registry & dedicated VTU site adapters
│   ├── static/                  # Responsive web UI + optimized 1.53 MB 1080p hero video
│   ├── verification/            # Lightweight HEAD / streamed GET URL verifier
│   └── workers/                 # Celery + Redis background task definitions
├── scripts/
│   ├── run_crawl.py             # Run permitted crawls for one or all sources
│   ├── run_verify.py            # Verify indexed resource URLs
│   ├── migrate_sqlite_to_neon.py# Fast bulk PostgreSQL upsert (500 rows/batch)
│   └── eval_search.py           # Reproducible MRR / NDCG@10 / p95 benchmark
├── tests/                       # 25 automated unit & integration tests
└── docker-compose.yml           # PostgreSQL 16 + Redis 7 + API + Celery worker & beat
```

---

## Local Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment (defaults to local SQLite)
copy .env.example .env

# 3. Run migrations
python -m alembic upgrade head

# 4. Crawl sources & verify links
python scripts/run_crawl.py --max-pages 30
python scripts/run_verify.py --limit 50

# 5. Start the server
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/` for the web UI or `http://127.0.0.1:8000/api/v1/docs` for Swagger UI.

### Docker Compose (Full Automated Stack)
```bash
docker compose up --build
```
Starts **PostgreSQL 16**, **Redis 7**, **FastAPI**, **Celery worker**, and **Celery beat** for hands-free scheduled crawling and URL verification.

---

## Vercel + Neon Deployment

1. Create a **Neon** PostgreSQL database and copy its connection string (`postgresql://...`).
2. Push your schema and bulk-sync local data in seconds:
   ```bash
   set "DATABASE_URL=postgresql://USER:PASS@HOST.neon.tech/neondb?sslmode=require"
   python -m alembic upgrade head
   python scripts/migrate_sqlite_to_neon.py
   ```
3. Import this repository in **Vercel** and set these 4 environment variables:
   ```env
   APP_ENV=production
   DEBUG=false
   DATABASE_URL=postgresql://...
   ADMIN_API_KEY=your-strong-random-secret
   ```
4. Deploy — `app/db/session.py` automatically normalizes `postgres://` / `postgresql://` to `postgresql+psycopg://` and uses `NullPool` on Vercel serverless.

---

## Transparency & Responsible Indexing

- **No mirroring or redistribution:** VtuIndex does not copy, host, or republish third-party PDFs or full webpages.
- **Source attribution:** Every result credits and links directly to the original source webpage.
- **Respectful crawling:** Honors `robots.txt`, `Crawl-delay`, and `Content-Signal` directives; never bypasses CAPTCHAs, logins, or paywalls.
- **Opt-out / removal:** Any website owner may request immediate removal and crawler exclusion.

---

<div align="center">

Built by **[Thanush Gowda P](https://github.com/iamthanushgowdap)** · Live at **[vtuindex.vercel.app](https://vtuindex.vercel.app/)**

</div>
