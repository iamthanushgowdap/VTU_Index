"""Base interface for all academic source adapters."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from urllib.parse import urlparse

from app.classifier.patterns import SUBJECT_CODE_BLACKLIST, SUBJECT_CODE_REGEX
from app.crawler.extractor import ExtractedPage
from app.crawler.url_utils import is_same_domain


@dataclass
class DiscoveredResourceCandidate:
    title: str
    original_url: str
    normalized_url: str
    document_url: str | None = None
    description: str | None = None
    headings: list[str] = field(default_factory=list)
    document_format: str = "html"
    canonical_url: str | None = None
    content_hash: str | None = None


class BaseSourceAdapter(ABC):
    """Source-specific plugin defining discovery hints, URL filtering, and extraction rules."""

    name: str = "base"

    def __init__(self, base_url: str, config: dict | None = None) -> None:
        self.base_url = base_url
        self.config = config or {}

    def get_sitemap_urls(self) -> list[str]:
        configured = self.config.get("sitemap_urls")
        if configured:
            return list(configured)
        root = self.base_url.rstrip("/")
        return [f"{root}/sitemap_index.xml", f"{root}/sitemap.xml"]

    def get_seed_urls(self) -> list[str]:
        return [self.base_url]

    def should_crawl_page(self, url: str) -> bool:
        if not is_same_domain(url, self.base_url):
            return False
        path = urlparse(url).path.lower()
        # Filter out obvious non-academic utility paths
        skip_fragments = (
            "/wp-admin", "/wp-login", "/wp-json", "/wp-content/themes",
            "/wp-content/plugins", "/privacy-policy", "/terms-of-service",
            "/terms-and-conditions", "/disclaimer", "/dmca", "/contact",
            "/about", "/login", "/register", "/signup", "/cart", "/checkout",
            "/author/", "/tag/", "/feed", "/comments/", "/trackback/",
        )
        return not any(frag in path for frag in skip_fragments)

    def is_academic_resource_page(self, url: str, extracted: ExtractedPage) -> bool:
        """Determine whether a crawled page represents an indexable academic resource."""
        if not extracted.title:
            return False
        if extracted.document_links:
            return True
        combined = f"{url} {extracted.title}".lower()
        # Accept any page whose URL or title contains a valid VTU subject code (e.g., BIS714C, BAI701, BEC755C)
        for m in SUBJECT_CODE_REGEX.finditer(f"{url} {extracted.title}"):
            tok = m.group(1).upper()
            if tok not in SUBJECT_CODE_BLACKLIST and sum(ch.isdigit() for ch in tok) >= 2:
                return True
        keywords = (
            "notes", "paper", "question", "syllabus", "lab", "manual",
            "program", "scheme", "semester", "sem", "module", "pdf",
            "circular", "notification", "project", "textbook", "guide",
            "subject", "model", "pyq", "bank", "cycle", "placement",
        )
        return any(k in combined for k in keywords)

    @abstractmethod
    def extract_candidates(
        self,
        page_url: str,
        normalized_page_url: str,
        extracted: ExtractedPage,
        content_hash: str | None = None,
    ) -> list[DiscoveredResourceCandidate]:
        """Convert an extracted page into zero or more academic resource candidates."""
