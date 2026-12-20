"""Discovery and crawl execution service with robots.txt compliance and checkpoints."""

import logging
from collections import deque
from urllib.parse import urljoin

import httpx
from sqlalchemy.orm import Session

from app.classifier.academic_classifier import AcademicClassifier
from app.classifier.normalizer import normalize_text, normalize_title
from app.core.config import get_settings
from app.core.exceptions import PolicyViolationError
from app.crawler.extractor import extract_page
from app.crawler.fetcher import PoliteFetcher
from app.crawler.robots import RobotsChecker
from app.crawler.sitemap import parse_sitemap_xml
from app.crawler.url_utils import is_same_domain, normalize_url
from app.db.base import utcnow
from app.db.models import (
    AcademicResource,
    Branch,
    CrawlJob,
    CrawlLog,
    DiscoveredPage,
    ResourceCategory,
    ResourceURL,
    Scheme,
    Semester,
    Source,
    Subject,
)
from app.deduplication.engine import detect_and_record_duplicates
from app.sources.registry import get_adapter

logger = logging.getLogger(__name__)


def build_search_text(res: AcademicResource) -> str:
    parts = [
        res.subject_code or "",
        res.subject_name or "",
        res.title or "",
        res.description or "",
        res.branch_code or "",
        res.department or "",
        f"{res.semester_number}th semester sem {res.semester_number}" if res.semester_number else "",
        f"{res.scheme_year} scheme" if res.scheme_year else "",
        res.category_slug.replace("_", " "),
        res.primary_source_name or "",
        res.document_format or "",
    ]
    return normalize_text(" ".join(p for p in parts if p))


