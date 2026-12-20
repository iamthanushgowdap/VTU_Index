from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.rate_limit import enforce_rate_limit
from app.db.models import Source
from app.db.session import get_db

router = APIRouter()


def _serialize_source(s: Source) -> dict:
    p = s.policy
    return {
        "id": s.id,
        "slug": s.slug,
        "name": s.name,
        "base_url": s.base_url,
        "category": s.category,
        "adapter_name": s.adapter_name,
        "status": s.status,
        "enabled": s.enabled,
        "reliability_score": s.reliability_score,
        "last_successful_scan": s.last_successful_scan.isoformat() if s.last_successful_scan else None,
        "last_attempted_scan": s.last_attempted_scan.isoformat() if s.last_attempted_scan else None,
        "total_discovered_pages": s.total_discovered_pages,
        "total_discovered_resources": s.total_discovered_resources,
        "total_indexed_resources": s.total_indexed_resources,
        "failed_url_count": s.failed_url_count,
        "policy": {
            "crawling_allowed": p.crawling_allowed,
            "respect_robots_txt": p.respect_robots_txt,
            "allowed_discovery_methods": p.allowed_discovery_methods,
            "disallowed_paths": p.disallowed_paths,
            "crawl_frequency_hours": p.crawl_frequency_hours,
            "rate_limit_delay_seconds": p.rate_limit_delay_seconds,
            "max_pages_per_crawl": p.max_pages_per_crawl,
            "max_depth": p.max_depth,
            "requires_js_rendering": p.requires_js_rendering,
            "terms_notes": p.terms_notes,
            "restrictions_summary": p.restrictions_summary,
        }
        if p
        else None,
    }


@router.get("/sources", dependencies=[Depends(enforce_rate_limit)])
def list_sources(db: Session = Depends(get_db)) -> dict:
    rows = db.query(Source).order_by(Source.name.asc()).all()
    return {"count": len(rows), "items": [_serialize_source(r) for r in rows]}


@router.get("/sources/{source_id}", dependencies=[Depends(enforce_rate_limit)])
def get_source(source_id: str, db: Session = Depends(get_db)) -> dict:
    row = db.query(Source).filter((Source.id == source_id) | (Source.slug == source_id)).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return _serialize_source(row)
