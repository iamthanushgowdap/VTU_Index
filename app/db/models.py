import uuid
from datetime import datetime
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin, utcnow


def _gen_id() -> str:
    return str(uuid.uuid4())


# 1. Sources
class Source(Base, TimestampMixin):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    base_url: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False, default="vtu_resource_site")
    adapter_name: Mapped[str] = mapped_column(String(100), nullable=False, default="generic")
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="active", index=True
    )  # active | disabled | restricted | degraded | unverified
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    reliability_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.7)

    last_successful_scan: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_attempted_scan: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    total_discovered_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_discovered_resources: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_indexed_resources: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_url_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    error_history: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    config_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    policy: Mapped["SourcePolicy | None"] = relationship(
        back_populates="source", uselist=False, cascade="all, delete-orphan"
    )
    pages: Mapped[list["DiscoveredPage"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    crawl_jobs: Mapped[list["CrawlJob"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )


# 2. Source Policies
class SourcePolicy(Base, TimestampMixin):
    __tablename__ = "source_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("sources.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    crawling_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    respect_robots_txt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    allowed_discovery_methods: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    allowed_paths: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    disallowed_paths: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    crawl_frequency_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    rate_limit_delay_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=2.0)
    max_pages_per_crawl: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    max_depth: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    requires_js_rendering: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    robots_txt_snapshot: Mapped[str | None] = mapped_column(Text)
    terms_notes: Mapped[str | None] = mapped_column(Text)
    restrictions_summary: Mapped[str | None] = mapped_column(Text)
    last_policy_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    source: Mapped[Source] = relationship(back_populates="policy")


# 3. Discovered Pages
class DiscoveredPage(Base, TimestampMixin):
    __tablename__ = "discovered_pages"
    __table_args__ = (
        UniqueConstraint("source_id", "normalized_url", name="uq_discovered_page_source_url"),
        Index("ix_discovered_pages_status", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    normalized_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    canonical_url: Mapped[str | None] = mapped_column(String(2048))
    page_title: Mapped[str | None] = mapped_column(String(500))
    content_type: Mapped[str | None] = mapped_column(String(120))
    http_status: Mapped[int | None] = mapped_column(Integer)
    content_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    etag: Mapped[str | None] = mapped_column(String(255))
    last_modified_header: Mapped[str | None] = mapped_column(String(255))
    depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discovery_method: Mapped[str] = mapped_column(String(50), nullable=False, default="internal_link")
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="pending"
    )  # pending | crawled | skipped | failed | disallowed
    error_message: Mapped[str | None] = mapped_column(Text)
    first_discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_crawled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    source: Mapped[Source] = relationship(back_populates="pages")


# 4. Branches
class Branch(Base, TimestampMixin):
    __tablename__ = "branches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    department: Mapped[str | None] = mapped_column(String(200))
    aliases: Mapped[list] = mapped_column(JSON, nullable=False, default=list)


# 5. Semesters
class Semester(Base, TimestampMixin):
    __tablename__ = "semesters"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(50), nullable=False)
    cycle: Mapped[str | None] = mapped_column(String(30))  # P-Cycle | C-Cycle | branch


# 6. Schemes
class Scheme(Base, TimestampMixin):
    __tablename__ = "schemes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    year: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    description: Mapped[str | None] = mapped_column(Text)


# 7. Subjects
class Subject(Base, TimestampMixin):
    __tablename__ = "subjects"
    __table_args__ = (
        Index("ix_subjects_code_lower", "code"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    code: Mapped[str | None] = mapped_column(String(40), unique=True, nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    branch_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("branches.id"))
    semester_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("semesters.id"))
    scheme_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("schemes.id"))
    aliases: Mapped[list] = mapped_column(JSON, nullable=False, default=list)


# 8. Resource Categories
class ResourceCategory(Base, TimestampMixin):
    __tablename__ = "resource_categories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    parent_slug: Mapped[str | None] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(Text)


# 9. Academic Resources
class AcademicResource(Base, TimestampMixin):
    __tablename__ = "academic_resources"
    __table_args__ = (
        Index("ix_resources_subject_code", "subject_code"),
        Index("ix_resources_branch_sem_scheme", "branch_code", "semester_number", "scheme_year"),
        Index("ix_resources_category_status", "category_slug", "verification_status"),
        Index("ix_resources_source_id", "primary_source_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)

    university: Mapped[str] = mapped_column(String(100), nullable=False, default="VTU")
    scheme_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("schemes.id"))
    scheme_year: Mapped[str | None] = mapped_column(String(20))
    branch_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("branches.id"))
    branch_code: Mapped[str | None] = mapped_column(String(30))
    department: Mapped[str | None] = mapped_column(String(200))
    semester_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("semesters.id"))
    semester_number: Mapped[int | None] = mapped_column(Integer)
    subject_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("subjects.id"))
    subject_name: Mapped[str | None] = mapped_column(String(300))
    subject_code: Mapped[str | None] = mapped_column(String(40))
    category_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("resource_categories.id"))
    category_slug: Mapped[str] = mapped_column(
        String(80), nullable=False, default="other_academic_resources"
    )

    academic_year: Mapped[str | None] = mapped_column(String(20))
    exam_month: Mapped[str | None] = mapped_column(String(30))
    exam_year: Mapped[str | None] = mapped_column(String(10))
    document_format: Mapped[str] = mapped_column(String(30), nullable=False, default="html")

    primary_source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    primary_source_name: Mapped[str] = mapped_column(String(200), nullable=False)
    primary_source_url: Mapped[str] = mapped_column(String(500), nullable=False)
    original_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    normalized_url: Mapped[str] = mapped_column(String(2048), nullable=False, index=True)
    document_url: Mapped[str | None] = mapped_column(String(2048))

    content_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    metadata_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    field_confidence: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    verification_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="unknown"
    )  # working | redirected | temporarily_unavailable | broken | access_restricted | unknown
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    # Precomputed searchable text (also indexed via GIN tsvector in PostgreSQL migrations)
    search_text: Mapped[str] = mapped_column(Text, nullable=False, default="")

    # Future ad-readiness metadata (never affects organic ranking)
    ad_placement_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ad_page_category: Mapped[str | None] = mapped_column(String(80))

    urls: Mapped[list["ResourceURL"]] = relationship(
        back_populates="resource", cascade="all, delete-orphan"
    )
    verifications: Mapped[list["ResourceVerificationHistory"]] = relationship(
        back_populates="resource", cascade="all, delete-orphan"
    )


