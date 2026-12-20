"""URL normalization, canonicalization, domain checks, and format detection."""

from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "mc_cid", "mc_eid", "ref", "source",
}

DOCUMENT_EXTENSIONS = {
    ".pdf": "pdf",
    ".doc": "doc",
    ".docx": "docx",
    ".ppt": "ppt",
    ".pptx": "pptx",
    ".xls": "xls",
    ".xlsx": "xlsx",
    ".zip": "zip",
    ".txt": "txt",
    ".ipynb": "ipynb",
}

EXTERNAL_DOC_HOSTS = (
    "drive.google.com",
    "docs.google.com",
    "dropbox.com",
    "mediafire.com",
    "mega.nz",
    "github.com",
    "raw.githubusercontent.com",
)


def normalize_url(url: str, base_url: str | None = None) -> str:
    """Normalize a URL for deduplication and consistent storage."""
    raw = url.strip()
    if base_url:
        raw = urljoin(base_url, raw)

    parsed = urlparse(raw)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return ""

    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    if (scheme == "http" and netloc.endswith(":80")) or (scheme == "https" and netloc.endswith(":443")):
        netloc = netloc.rsplit(":", 1)[0]

    path = parsed.path or "/"
    while "//" in path:
        path = path.replace("//", "/")
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]

    # Drop tracking query parameters and sort remaining deterministically
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_PARAMS
    ]
    query_pairs.sort()
    query = urlencode(query_pairs)

    return urlunparse((scheme, netloc, path, "", query, ""))


def get_domain(url: str) -> str:
    netloc = urlparse(url).netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    return netloc.split(":")[0]


def is_same_domain(url: str, base_url: str, allow_subdomains: bool = True) -> bool:
    d = get_domain(url)
    b = get_domain(base_url)
    if not d or not b:
        return False
    if d == b:
        return True
    return allow_subdomains and d.endswith("." + b)


def is_external_document_host(url: str) -> bool:
    d = get_domain(url)
    return any(d == host or d.endswith("." + host) for host in EXTERNAL_DOC_HOSTS)


def detect_document_format(url: str, content_type: str | None = None) -> str:
    """Detect resource document format from URL path or Content-Type header."""
    parsed = urlparse(url)
    suffix = Path(parsed.path.lower()).suffix
    if suffix in DOCUMENT_EXTENSIONS:
        return DOCUMENT_EXTENSIONS[suffix]

    host = get_domain(url)
    if "drive.google.com" in host or "docs.google.com" in host:
        return "gdrive"

    if content_type:
        ct = content_type.lower().split(";")[0].strip()
        if "pdf" in ct:
            return "pdf"
        if "wordprocessingml" in ct:
            return "docx"
        if "msword" in ct:
            return "doc"
        if "presentationml" in ct:
            return "pptx"
        if "ms-powerpoint" in ct:
            return "ppt"
        if "spreadsheetml" in ct:
            return "xlsx"
        if "ms-excel" in ct:
            return "xls"
        if "html" in ct:
            return "html"
    return "html"


def is_document_url(url: str) -> bool:
    fmt = detect_document_format(url)
    return fmt != "html"
