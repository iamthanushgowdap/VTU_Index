"""Respectful live investigation script for the six initial VTU source websites.

Checks:
- robots.txt availability and directives
- sitemap.xml / sitemap_index.xml availability
- homepage HTTP status, headers, title, canonical URL, framework hints
- visible academic navigation categories, PDF links, external doc hosts (e.g., Google Drive)
- pagination hints & RSS/Atom feed links

Does NOT bypass CAPTCHAs, logins, or anti-bot protections.
"""

import asyncio
import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

SOURCES = [
    ("vtucircle", "VTU Circle", "https://vtucircle.com/"),
    ("vtusync", "VTU Sync", "https://vtusync.in/"),
    ("vtugo", "VTU GO", "https://vtugo.in/"),
    ("vtuadda", "VTU Adda", "https://vtuadda.com/"),
    ("takeiteasyengineers", "Take It Easy Engineers", "https://takeiteasyengineers.com/"),
    ("vtunotesforall", "VTU Notes For All", "https://vtunotesforall.in/"),
]

USER_AGENT = "VTUAcademicSearchBot/0.1 (educational metadata indexing; respects robots.txt)"


async def fetch_text(client: httpx.AsyncClient, url: str) -> dict:
    try:
        r = await client.get(url, follow_redirects=True)
        return {
            "url": url,
            "final_url": str(r.url),
            "status": r.status_code,
            "content_type": r.headers.get("content-type", ""),
            "server": r.headers.get("server", ""),
            "text": r.text if r.status_code < 400 else r.text[:2000],
            "error": None,
        }
    except Exception as exc:
        return {
            "url": url,
            "final_url": None,
            "status": None,
            "content_type": "",
            "server": "",
            "text": "",
            "error": f"{type(exc).__name__}: {exc}",
        }


