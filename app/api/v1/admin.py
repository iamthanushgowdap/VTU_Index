from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import verify_admin_access
from app.crawler.discovery import CrawlService, build_search_text
from app.db.models import AcademicResource, CrawlJob, Source, SourcePolicy
from app.db.session import get_db
from app.schemas.api import CrawlTriggerIn, ResourceUpdateIn, SourceCreateIn, SourceUpdateIn
from app.sources.registry import list_adapters
from app.verification.verifier import URLVerifier

router = APIRouter(dependencies=[Depends(verify_admin_access)])


@router.get("/adapters")
def get_available_adapters() -> dict:
    return {"adapters": list_adapters()}


@router.post("/sources", status_code=status.HTTP_201_CREATED)
def create_source(payload: SourceCreateIn, db: Session = Depends(get_db)) -> dict:
    if db.query(Source).filter((Source.slug == payload.slug) | (Source.base_url == payload.base_url)).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Source slug or URL already exists")

    source = Source(
        slug=payload.slug,
        name=payload.name,
        base_url=payload.base_url,
        category=payload.category,
        adapter_name=payload.adapter_name,
        enabled=payload.enabled,
        reliability_score=payload.reliability_score,
        status="unverified",
    )
    db.add(source)
    db.flush()
    db.add(
        SourcePolicy(
            source_id=source.id,
            crawling_allowed=payload.crawling_allowed,
            allowed_discovery_methods=payload.allowed_discovery_methods,
            rate_limit_delay_seconds=payload.rate_limit_delay_seconds,
        )
    )
    db.commit()
    db.refresh(source)
    return {"id": source.id, "slug": source.slug, "status": source.status}


@router.patch("/sources/{source_id}")
def update_source(source_id: str, payload: SourceUpdateIn, db: Session = Depends(get_db)) -> dict:
    source = db.query(Source).filter((Source.id == source_id) | (Source.slug == source_id)).first()
    if not source:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")

    if payload.name is not None:
        source.name = payload.name
    if payload.enabled is not None:
        source.enabled = payload.enabled
    if payload.status is not None:
        source.status = payload.status
    if payload.reliability_score is not None:
        source.reliability_score = payload.reliability_score
    if source.policy:
        if payload.crawling_allowed is not None:
            source.policy.crawling_allowed = payload.crawling_allowed
        if payload.rate_limit_delay_seconds is not None:
            source.policy.rate_limit_delay_seconds = payload.rate_limit_delay_seconds
        if payload.max_pages_per_crawl is not None:
            source.policy.max_pages_per_crawl = payload.max_pages_per_crawl

    db.commit()
    return {"id": source.id, "slug": source.slug, "enabled": source.enabled, "status": source.status}


@router.post("/sources/{source_id}/crawl")
async def trigger_source_crawl(source_id: str, payload: CrawlTriggerIn, db: Session = Depends(get_db)) -> dict:
    source = db.query(Source).filter((Source.id == source_id) | (Source.slug == source_id)).first()
    if not source:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")

    service = CrawlService(db)
    job = await service.run_source_crawl(
        source=source,
        max_pages=payload.max_pages,
        force_refresh=payload.force_refresh,
    )
    return {
        "job_id": job.id,
        "source": source.slug,
        "status": job.status,
        "pages_discovered": job.pages_discovered,
        "pages_crawled": job.pages_crawled,
        "resources_found": job.resources_found,
        "resources_indexed": job.resources_indexed,
        "errors_count": job.errors_count,
    }


@router.get("/crawl-jobs")
def list_crawl_jobs(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict:
    q = db.query(CrawlJob)
    if status_filter:
        q = q.filter(CrawlJob.status == status_filter)
    jobs = q.order_by(CrawlJob.created_at.desc()).limit(limit).all()
    return {
        "count": len(jobs),
        "items": [
            {
                "job_id": j.id,
                "source_id": j.source_id,
                "job_type": j.job_type,
                "status": j.status,
                "pages_discovered": j.pages_discovered,
                "pages_crawled": j.pages_crawled,
                "resources_found": j.resources_found,
                "resources_indexed": j.resources_indexed,
                "errors_count": j.errors_count,
                "created_at": j.created_at.isoformat(),
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
            }
            for j in jobs
        ],
    }


@router.post("/resources/{resource_id}/verify")
async def verify_single_resource(resource_id: str, db: Session = Depends(get_db)) -> dict:
    res = db.query(AcademicResource).filter_by(id=resource_id).first()
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")

    outcome = await URLVerifier().verify_resource(db, res)
    return {
        "resource_id": res.id,
        "url": outcome.url,
        "method": outcome.method,
        "http_status": outcome.http_status,
        "final_url": outcome.final_url,
        "verification_status": outcome.status,
        "response_time_ms": outcome.response_time_ms,
        "error": outcome.error_message,
    }


@router.patch("/resources/{resource_id}")
def correct_resource_metadata(resource_id: str, payload: ResourceUpdateIn, db: Session = Depends(get_db)) -> dict:
    res = db.query(AcademicResource).filter_by(id=resource_id).first()
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")

    for field_name in (
        "title", "subject_name", "subject_code", "branch_code",
        "semester_number", "scheme_year", "category_slug", "description",
    ):
        val = getattr(payload, field_name)
        if val is not None:
            setattr(res, field_name, val)

    res.search_text = build_search_text(res)
    db.commit()
    return {"resource_id": res.id, "updated": True}


@router.post("/reindex")
def reindex_resources(db: Session = Depends(get_db)) -> dict:
    resources = db.query(AcademicResource).all()
    for res in resources:
        res.search_text = build_search_text(res)
    db.commit()
    return {"reindexed": len(resources)}
