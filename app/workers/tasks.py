"""Celery background tasks for scheduled discovery, verification, and reindexing."""

import asyncio
from datetime import timedelta

from app.crawler.discovery import CrawlService, build_search_text
from app.db.base import utcnow
from app.db.models import AcademicResource, Source
from app.db.session import SessionLocal
from app.verification.verifier import URLVerifier
from app.workers.celery_app import celery_app


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def crawl_source_task(self, source_slug: str, max_pages: int | None = None, job_type: str = "incremental"):  # noqa: ANN001
    db = SessionLocal()
    try:
        source = db.query(Source).filter_by(slug=source_slug).first()
        if not source:
            return {"status": "skipped", "reason": f"Source '{source_slug}' not found"}
        service = CrawlService(db)
        job = asyncio.run(service.run_source_crawl(source, max_pages=max_pages, job_type=job_type))
        return {
            "job_id": job.id,
            "source": source_slug,
            "status": job.status,
            "pages_crawled": job.pages_crawled,
            "resources_indexed": job.resources_indexed,
        }
    except Exception as exc:
        raise self.retry(exc=exc)
    finally:
        db.close()


@celery_app.task
def schedule_enabled_sources() -> dict:
    db = SessionLocal()
    triggered: list[str] = []
    try:
        now = utcnow()
        sources = db.query(Source).filter_by(enabled=True).all()
        for src in sources:
            if not src.policy or not src.policy.crawling_allowed:
                continue
            freq_hours = src.policy.crawl_frequency_hours or 24
            if src.last_attempted_scan is None or (now - src.last_attempted_scan) >= timedelta(hours=freq_hours):
                crawl_source_task.delay(src.slug, job_type="incremental")
                triggered.append(src.slug)
        return {"triggered_sources": triggered}
    finally:
        db.close()


@celery_app.task
def verify_resources_batch(limit: int = 100) -> dict:
    db = SessionLocal()
    try:
        verifier = URLVerifier()
        return asyncio.run(verifier.verify_batch(db, limit=limit))
    finally:
        db.close()


@celery_app.task
def reindex_all_resources() -> dict:
    db = SessionLocal()
    try:
        resources = db.query(AcademicResource).all()
        for res in resources:
            res.search_text = build_search_text(res)
        db.commit()
        return {"reindexed": len(resources)}
    finally:
        db.close()