def analyze_homepage(base_url: str, html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else None
    canonical = None
    canon_tag = soup.find("link", rel=lambda v: v and "canonical" in v)
    if canon_tag and canon_tag.get("href"):
        canonical = canon_tag["href"]

    feeds = []
    for link in soup.find_all("link", rel="alternate"):
        ltype = (link.get("type") or "").lower()
        if "rss" in ltype or "atom" in ltype or "xml" in ltype:
            feeds.append({"type": ltype, "href": urljoin(base_url, link.get("href", ""))})

    generator = None
    gen_tag = soup.find("meta", attrs={"name": re.compile(r"generator", re.I)})
    if gen_tag:
        generator = gen_tag.get("content")

    # Links analysis
    domain = urlparse(base_url).netloc.lower()
    internal_links = set()
    external_doc_hosts = set()
    pdf_links = []
    academic_keywords = (
        "note", "paper", "qp", "question", "syllabus", "lab", "scheme",
        "sem", "cse", "ise", "ece", "eee", "mech", "civil", "2022", "2021",
        "2018", "2025", "circular", "result", "model", "project", "textbook",
    )
    academic_links = []

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        full = urljoin(base_url, href)
        parsed = urlparse(full)
        host = parsed.netloc.lower()
        text = a.get_text(" ", strip=True)

        if host == domain or host.endswith("." + domain):
            internal_links.add(full)
            if any(k in full.lower() or k in text.lower() for k in academic_keywords):
                if len(academic_links) < 25:
                    academic_links.append({"text": text[:80], "url": full})
        else:
            if any(h in host for h in ("drive.google.com", "docs.google.com", "dropbox.com", "mega.nz", "mediafire.com", "github.com")):
                external_doc_hosts.add(host)

        if ".pdf" in full.lower() or "drive.google.com" in full.lower():
            if len(pdf_links) < 10:
                pdf_links.append(full)

    html_lower = html.lower()
    is_wp = "wp-content" in html_lower or "wp-includes" in html_lower or (generator and "wordpress" in generator.lower())
    is_nextjs = "__next_data__" in html_lower or "/_next/" in html_lower
    is_react_spa = ('id="root"' in html_lower or "id='root'" in html_lower) and len(internal_links) < 5
    has_wp_json = "/wp-json/" in html_lower
    has_cf_challenge = any(m in html_lower for m in ("cf-browser-verification", "just a moment...", "challenge-platform"))

    return {
        "title": title,
        "canonical": canonical,
        "generator": generator,
        "feeds": feeds[:5],
        "is_wordpress": bool(is_wp),
        "is_nextjs": bool(is_nextjs),
        "likely_spa_js_required": bool(is_react_spa or is_nextjs and len(internal_links) < 3),
        "has_wp_json_hint": bool(has_wp_json),
        "anti_bot_challenge_detected": bool(has_cf_challenge),
        "internal_link_count": len(internal_links),
        "sample_academic_links": academic_links[:15],
        "external_doc_hosts": sorted(external_doc_hosts),
        "sample_pdf_or_drive_links": pdf_links[:10],
        "script_count": len(soup.find_all("script")),
    }


def parse_sitemap_urls_from_robots(robots_text: str) -> list[str]:
    sitemaps = []
    for line in robots_text.splitlines():
        if line.lower().startswith("sitemap:"):
            sitemaps.append(line.split(":", 1)[1].strip())
    return sitemaps


async def investigate_one(client: httpx.AsyncClient, slug: str, name: str, base_url: str) -> dict:
    robots_url = urljoin(base_url, "/robots.txt")
    robots = await fetch_text(client, robots_url)
    sitemap_candidates = parse_sitemap_urls_from_robots(robots["text"]) if robots["status"] == 200 else []
    for default_sm in ("/sitemap_index.xml", "/sitemap.xml"):
        cand = urljoin(base_url, default_sm)
        if cand not in sitemap_candidates:
            sitemap_candidates.append(cand)

    sitemaps_checked = []
    for sm_url in sitemap_candidates[:4]:
        sm = await fetch_text(client, sm_url)
        loc_count = len(re.findall(r"<loc>", sm["text"], re.I)) if sm["status"] == 200 else 0
        sitemaps_checked.append({
            "url": sm_url,
            "status": sm["status"],
            "content_type": sm["content_type"],
            "loc_count_in_file": loc_count,
            "error": sm["error"],
        })

    homepage = await fetch_text(client, base_url)
    home_analysis = {}
    if homepage["text"] and "html" in homepage["content_type"].lower():
        home_analysis = analyze_homepage(homepage["final_url"] or base_url, homepage["text"])

    return {
        "slug": slug,
        "name": name,
        "base_url": base_url,
        "robots": {
            "url": robots_url,
            "status": robots["status"],
            "content": robots["text"][:2000] if robots["status"] == 200 else "",
            "error": robots["error"],
        },
        "sitemaps": sitemaps_checked,
        "homepage": {
            "final_url": homepage["final_url"],
            "status": homepage["status"],
            "content_type": homepage["content_type"],
            "server": homepage["server"],
            "error": homepage["error"],
            "analysis": home_analysis,
        },
    }


async def main() -> None:
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xml,text/plain,*/*"}
    async with httpx.AsyncClient(headers=headers, timeout=15.0, verify=True) as client:
        results = []
        for slug, name, base_url in SOURCES:
            print(f"Investigating {name} ({base_url})...")
            res = await investigate_one(client, slug, name, base_url)
            results.append(res)

    out_path = Path("config/source_investigation_raw.json")
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved raw investigation results to {out_path}")

    for r in results:
        hp = r["homepage"]
        a = hp.get("analysis", {})
        sm_ok = [s for s in r["sitemaps"] if s["status"] == 200 and s["loc_count_in_file"] > 0]
        print(
            f"- {r['name']}: home={hp['status'] or hp['error']} | "
            f"robots={r['robots']['status'] or r['robots']['error']} | "
            f"sitemaps_ok={len(sm_ok)} | wp={a.get('is_wordpress')} | "
            f"nextjs={a.get('is_nextjs')} | challenge={a.get('anti_bot_challenge_detected')} | "
            f"links={a.get('internal_link_count')} | ext_hosts={a.get('external_doc_hosts')}"
        )


if __name__ == "__main__":
    asyncio.run(main())