class CrawlService:
    """Runs permitted discovery and metadata extraction jobs for a configured source."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.classifier = AcademicClassifier()

    def _log(self, job: CrawlJob, level: str, message: str, url: str | None = None, details: dict | None = None) -> None:
        self.db.add(
            CrawlLog(
                job_id=job.id,
                level=level.upper(),
                url=url,
                message=message[:2000],
                details=details or {},
            )
        )

    async def run_source_crawl(
        self,
        source: Source,
        max_pages: int | None = None,
        job_type: str = "discovery",
        force_refresh: bool = False,
    ) -> CrawlJob:
        policy = source.policy
        if not source.enabled:
            raise PolicyViolationError(f"Source '{source.slug}' is disabled.")
        if not policy or not policy.crawling_allowed:
            raise PolicyViolationError(
                f"Automated crawling is not permitted by policy for source '{source.slug}'."
            )

        limit = min(max_pages, policy.max_pages_per_crawl) if max_pages else policy.max_pages_per_crawl
        adapter = get_adapter(source.adapter_name, source.base_url, source.config_json)
        fetcher = PoliteFetcher(
            user_agent=self.settings.CRAWLER_USER_AGENT,
            timeout_seconds=self.settings.CRAWLER_TIMEOUT_SECONDS,
            max_retries=self.settings.CRAWLER_MAX_RETRIES,
            default_delay_seconds=policy.rate_limit_delay_seconds,
            enable_playwright=self.settings.CRAWLER_ENABLE_PLAYWRIGHT,
        )
        robots = RobotsChecker(self.settings.CRAWLER_USER_AGENT)

        job = CrawlJob(
            source_id=source.id,
            job_type=job_type,
            status="running",
            started_at=utcnow(),
            checkpoint={"visited": [], "queue_count": 0},
        )
        self.db.add(job)
        source.last_attempted_scan = utcnow()
        self.db.commit()
        self.db.refresh(job)

        # Load taxonomy lookups for foreign-key linking
        branch_map = {b.code: b.id for b in self.db.query(Branch).all()}
        sem_map = {s.number: s.id for s in self.db.query(Semester).all()}
        scheme_map = {sc.year: sc.id for sc in self.db.query(Scheme).all()}
        cat_map = {c.slug: c.id for c in self.db.query(ResourceCategory).all()}

        queue: deque[tuple[str, int, str]] = deque()
        queued_set: set[str] = set()

        def enqueue(url: str, depth: int, method: str) -> None:
            norm = normalize_url(url, base_url=source.base_url)
            if not norm or norm in queued_set:
                return
            if depth > policy.max_depth:
                return
            if not is_same_domain(norm, source.base_url):
                return
            if not adapter.should_crawl_page(norm):
                return
            if policy.respect_robots_txt and not robots.is_allowed(norm):
                return
            queued_set.add(norm)
            queue.append((norm, depth, method))

        async with httpx.AsyncClient(timeout=self.settings.CRAWLER_TIMEOUT_SECONDS, follow_redirects=True) as client:
            # 1. Fetch robots.txt
            if policy.respect_robots_txt:
                robots_url = urljoin(source.base_url, "/robots.txt")
                rb = await fetcher.fetch(robots_url, client=client, delay_seconds=0.2)
                if rb.status_code == 200 and rb.text:
                    robots.load_text(source.base_url, rb.text)
                    policy.robots_txt_snapshot = rb.text[:8000]
                    policy.last_policy_checked_at = utcnow()
                    self._log(job, "INFO", "Loaded robots.txt", url=robots_url)

            # 2. Seed URLs
            for seed in adapter.get_seed_urls():
                enqueue(seed, 0, "seed")

            # 3. Sitemap discovery (if permitted by policy)
            if "sitemap" in (policy.allowed_discovery_methods or []):
                sitemap_queue = deque(adapter.get_sitemap_urls())
                seen_sitemaps: set[str] = set()
                while sitemap_queue and len(seen_sitemaps) < 10 and len(queued_set) < limit * 4:
                    sm_url = sitemap_queue.popleft()
                    if sm_url in seen_sitemaps:
                        continue
                    seen_sitemaps.add(sm_url)
                    sm_res = await fetcher.fetch(sm_url, client=client, delay_seconds=0.5)
                    if sm_res.status_code != 200 or not sm_res.text:
                        self._log(job, "WARNING", f"Sitemap unavailable ({sm_res.status_code})", url=sm_url)
                        continue
                    child_sitemaps, entries = parse_sitemap_xml(sm_res.text)
                    for child in child_sitemaps[:6]:
                        if child not in seen_sitemaps:
                            sitemap_queue.append(child)
                    for entry in entries[: limit * 3]:
                        enqueue(entry.loc, 1, "sitemap")
                    self._log(
                        job,
                        "INFO",
                        f"Parsed sitemap: {len(child_sitemaps)} children, {len(entries)} URLs",
                        url=sm_url,
                    )

            job.pages_discovered = len(queued_set)
            self.db.commit()

            # 4. Crawl loop with persistent checkpoints
            visited_count = 0
            while queue and visited_count < limit:
                url, depth, method = queue.popleft()
                page = (
                    self.db.query(DiscoveredPage)
                    .filter_by(source_id=source.id, normalized_url=url)
                    .first()
                )
                if not page:
                    page = DiscoveredPage(
                        source_id=source.id,
                        url=url,
                        normalized_url=url,
                        depth=depth,
                        discovery_method=method,
                        status="pending",
                    )
                    self.db.add(page)
                    self.db.flush()

                etag = None if force_refresh else page.etag
                last_mod = None if force_refresh else page.last_modified_header
                res = await fetcher.fetch(
                    url,
                    client=client,
                    delay_seconds=policy.rate_limit_delay_seconds,
                    etag=etag,
                    last_modified=last_mod,
                    use_playwright=policy.requires_js_rendering,
                )
                visited_count += 1
                job.pages_crawled = visited_count
                page.last_crawled_at = utcnow()
                page.http_status = res.status_code
                page.content_type = res.content_type or None

                if res.error:
                    page.status = "failed"
                    page.error_message = res.error
                    job.errors_count += 1
                    source.failed_url_count += 1
                    self._log(job, "ERROR", res.error, url=url)
                    continue

                if res.not_modified:
                    page.status = "skipped"
                    continue

                if res.status_code and res.status_code >= 400:
                    page.status = "failed"
                    page.error_message = f"HTTP {res.status_code}"
                    job.errors_count += 1
                    source.failed_url_count += 1
                    continue

                if res.content_hash and page.content_hash == res.content_hash and not force_refresh:
                    page.status = "skipped"
                    continue

                page.status = "crawled"
                page.content_hash = res.content_hash
                page.etag = res.etag
                page.last_modified_header = res.last_modified

                if "html" not in (res.content_type or "").lower() or not res.text:
                    continue

                extracted = extract_page(res.text, res.final_url or url, source.base_url)
                page.page_title = extracted.title
                page.canonical_url = extracted.canonical_url

                # Follow internal & pagination links up to depth/budget
                if "internal_link" in (policy.allowed_discovery_methods or []):
                    for link in extracted.internal_links[:30]:
                        if len(queued_set) < limit * 3:
                            enqueue(link.normalized_url, depth + 1, "internal_link")
                    for pag_url in extracted.pagination_links[:5]:
                        if len(queued_set) < limit * 3:
                            enqueue(pag_url, depth + 1, "pagination")

                candidates = adapter.extract_candidates(
                    page_url=res.final_url or url,
                    normalized_page_url=url,
                    extracted=extracted,
                    content_hash=res.content_hash,
                )
                job.resources_found += len(candidates)

                for cand in candidates:
                    indexed = self._upsert_resource(
                        source=source,
                        cand=cand,
                        branch_map=branch_map,
                        sem_map=sem_map,
                        scheme_map=scheme_map,
                        cat_map=cat_map,
                    )
                    if indexed:
                        job.resources_indexed += 1

                if visited_count % 10 == 0:
                    job.checkpoint = {
                        "visited_count": visited_count,
                        "remaining_queue": len(queue),
                        "last_url": url,
                    }
                    self.db.commit()

        # Finalize job & source counters
        job.completed_at = utcnow()
        job.status = "completed" if job.errors_count == 0 else ("partial" if job.pages_crawled > job.errors_count else "failed")
        job.checkpoint = {"visited_count": job.pages_crawled, "remaining_queue": len(queue), "done": True}

        source.total_discovered_pages = self.db.query(DiscoveredPage).filter_by(source_id=source.id).count()
        source.total_indexed_resources = self.db.query(AcademicResource).filter_by(primary_source_id=source.id).count()
        source.total_discovered_resources = max(source.total_discovered_resources, source.total_indexed_resources)
        if job.status in ("completed", "partial"):
            source.last_successful_scan = utcnow()
            source.status = "active" if job.status == "completed" else "degraded"
        else:
            source.status = "degraded"
            err_hist = list(source.error_history or [])
            err_hist.append({"at": utcnow().isoformat(), "job_id": job.id, "errors": job.errors_count})
            source.error_history = err_hist[-20:]

        self.db.commit()
        self.db.refresh(job)
        return job

    def _upsert_resource(
        self,
        source: Source,
        cand,  # noqa: ANN001
        branch_map: dict[str, str],
        sem_map: dict[int, str],
        scheme_map: dict[str, str],
        cat_map: dict[str, str],
    ) -> bool:
        cls = self.classifier.classify(
            title=cand.title,
            url=cand.document_url or cand.normalized_url,
            description=cand.description,
            headings=cand.headings,
        )

        # Link or create subject record only when subject_code is confidently identified
        subject_id = None
        if cls.subject_code:
            subj = self.db.query(Subject).filter_by(code=cls.subject_code).first()
            if not subj:
                subj = Subject(
                    code=cls.subject_code,
                    name=cls.subject_name or cls.subject_code,
                    normalized_name=normalize_text(cls.subject_name or cls.subject_code),
                    branch_id=branch_map.get(cls.branch_code) if cls.branch_code else None,
                    semester_id=sem_map.get(cls.semester_number) if cls.semester_number else None,
                    scheme_id=scheme_map.get(cls.scheme_year) if cls.scheme_year else None,
                )
                self.db.add(subj)
                self.db.flush()
            subject_id = subj.id

        existing = (
            self.db.query(AcademicResource)
            .filter_by(primary_source_id=source.id, normalized_url=cand.normalized_url)
            .first()
        )
        if existing:
            existing.title = cand.title
            existing.normalized_title = normalize_title(cand.title)
            existing.description = cand.description or existing.description
            existing.document_url = cand.document_url or existing.document_url
            existing.content_hash = cand.content_hash or existing.content_hash
            existing.subject_code = cls.subject_code or existing.subject_code
            existing.subject_name = cls.subject_name or existing.subject_name
            existing.subject_id = subject_id or existing.subject_id
            existing.branch_code = cls.branch_code or existing.branch_code
            existing.branch_id = branch_map.get(existing.branch_code) if existing.branch_code else existing.branch_id
            existing.semester_number = cls.semester_number or existing.semester_number
            existing.semester_id = sem_map.get(existing.semester_number) if existing.semester_number else existing.semester_id
            existing.scheme_year = cls.scheme_year or existing.scheme_year
            existing.scheme_id = scheme_map.get(existing.scheme_year) if existing.scheme_year else existing.scheme_id
            existing.category_slug = cls.category_slug
            existing.category_id = cat_map.get(cls.category_slug)
            existing.metadata_confidence = cls.metadata_confidence
            existing.field_confidence = cls.field_confidence
            existing.search_text = build_search_text(existing)
            return False

        resource = AcademicResource(
            title=cand.title,
            normalized_title=normalize_title(cand.title),
            description=cand.description,
            university="VTU",
            scheme_id=scheme_map.get(cls.scheme_year) if cls.scheme_year else None,
            scheme_year=cls.scheme_year,
            branch_id=branch_map.get(cls.branch_code) if cls.branch_code else None,
            branch_code=cls.branch_code,
            department=cls.department,
            semester_id=sem_map.get(cls.semester_number) if cls.semester_number else None,
            semester_number=cls.semester_number,
            subject_id=subject_id,
            subject_name=cls.subject_name,
            subject_code=cls.subject_code,
            category_id=cat_map.get(cls.category_slug),
            category_slug=cls.category_slug,
            exam_month=cls.exam_month,
            exam_year=cls.exam_year,
            academic_year=cls.academic_year,
            document_format=cand.document_format or cls.document_format,
            primary_source_id=source.id,
            primary_source_name=source.name,
            primary_source_url=source.base_url,
            original_url=cand.original_url,
            normalized_url=cand.normalized_url,
            document_url=cand.document_url,
            content_hash=cand.content_hash,
            metadata_confidence=cls.metadata_confidence,
            field_confidence=cls.field_confidence,
            verification_status="unknown",
            ad_page_category=cls.category_slug,
        )
        resource.search_text = build_search_text(resource)
        self.db.add(resource)
        self.db.flush()

        # Primary ResourceURL entry
        if not self.db.query(ResourceURL).filter_by(normalized_url=cand.normalized_url).first():
            self.db.add(
                ResourceURL(
                    resource_id=resource.id,
                    source_id=source.id,
                    url=cand.original_url,
                    normalized_url=cand.normalized_url,
                    canonical_url=cand.canonical_url,
                    document_url=cand.document_url,
                    url_type="document" if resource.document_format != "html" else "page",
                    file_format=resource.document_format,
                    is_primary=True,
                    verification_status="unknown",
                    file_hash=cand.content_hash,
                )
            )

        detect_and_record_duplicates(self.db, resource)
        return True
