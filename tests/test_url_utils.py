from app.crawler.url_utils import (
    detect_document_format,
    is_same_domain,
    normalize_url,
)
from app.crawler.sitemap import parse_sitemap_xml
from app.crawler.extractor import extract_page


def test_normalize_url_strips_tracking_and_trailing_slash():
    url = "HTTPS://www.vtucircle.com/ise-6th-sem/?utm_source=test&b=2&a=1#frag"
    assert normalize_url(url) == "https://vtucircle.com/ise-6th-sem?a=1&b=2"


def test_normalize_url_rejects_non_http():
    assert normalize_url("javascript:void(0)") == ""
    assert normalize_url("mailto:test@example.com") == ""


def test_same_domain_and_subdomain():
    assert is_same_domain("https://notes.vtugo.in/cse", "https://vtugo.in/")
    assert not is_same_domain("https://evil.com/vtugo.in", "https://vtugo.in/")


def test_detect_document_format():
    assert detect_document_format("https://example.com/file.PDF") == "pdf"
    assert detect_document_format("https://drive.google.com/file/d/123/view") == "gdrive"
    assert detect_document_format("https://example.com/doc", "application/pdf") == "pdf"
    assert detect_document_format("https://example.com/page", "text/html; charset=utf-8") == "html"


def test_parse_sitemap_index_and_urlset():
    idx_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <sitemap><loc>https://example.com/post-sitemap.xml</loc></sitemap>
    </sitemapindex>"""
    children, entries = parse_sitemap_xml(idx_xml)
    assert children == ["https://example.com/post-sitemap.xml"]
    assert entries == []

    url_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://example.com/bis701</loc><lastmod>2026-01-01</lastmod></url>
    </urlset>"""
    children, entries = parse_sitemap_xml(url_xml)
    assert children == []
    assert len(entries) == 1 and entries[0].loc == "https://example.com/bis701"


def test_extract_page_links_and_canonical():
    html = """
    <html>
      <head>
        <title>BIS701 Notes - VTU</title>
        <link rel="canonical" href="https://vtugo.in/notes/bis701/" />
        <meta name="description" content="Complete BIS701 notes." />
      </head>
      <body>
        <h1>BIS701 Notes</h1>
        <a href="/notes/page/2">Next</a>
        <a href="https://drive.google.com/file/d/abc/view">Module 1 PDF</a>
      </body>
    </html>
    """
    ext = extract_page(html, "https://vtugo.in/notes/bis701", "https://vtugo.in/")
    assert ext.title == "BIS701 Notes - VTU"
    assert ext.canonical_url == "https://vtugo.in/notes/bis701"
    assert len(ext.document_links) == 1
    assert ext.document_links[0].document_format == "gdrive"
    assert len(ext.pagination_links) == 1
