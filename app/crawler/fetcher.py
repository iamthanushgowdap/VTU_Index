"""Async HTTPX fetcher with per-domain delays, retries, and optional Playwright fallback."""

import asyncio
import hashlib
import logging
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

logger = logging.getLogger(__name__)


@dataclass
class FetchResult:
    url: str
    final_url: str
    status_code: int | None
    content_type: str
    text: str
    content_hash: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    not_modified: bool = False
    error: str | None = None
    used_playwright: bool = False


class PoliteFetcher:
    """Asynchronous HTTP fetcher respecting per-domain rate limits and conditional requests."""

    def __init__(
        self,
        user_agent: str,
        timeout_seconds: float = 20.0,
        max_retries: int = 3,
        default_delay_seconds: float = 1.5,
        enable_playwright: bool = False,
    ) -> None:
        self.user_agent = user_agent
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.default_delay_seconds = default_delay_seconds
        self.enable_playwright = enable_playwright
        self._last_request_at: dict[str, float] = {}
        self._domain_locks: dict[str, asyncio.Lock] = {}

    async def _throttle(self, url: str, delay_seconds: float | None = None) -> None:
        domain = urlparse(url).netloc.lower()
        lock = self._domain_locks.setdefault(domain, asyncio.Lock())
        delay = delay_seconds if delay_seconds is not None else self.default_delay_seconds
        async with lock:
            last = self._last_request_at.get(domain, 0.0)
            wait = delay - (time.monotonic() - last)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request_at[domain] = time.monotonic()

    async def fetch(
        self,
        url: str,
        client: httpx.AsyncClient | None = None,
        delay_seconds: float | None = None,
        etag: str | None = None,
        last_modified: str | None = None,
        use_playwright: bool = False,
    ) -> FetchResult:
        if use_playwright and self.enable_playwright:
            return await self._fetch_with_playwright(url)

        headers = {"User-Agent": self.user_agent, "Accept": "text/html,application/xml,text/plain,*/*"}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified

        owns_client = client is None
        if owns_client:
            client = httpx.AsyncClient(timeout=self.timeout_seconds, follow_redirects=True)

        try:
            last_error = None
            for attempt in range(1, self.max_retries + 1):
                await self._throttle(url, delay_seconds=delay_seconds)
                try:
                    resp = await client.get(url, headers=headers, follow_redirects=True)
                    if resp.status_code == 304:
                        return FetchResult(
                            url=url,
                            final_url=str(resp.url),
                            status_code=304,
                            content_type=resp.headers.get("content-type", ""),
                            text="",
                            etag=resp.headers.get("etag"),
                            last_modified=resp.headers.get("last-modified"),
                            not_modified=True,
                        )
                    content_type = resp.headers.get("content-type", "")
                    text = resp.text if "text" in content_type.lower() or "xml" in content_type.lower() or "json" in content_type.lower() or "html" in content_type.lower() else ""
                    chash = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest() if text else None
                    return FetchResult(
                        url=url,
                        final_url=str(resp.url),
                        status_code=resp.status_code,
                        content_type=content_type,
                        text=text,
                        content_hash=chash,
                        etag=resp.headers.get("etag"),
                        last_modified=resp.headers.get("last-modified"),
                    )
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    last_error = f"{type(exc).__name__}: {exc}"
                    if attempt < self.max_retries:
                        await asyncio.sleep(min(2.0 ** attempt, 8.0))
            return FetchResult(
                url=url,
                final_url=url,
                status_code=None,
                content_type="",
                text="",
                error=last_error or "Unknown fetch error",
            )
        finally:
            if owns_client:
                await client.aclose()

    async def _fetch_with_playwright(self, url: str) -> FetchResult:
        """Optional Playwright fallback for JavaScript-rendered pages."""
        try:
            from playwright.async_api import async_playwright  # type: ignore
        except ImportError:
            return FetchResult(
                url=url,
                final_url=url,
                status_code=None,
                content_type="",
                text="",
                error="Playwright is not installed. Install playwright to render JS-heavy pages.",
                used_playwright=False,
            )

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                try:
                    page = await browser.new_page(user_agent=self.user_agent)
                    resp = await page.goto(url, wait_until="networkidle", timeout=int(self.timeout_seconds * 1000))
                    html = await page.content()
                    status_code = resp.status if resp else None
                    chash = hashlib.sha256(html.encode("utf-8", errors="ignore")).hexdigest()
                    return FetchResult(
                        url=url,
                        final_url=page.url,
                        status_code=status_code,
                        content_type="text/html",
                        text=html,
                        content_hash=chash,
                        used_playwright=True,
                    )
                finally:
                    await browser.close()
        except Exception as exc:
            return FetchResult(
                url=url,
                final_url=url,
                status_code=None,
                content_type="",
                text="",
                error=f"PlaywrightError: {exc}",
                used_playwright=True,
            )