# 10. Resource URLs (supports multi-source mirrors & alternative links)
class ResourceURL(Base, TimestampMixin):
    __tablename__ = "resource_urls"
    __table_args__ = (
        UniqueConstraint("normalized_url", name="uq_resource_urls_normalized"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    resource_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("academic_resources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    normalized_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    canonical_url: Mapped[str | None] = mapped_column(String(2048))
    document_url: Mapped[str | None] = mapped_column(String(2048))
    url_type: Mapped[str] = mapped_column(String(40), nullable=False, default="page")  # page | document
    file_format: Mapped[str] = mapped_column(String(30), nullable=False, default="html")
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verification_status: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    http_status: Mapped[int | None] = mapped_column(Integer)
    final_url: Mapped[str | None] = mapped_column(String(2048))
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    file_hash: Mapped[str | None] = mapped_column(String(64), index=True)

    resource: Mapped[AcademicResource] = relationship(back_populates="urls")


# 11. Search Queries
class SearchQuery(Base):
    __tablename__ = "search_queries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    raw_query: Mapped[str] = mapped_column(String(1000), nullable=False)
    normalized_query: Mapped[str] = mapped_column(String(1000), nullable=False, index=True)
    parsed_params: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    ai_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ai_provider: Mapped[str | None] = mapped_column(String(60))
    result_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    search_context: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )


# 12. Search Analytics
class SearchAnalytics(Base):
    __tablename__ = "search_analytics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    query_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("search_queries.id"))
    event_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # search | zero_results | resource_click | ad_impression | ad_click
    resource_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("academic_resources.id"))
    source_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("sources.id"))
    ad_placement_id: Mapped[str | None] = mapped_column(String(100))
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )


# 13. Crawl Jobs
class CrawlJob(Base, TimestampMixin):
    __tablename__ = "crawl_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="discovery"
    )  # discovery | incremental | verify | reindex
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="queued", index=True
    )  # queued | running | completed | partial | failed | cancelled
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pages_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pages_crawled: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    resources_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    resources_indexed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    checkpoint: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    error_summary: Mapped[str | None] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    source: Mapped[Source] = relationship(back_populates="crawl_jobs")
    logs: Mapped[list["CrawlLog"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


# 14. Crawl Logs
class CrawlLog(Base):
    __tablename__ = "crawl_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("crawl_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    level: Mapped[str] = mapped_column(String(20), nullable=False, default="INFO")
    url: Mapped[str | None] = mapped_column(String(2048))
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    job: Mapped[CrawlJob] = relationship(back_populates="logs")


# 15. Duplicate Records
class DuplicateRecord(Base, TimestampMixin):
    __tablename__ = "duplicate_records"
    __table_args__ = (
        UniqueConstraint("primary_resource_id", "duplicate_resource_id", name="uq_duplicate_pair"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    primary_resource_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("academic_resources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    duplicate_resource_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("academic_resources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    duplicate_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # exact_duplicate | same_document_diff_source | different_edition | similar_title_different_doc
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    match_reasons: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    auto_merged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reviewed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


# 16. Resource Verification History
class ResourceVerificationHistory(Base):
    __tablename__ = "resource_verification_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_gen_id)
    resource_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("academic_resources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    checked_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    http_method: Mapped[str] = mapped_column(String(10), nullable=False, default="HEAD")
    http_status: Mapped[int | None] = mapped_column(Integer)
    final_url: Mapped[str | None] = mapped_column(String(2048))
    content_type: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    response_time_ms: Mapped[float | None] = mapped_column(Float)
    error_message: Mapped[str | None] = mapped_column(Text)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    resource: Mapped[AcademicResource] = relationship(back_populates="verifications")
