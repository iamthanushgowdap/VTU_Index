"""New high-impact API routes: /suggest, /ask (grounded citation Q&A), and /metrics (Prometheus)."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.ai.query_understanding import QueryUnderstandingService
from app.core.cache import get_search_cache
from app.core.metrics import get_metrics
from app.core.rate_limit import enforce_rate_limit
from app.db.models import AcademicResource, Source
from app.db.session import get_db
from app.search.engine import SearchEngine
from app.search.suggest import get_suggestions

router = APIRouter()


@router.get("/suggest", dependencies=[Depends(enforce_rate_limit)])
def suggest(
    q: str = Query(..., min_length=1, max_length=120, description="Prefix or partial query for autocomplete"),
    limit: int = Query(default=8, ge=1, le=20),
    db: Session = Depends(get_db),
) -> dict:
    get_metrics().record_suggest()
    return get_suggestions(db, q, limit=limit)


@router.get("/ask", dependencies=[Depends(enforce_rate_limit)])
async def grounded_ask(
    q: str = Query(..., min_length=2, max_length=500, description="Natural-language VTU academic question"),
    top_k: int = Query(default=5, ge=1, le=10),
    db: Session = Depends(get_db),
) -> dict:
    """Strictly grounded citation Q&A.

    Retrieves verified resources from the local index and synthesizes a concise
    answer citing ONLY real indexed resource IDs and original source URLs.
    Never hallucinates documents, subject codes, or external links.
    """
    get_metrics().record_ask()
    qu = QueryUnderstandingService()
    parsed, ai_used, ai_provider = await qu.understand(q, use_ai=True)
    search_res = SearchEngine(db).search(
        query=q,
        page_size=top_k,
        parsed_override=parsed,
        ai_used=ai_used,
        ai_provider=ai_provider,
        search_mode="hybrid",
        include_broken=False,
    )

    items = search_res["results"]
    if not items:
        return {
            "question": q,
            "grounded": True,
            "answer": (
                "No matching indexed resources were found in the database for your question. "
                "Try broadening your query, removing a filter, or crawling additional pages."
            ),
            "citations": [],
            "interpreted_query": search_res["interpreted_query"],
            "ai_used": ai_used,
        }

    citations = []
    lines = [f"Found {search_res['total']} indexed resource(s) matching your query. Top grounded sources:"]
    for idx, r in enumerate(items, start=1):
        meta_parts = [p for p in [
            r.get("subject_code"),
            f"Sem {r['semester']}" if r.get("semester") else None,
            f"{r['scheme']} scheme" if r.get("scheme") else None,
            r.get("branch"),
        ] if p]
        meta_str = f" ({', '.join(meta_parts)})" if meta_parts else ""
        lines.append(
            f"[{idx}] {r['title']}{meta_str} — {r['original_website_name']} "
            f"[{r['file_format'].upper()}, status: {r['verification_status']}]"
        )
        citations.append({
            "index": idx,
            "resource_id": r["resource_id"],
            "title": r["title"],
            "source_name": r["original_website_name"],
            "source_page_url": r["original_resource_url"],
            "verification_status": r["verification_status"],
            "relevance_score": r["relevance_score"],
        })

    return {
        "question": q,
        "grounded": True,
        "answer": "\n".join(lines),
        "citations": citations,
        "total_matches": search_res["total"],
        "facets": search_res["facets"],
        "interpreted_query": search_res["interpreted_query"],
        "ai_used": ai_used,
        "latency_ms": search_res["latency_ms"],
    }


@router.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics(db: Session = Depends(get_db)) -> str:
    cache = get_search_cache()
    extra = {
        "vtu_indexed_resources_total": db.query(AcademicResource).count(),
        "vtu_sources_total": db.query(Source).count(),
        "vtu_search_cache_size": cache.size,
        "vtu_search_cache_hit_ratio": cache.hit_ratio,
    }
    return get_metrics().render_prometheus(extra_gauges=extra)
