"""Async HTTP HEAD/GET URL verifier with redirect detection and history tracking.

Never downloads complete PDFs just to verify availability.
Statuses: working | redirected | temporarily_unavailable | broken | access_restricted | unknown
"""

import time
from dataclasses import dataclass
import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import utcnow
from app.db.models import AcademicResource, ResourceURL, ResourceVerificationHistory


@dataclass
class VerificationOutcome:
    url: str
    method: str
    http_status: int | None
    final_url: str | None
    content_type: str | None
    status: str
    response_time_ms: float | None
    error_message: str | None = None


def classify_http_status(status_code: int | None, redirected: bool) -> str:
    if status_code is None:
        return "unknown"
    if status_code in (401, 403):
        return "access_restricted"
    if status_code in (404, 410):
        return "broken"
    if status_code == 429 or 500 <= status_code <= 599:
        return "temporarily_unavailable"
    if 200 <= status_code < 400:
        return "redirected" if redirected else "working"
    return "broken"


class URLVerifier:
    """Checks resource URL availability via lightweight HEAD (with streamed GET fallback)."""

    def __init__(self, timeout_seconds: float = 12.0) -> None:
        self.timeout_seconds = timeout_seconds
        self.user_agent = get_settings().CRAWLER_USER_AGENT

    async def check_url(self, url: str, client: httpx.AsyncClient | None = None) -> VerificationOutcome:
        headers = {"User-Agent": self.user_agent}
        owns = client is None
        if owns:
            client = httpx.AsyncClient(timeout=self.timeout_seconds, follow_redirects=True)

        t0 = time.perf_counter()
        try:
            method = "HEAD"
            try:
                resp = await client.head(url, headers=headers, follow_redirects=True)
                # Some servers reject HEAD with 405/403/501; fall back to header-only streamed GET
                if resp.status_code in (403, 405, 501):
                    method = "GET"
                    async with client.stream("GET", url, headers=headers, follow_redirects=True) as get_resp:
                        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                        redirected = str(get_resp.url).rstrip("/") != url.rstrip("/")
                        st = classify_http_status(get_resp.status_code, redirected)
                        return VerificationOutcome(
                            url=url,
                            method=method,
                            http_status=get_resp.status_code,
                            final_url=str(get_resp.url),
                            content_type=get_resp.headers.get("content-type"),
                            status=st,
                            response_time_ms=elapsed,
                        )
                elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                redirected = str(resp.url).rstrip("/") != url.rstrip("/")
                st = classify_http_status(resp.status_code, redirected)
                return VerificationOutcome(
                    url=url,
                    method=method,
                    http_status=resp.status_code,
                    final_url=str(resp.url),
                    content_type=resp.headers.get("content-type"),
                    status=st,
                    response_time_ms=elapsed,
                )
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                return VerificationOutcome(
                    url=url,
                    method=method,
                    http_status=None,
                    final_url=None,
                    content_type=None,
                    status="temporarily_unavailable",
                    response_time_ms=elapsed,
                    error_message=f"{type(exc).__name__}: {exc}",
                )
        finally:
            if owns:
                await client.aclose()

    async def verify_resource(self, db: Session, resource: AcademicResource) -> VerificationOutcome:
        target = resource.document_url or resource.original_url
        outcome = await self.check_url(target)
        now = utcnow()

        resource.verification_status = outcome.status
        resource.last_verified_at = now

        db.add(
            ResourceVerificationHistory(
                resource_id=resource.id,
                checked_url=target,
                http_method=outcome.method,
                http_status=outcome.http_status,
                final_url=outcome.final_url,
                content_type=outcome.content_type,
                status=outcome.status,
                response_time_ms=outcome.response_time_ms,
                error_message=outcome.error_message,
                checked_at=now,
            )
        )

        # Keep primary ResourceURL in sync
        r_url = db.query(ResourceURL).filter_by(resource_id=resource.id, is_primary=True).first()
        if r_url:
            r_url.verification_status = outcome.status
            r_url.http_status = outcome.http_status
            r_url.final_url = outcome.final_url
            r_url.last_verified_at = now

        db.commit()
        return outcome

    async def verify_batch(self, db: Session, limit: int = 50) -> dict:
        resources = (
            db.query(AcademicResource)
            .order_by(AcademicResource.last_verified_at.asc().nullsfirst())
            .limit(limit)
            .all()
        )
        counts: dict[str, int] = {}
        async with httpx.AsyncClient(timeout=self.timeout_seconds, follow_redirects=True) as client:
            for res in resources:
                target = res.document_url or res.original_url
                outcome = await self.check_url(target, client=client)
                now = utcnow()
                res.verification_status = outcome.status
                res.last_verified_at = now
                counts[outcome.status] = counts.get(outcome.status, 0) + 1
                db.add(
                    ResourceVerificationHistory(
                        resource_id=res.id,
                        checked_url=target,
                        http_method=outcome.method,
                        http_status=outcome.http_status,
                        final_url=outcome.final_url,
                        content_type=outcome.content_type,
                        status=outcome.status,
                        response_time_ms=outcome.response_time_ms,
                        error_message=outcome.error_message,
                        checked_at=now,
                    )
                )
        db.commit()
        return {"checked": len(resources), "status_counts": counts}
