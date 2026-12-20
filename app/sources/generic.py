"""Generic HTTPX + BeautifulSoup academic source adapter."""

from app.crawler.extractor import ExtractedPage
from app.sources.base import BaseSourceAdapter, DiscoveredResourceCandidate


class GenericSourceAdapter(BaseSourceAdapter):
    name = "generic"

    def extract_candidates(
        self,
        page_url: str,
        normalized_page_url: str,
        extracted: ExtractedPage,
        content_hash: str | None = None,
    ) -> list[DiscoveredResourceCandidate]:
        candidates: list[DiscoveredResourceCandidate] = []
        if not self.is_academic_resource_page(page_url, extracted):
            return candidates

        # Keep HTML resource pages attributed to their own URL so unrelated
        # site-wide PDF links never override the page's verification status.
        candidates.append(
            DiscoveredResourceCandidate(
                title=(extracted.title or page_url)[:500],
                original_url=page_url,
                normalized_url=normalized_page_url,
                document_url=None,
                description=extracted.description,
                headings=extracted.headings,
                document_format="html",
                canonical_url=extracted.canonical_url,
                content_hash=content_hash,
            )
        )

        # Also index individual linked PDFs/documents discovered on the page (metadata only; no download)
        for doc in extracted.document_links[:15]:
            doc_title = doc.anchor_text or extracted.title or doc.normalized_url
            if doc_title.lower() in ("download", "click here", "pdf", "view", "open", "here"):
                doc_title = f"{extracted.title or 'Document'} ({doc.document_format.upper()})"
            candidates.append(
                DiscoveredResourceCandidate(
                    title=doc_title[:500],
                    original_url=page_url,
                    normalized_url=doc.normalized_url,
                    document_url=doc.normalized_url,
                    description=extracted.description,
                    headings=extracted.headings,
                    document_format=doc.document_format,
                    canonical_url=doc.normalized_url,
                )
            )
        return candidates
