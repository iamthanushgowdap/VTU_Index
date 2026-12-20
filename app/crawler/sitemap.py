"""Sitemap and sitemap index XML parser."""

import xml.etree.ElementTree as ET
from dataclasses import dataclass


@dataclass
class SitemapEntry:
    loc: str
    lastmod: str | None = None


def parse_sitemap_xml(xml_text: str) -> tuple[list[str], list[SitemapEntry]]:
    """Parse sitemap or sitemap index XML.

    Returns:
        (child_sitemap_urls, page_entries)
    """
    child_sitemaps: list[str] = []
    entries: list[SitemapEntry] = []

    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError:
        return child_sitemaps, entries

    tag = root.tag.split("}")[-1].lower()

    if tag == "sitemapindex":
        for node in root:
            if node.tag.split("}")[-1].lower() != "sitemap":
                continue
            loc = None
            for child in node:
                if child.tag.split("}")[-1].lower() == "loc" and child.text:
                    loc = child.text.strip()
            if loc:
                child_sitemaps.append(loc)
    elif tag == "urlset":
        for node in root:
            if node.tag.split("}")[-1].lower() != "url":
                continue
            loc = None
            lastmod = None
            for child in node:
                ctag = child.tag.split("}")[-1].lower()
                if ctag == "loc" and child.text:
                    loc = child.text.strip()
                elif ctag == "lastmod" and child.text:
                    lastmod = child.text.strip()
            if loc:
                entries.append(SitemapEntry(loc=loc, lastmod=lastmod))

    return child_sitemaps, entries
