"""Dedicated adapters for the six initial VTU academic websites."""

from app.sources.base import DiscoveredResourceCandidate
from app.sources.generic import GenericSourceAdapter
from app.crawler.extractor import ExtractedPage


class VTUCircleAdapter(GenericSourceAdapter):
    """WordPress 7.2 behind Cloudflare (no challenge). Uses sitemap_index.xml."""
    name = "vtucircle"

    def get_sitemap_urls(self) -> list[str]:
        return self.config.get("sitemap_urls") or ["https://vtucircle.com/sitemap_index.xml"]

    def should_crawl_page(self, url: str) -> bool:
        if not super().should_crawl_page(url):
            return False
        low = url.lower()
        disallowed = ("/search/", "?s=", "/archive/", "/201/", "/month/", "/goaccess", "/live-stats", "/sgpa", "/cgpa")
        return not any(d in low for d in disallowed)


class VTUSyncAdapter(GenericSourceAdapter):
    """WordPress on Apache with 8 child sitemaps under sitemap_index.xml."""
    name = "vtusync"

    def get_sitemap_urls(self) -> list[str]:
        return self.config.get("sitemap_urls") or ["https://vtusync.in/sitemap_index.xml"]


class VTUGOAdapter(GenericSourceAdapter):
    """Custom SSR app. Explicitly welcomes search bots in robots.txt. Flat sitemap.xml (846 URLs)."""
    name = "vtugo"

    def get_sitemap_urls(self) -> list[str]:
        return self.config.get("sitemap_urls") or ["https://vtugo.in/sitemap.xml"]

    def should_crawl_page(self, url: str) -> bool:
        if not super().should_crawl_page(url):
            return False
        low = url.lower()
        # Focus on academic routes; skip pure calculators/tools
        skip = ("/sgpa", "/cgpa", "/percentage", "/marks-calculator")
        return not any(s in low for s in skip)


class VTUAddaAdapter(GenericSourceAdapter):
    """Next.js SSR app with /subject/<CODE> and /branch/<branch> routes. Uses sitemap-index.xml."""
    name = "vtuadda"

    def get_sitemap_urls(self) -> list[str]:
        return self.config.get("sitemap_urls") or [
            "https://vtuadda.com/sitemap-index.xml",
            "https://vtuadda.com/sitemap.xml",
        ]

    def should_crawl_page(self, url: str) -> bool:
        if not super().should_crawl_page(url):
            return False
        low = url.lower()
        return "/admin/" not in low and "/api/" not in low

    def extract_candidates(
        self,
        page_url: str,
        normalized_page_url: str,
        extracted: ExtractedPage,
        content_hash: str | None = None,
    ) -> list[DiscoveredResourceCandidate]:
        return super().extract_candidates(page_url, normalized_page_url, extracted, content_hash)


class TakeItEasyEngineersAdapter(GenericSourceAdapter):
    """WordPress behind Cloudflare with Yoast sitemap_index.xml and branch list hubs."""
    name = "takeiteasyengineers"

    def get_sitemap_urls(self) -> list[str]:
        return self.config.get("sitemap_urls") or ["https://takeiteasyengineers.com/sitemap_index.xml"]

    def get_seed_urls(self) -> list[str]:
        return [
            "https://takeiteasyengineers.com/",
            "https://takeiteasyengineers.com/cse-ise-list",
            "https://takeiteasyengineers.com/ece-list/",
            "https://takeiteasyengineers.com/mechanical-list/",
            "https://takeiteasyengineers.com/civil-list/",
            "https://takeiteasyengineers.com/eee-list",
        ]


class VTUNotesForAllAdapter(GenericSourceAdapter):
    """Netlify-hosted React SPA. robots.txt sets Crawl-delay: 10 and allows /branch/, /placement-guide/.

    Sitemap endpoint returns HTML SPA fallback (no XML <loc> entries).
    Requires Playwright fallback for full link discovery.
    """
    name = "vtunotesforall"

    def get_sitemap_urls(self) -> list[str]:
        # SPA fallback returns HTML instead of XML; skip sitemap discovery
        return []

    def get_seed_urls(self) -> list[str]:
        return [
            "https://vtunotesforall.in/",
            "https://vtunotesforall.in/branch/",
            "https://vtunotesforall.in/placement-guide/",
        ]

    def should_crawl_page(self, url: str) -> bool:
        if not super().should_crawl_page(url):
            return False
        low = url.lower()
        if "/private/" in low or "/temp/" in low:
            return False
        return True
