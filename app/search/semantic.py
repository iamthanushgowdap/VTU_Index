"""Lightweight semantic vector retriever & Reciprocal Rank Fusion (RRF).

Uses dual word (1-2 gram) + character (char_wb 3-5 gram) TF-IDF vector spaces
with cosine similarity for sub-10ms, zero-download, offline-capable retrieval
that handles partial terms, morphology, and spelling typos (e.g., MongoDB -> MangoDB).
"""

import logging
from typing import Sequence

from app.db.models import AcademicResource

logger = logging.getLogger(__name__)

try:
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import linear_kernel
    _SKLEARN_AVAILABLE = True
except ImportError:  # pragma: no cover
    _SKLEARN_AVAILABLE = False


def reciprocal_rank_fusion(
    ranked_lists: Sequence[Sequence[str]],
    weights: Sequence[float] | None = None,
    k: int = 60,
) -> dict[str, float]:
    """Combine multiple ranked resource ID lists using weighted Reciprocal Rank Fusion."""
    if not ranked_lists:
        return {}
    if weights is None:
        weights = [1.0] * len(ranked_lists)
    scores: dict[str, float] = {}
    for lst, w in zip(ranked_lists, weights):
        for rank, item_id in enumerate(lst, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + (w / (k + rank))
    return scores


class SemanticRetriever:
    """In-memory dual-space TF-IDF cosine retriever (word + char n-grams)."""

    def __init__(self) -> None:
        self._signature: tuple[int, str] | None = None
        self._ids: list[str] = []
        self._word_vec = None
        self._word_mat = None
        self._char_vec = None
        self._char_mat = None

    @property
    def available(self) -> bool:
        return _SKLEARN_AVAILABLE

    def _build_corpus_text(self, res: AcademicResource) -> str:
        return " ".join(
            p
            for p in (
                res.subject_code or "",
                res.subject_code or "",  # slight boost for subject codes
                res.subject_name or "",
                res.title or "",
                res.description or "",
                res.branch_code or "",
                res.department or "",
                f"{res.semester_number}th semester" if res.semester_number else "",
                f"{res.scheme_year} scheme" if res.scheme_year else "",
                res.category_slug.replace("_", " "),
            )
            if p
        )

    def _ensure_index(self, resources: list[AcademicResource]) -> None:
        if not resources or not _SKLEARN_AVAILABLE:
            return
        max_upd = max((r.updated_at.isoformat() if r.updated_at else "" for r in resources), default="")
        sig = (len(resources), max_upd)
        if self._signature == sig and self._ids:
            return

        texts = [self._build_corpus_text(r) for r in resources]
        self._ids = [r.id for r in resources]

        self._word_vec = TfidfVectorizer(
            lowercase=True,
            ngram_range=(1, 2),
            sublinear_tf=True,
            strip_accents="unicode",
            min_df=1,
        )
        self._word_mat = self._word_vec.fit_transform(texts)

        self._char_vec = TfidfVectorizer(
            lowercase=True,
            analyzer="char_wb",
            ngram_range=(3, 5),
            sublinear_tf=True,
            min_df=1,
        )
        self._char_mat = self._char_vec.fit_transform(texts)
        self._signature = sig

    def score_candidates(
        self,
        query: str,
        resources: list[AcademicResource],
        min_score: float = 0.04,
    ) -> dict[str, float]:
        """Return resource_id -> cosine similarity score in [0, 1]."""
        if not query.strip() or not resources or not _SKLEARN_AVAILABLE:
            return {}

        self._ensure_index(resources)
        allowed_ids = {r.id for r in resources}

        qw = self._word_vec.transform([query])
        qc = self._char_vec.transform([query])

        sw = linear_kernel(qw, self._word_mat).ravel()
        sc = linear_kernel(qc, self._char_mat).ravel()
        combined = 0.55 * sw + 0.45 * sc

        out: dict[str, float] = {}
        for idx in np.argsort(-combined):
            val = float(combined[idx])
            if val < min_score:
                break
            rid = self._ids[idx]
            if rid in allowed_ids:
                out[rid] = round(val, 4)
        return out


# Process-level reusable retriever cache
_RETRIEVER = SemanticRetriever()


def get_semantic_retriever() -> SemanticRetriever:
    return _RETRIEVER
