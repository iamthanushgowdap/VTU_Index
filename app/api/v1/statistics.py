from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.rate_limit import enforce_rate_limit
from app.db.models import (
    AcademicResource,
    CrawlJob,
    DiscoveredPage,
    DuplicateRecord,
    SearchQuery,
    Source,
    Subject,
)
from app.db.session import get_db

router = APIRouter()


@router.get("/statistics", dependencies=[Depends(enforce_rate_limit)])
def get_statistics(db: Session = Depends(get_db)) -> dict:
    total_sources = db.query(Source).count()
    enabled_sources = db.query(Source).filter_by(enabled=True).count()
    total_pages = db.query(DiscoveredPage).count()
    total_resources = db.query(AcademicResource).count()
    total_subjects = db.query(Subject).count()
    total_duplicates = db.query(DuplicateRecord).count()
    total_searches = db.query(SearchQuery).count()
    total_jobs = db.query(CrawlJob).count()

    by_status = dict(
        db.query(AcademicResource.verification_status, func.count(AcademicResource.id))
        .group_by(AcademicResource.verification_status)
        .all()
    )
    by_category = dict(
        db.query(AcademicResource.category_slug, func.count(AcademicResource.id))
        .group_by(AcademicResource.category_slug)
        .all()
    )
    by_source = dict(
        db.query(AcademicResource.primary_source_name, func.count(AcademicResource.id))
        .group_by(AcademicResource.primary_source_name)
        .all()
    )

    return {
        "sources": {"total": total_sources, "enabled": enabled_sources},
        "discovered_pages": total_pages,
        "indexed_resources": total_resources,
        "subjects": total_subjects,
        "duplicate_records": total_duplicates,
        "search_queries_logged": total_searches,
        "crawl_jobs": total_jobs,
        "resources_by_verification_status": by_status,
        "resources_by_category": by_category,
        "resources_by_source": by_source,
    }
