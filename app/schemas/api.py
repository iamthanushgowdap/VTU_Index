"""Pydantic request/response schemas for the VTU Academic Search API."""

from datetime import datetime
from pydantic import BaseModel, Field


class SourcePolicyOut(BaseModel):
    crawling_allowed: bool
    respect_robots_txt: bool
    allowed_discovery_methods: list[str]
    disallowed_paths: list[str]
    crawl_frequency_hours: int
    rate_limit_delay_seconds: float
    max_pages_per_crawl: int
    max_depth: int
    requires_js_rendering: bool
    terms_notes: str | None = None
    restrictions_summary: str | None = None


class SourceOut(BaseModel):
    id: str
    slug: str
    name: str
    base_url: str
    category: str
    adapter_name: str
    status: str
    enabled: bool
    reliability_score: float
    last_successful_scan: datetime | None = None
    last_attempted_scan: datetime | None = None
    total_discovered_pages: int
    total_discovered_resources: int
    total_indexed_resources: int
    failed_url_count: int
    policy: SourcePolicyOut | None = None


class SourceCreateIn(BaseModel):
    slug: str = Field(..., min_length=2, max_length=100)
    name: str = Field(..., min_length=2, max_length=200)
    base_url: str = Field(..., min_length=8, max_length=500)
    category: str = "vtu_resource_site"
    adapter_name: str = "generic"
    enabled: bool = True
    reliability_score: float = Field(default=0.75, ge=0.0, le=1.0)
    crawling_allowed: bool = False
    allowed_discovery_methods: list[str] = Field(default_factory=lambda: ["sitemap", "internal_link"])
    rate_limit_delay_seconds: float = Field(default=2.0, ge=0.5, le=60.0)


class SourceUpdateIn(BaseModel):
    name: str | None = None
    enabled: bool | None = None
    status: str | None = None
    reliability_score: float | None = Field(default=None, ge=0.0, le=1.0)
    crawling_allowed: bool | None = None
    rate_limit_delay_seconds: float | None = Field(default=None, ge=0.5, le=60.0)
    max_pages_per_crawl: int | None = Field(default=None, ge=1, le=5000)


class ResourceUpdateIn(BaseModel):
    title: str | None = None
    subject_name: str | None = None
    subject_code: str | None = None
    branch_code: str | None = None
    semester_number: int | None = Field(default=None, ge=1, le=8)
    scheme_year: str | None = None
    category_slug: str | None = None
    description: str | None = None


class CrawlTriggerIn(BaseModel):
    max_pages: int = Field(default=10, ge=1, le=500)
    force_refresh: bool = False
