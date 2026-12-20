from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.ai.query_understanding import QueryUnderstandingService
from app.core.rate_limit import enforce_rate_limit
from app.db.session import get_db
from app.search.engine import SearchEngine

router = APIRouter()


@router.get("/search", dependencies=[Depends(enforce_rate_limit)])
async def search_resources(
    q: str = Query(..., min_length=1, max_length=500, description="Search query (natural language or subject code)"),
    branch: str | None = Query(default=None, description="Filter by branch code, e.g., CSE, ISE, ECE"),
    semester: int | None = Query(default=None, ge=1, le=8, description="Filter by semester (1-8)"),
    scheme: str | None = Query(default=None, description="Filter by scheme year, e.g., 2022, 2025"),
    category: str | None = Query(default=None, description="Filter by resource category slug"),
    source: str | None = Query(default=None, description="Filter by source slug, e.g., vtugo"),
    file_format: str | None = Query(default=None, description="Filter by document format, e.g., pdf, html"),
    include_broken: bool = Query(default=True, description="Whether to include broken-link entries (penalized)"),
    search_mode: str = Query(default="hybrid", description="Ranking mode: keyword | semantic | hybrid"),
    use_ai: bool = Query(default=True, description="Enable optional LLM query understanding if configured"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    qu = QueryUnderstandingService()
    parsed, ai_used, ai_provider = await qu.understand(q, use_ai=use_ai)

    engine = SearchEngine(db)
    return engine.search(
        query=q,
        branch=branch,
        semester=semester,
        scheme=scheme,
        category=category,
        source_slug=source,
        document_format=file_format,
        include_broken=include_broken,
        search_mode=search_mode,
        page=page,
        page_size=page_size,
        parsed_override=parsed,
        ai_used=ai_used,
        ai_provider=ai_provider,
    )
