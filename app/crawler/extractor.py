"""HTML and academic document link extraction."""

import re
from dataclasses import dataclass, field
from bs4 import BeautifulSoup

from app.crawler.url_utils import (
    detect_document_format,
    is_document_url,
    is_external_document_host,
    is_same_domain,
    normalize_url,
)

SKIP_EXTENSIONS = (
    ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".ico",
    ".css", ".js", ".woff", ".woff2", ".ttf", ".eot", ".mp3", ".mp4",
)


@dataclass
class ExtractedLink:
    url: str
    normalized_url: str
    anchor_text: str
    is_document: bool
    document_format: str
    is_internal: bool


@dataclass
class ExtractedPage:
    title: str | None = None
    canonical_url: str | None = None
    description: str | None = None
    headings: list[str] = field(default_factory=list)
    internal_links: list[ExtractedLink] = field(default_factory=list)
    document_links: list[ExtractedLink] = field(default_factory=list)
    pagination_links: list[str] = field(default_factory=list)
    rss_feeds: list[str] = field(default_factory=list)


def _clean_text(value: str | None, max_len: int = 500) -> str | None:
    if not value:
        return None
    cleaned = re.sub(r"\s+", " ", value).strip()
    return cleaned[:max_len] if cleaned else None


def extract_page(html: str, page_url: str, base_url: str) -> ExtractedPage:
    """Extract factual metadata, internal navigation, pagination, and document links."""
    soup = BeautifulSoup(html, "lxml")
    result = ExtractedPage()

    if soup.title:
        result.title = _clean_text(soup.title.get_text(" "), 500)

    canon = soup.find("link", rel=lambda v: v and "canonical" in v)
    if canon and canon.get("href"):
        norm_canon = normalize_url(canon["href"], base_url=page_url)
        result.canonical_url = norm_canon or None

    meta_desc = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    if meta_desc and meta_desc.get("content"):
        result.description = _clean_text(meta_desc["content"], 600)

    for tag_name in ("h1", "h2"):
        for h in soup.find_all(tag_name)[:8]:
            txt = _clean_text(h.get_text(" "), 200)
            if txt and txt not in result.headings:
                result.headings.append(txt)

    # RSS/Atom feeds
    for alt in soup.find_all("link", rel="alternate"):
        ltype = (alt.get("type") or "").lower()
        if ("rss" in ltype or "atom" in ltype) and alt.get("href"):
            norm = normalize_url(alt["href"], base_url=page_url)
            if norm and norm not in result.rss_feeds:
                result.rss_feeds.append(norm)

    seen_internal: set[str] = set()
    seen_docs: set[str] = set()

    # Collect document links only from main content (exclude site-wide nav/header/footer/sidebar)
    content_root = (
        soup.find("main")
        or soup.find("article")
        or soup.find(attrs={"role": "main"})
        or soup.body
        or soup
    )
    boilerplate_tags = {"nav", "header", "footer", "aside"}

    def _in_boilerplate(tag) -> bool:  # noqa: ANN001
        for parent in tag.parents:
            if parent.name in boilerplate_tags:
                return True
        return False

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue

        norm = normalize_url(href, base_url=page_url)
        if not norm:
            continue

        lower_norm = norm.lower()
        if any(lower_norm.endswith(ext) for ext in SKIP_EXTENSIONS):
            continue

        text = _clean_text(a.get_text(" "), 200) or ""
        is_internal = is_same_domain(norm, base_url)
        fmt = detect_document_format(norm)
        is_doc = is_document_url(norm) or is_external_document_host(norm)

        rel = a.get("rel") or []
        if isinstance(rel, str):
            rel = [rel]
        if is_internal and (
            "next" in [r.lower() for r in rel]
            or re.search(r"/page/\d+|[\?&]page=\d+", lower_norm)
        ):
            if norm not in result.pagination_links:
                result.pagination_links.append(norm)

        link_obj = ExtractedLink(
            url=href if href.startswith("http") else norm,
            normalized_url=norm,
            anchor_text=text,
            is_document=is_doc,
            document_format=fmt,
            is_internal=is_internal,
        )

        if is_doc and norm not in seen_docs:
            # Skip document links located inside global header/nav/footer/sidebar menus
            if _in_boilerplate(a) and content_root is not soup:
                continue
            seen_docs.add(norm)
            result.document_links.append(link_obj)
        elif is_internal and norm not in seen_internal:
            seen_internal.add(norm)
            result.internal_links.append(link_obj)

    return result
