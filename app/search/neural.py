"""Optional dense neural embedding retriever (sentence-transformers).

Disabled by default (set NEURAL_EMBEDDINGS_ENABLED=true) so local startup
stays instant and offline-friendly. Falls back cleanly if unavailable.
"""

import logging
import os

from app.db.models import AcademicResource

logger = logging.getLogger(__name__)


class NeuralRetriever:
    """Lazy-loading sentence-transformers retriever (default: all-MiniLM-L6-v2)."""

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        self.model_name = os.getenv("NEURAL_EMBEDDING_MODEL", model_name)
        self.enabled = os.getenv("NEURAL_EMBEDDINGS_ENABLED", "false").lower() in ("1", "true", "yes")
        self._model = None
        self._load_attempted = False
        self._signature: tuple[int, str] | None = None
        self._ids: list[str] = []
        self._embeddings = None

    def _try_load(self) -> bool:
        if not self.enabled:
            return False
        if self._model is not None:
            return True
        if self._load_attempted:
            return False
        self._load_attempted = True
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
            self._model = SentenceTransformer(self.model_name)
            return True
        except Exception as exc:
            logger.warning("Neural embedding provider unavailable (%s); continuing with TF-IDF hybrid.", exc)
            return False

    @property
    def available(self) -> bool:
        return self.enabled and (self._model is not None or not self._load_attempted)

    def status(self) -> dict:
        return {
            "enabled": self.enabled,
            "model": self.model_name,
            "loaded": self._model is not None,
        }

    def score_candidates(
        self,
        query: str,
        resources: list[AcademicResource],
        min_score: float = 0.18,
    ) -> dict[str, float]:
        if not query.strip() or not resources or not self._try_load():
            return {}

        import numpy as np

        max_upd = max((r.updated_at.isoformat() if r.updated_at else "" for r in resources), default="")
        sig = (len(resources), max_upd)
        if self._signature != sig or self._embeddings is None:
            texts = [
                f"{r.subject_code or ''} {r.subject_name or ''} {r.title or ''} {r.description or ''}".strip()
                for r in resources
            ]
            self._ids = [r.id for r in resources]
            self._embeddings = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            self._signature = sig

        q_emb = self._model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
        sims = np.dot(self._embeddings, q_emb)
        allowed = {r.id for r in resources}
        out: dict[str, float] = {}
        for idx in np.argsort(-sims):
            val = float(sims[idx])
            if val < min_score:
                break
            rid = self._ids[idx]
            if rid in allowed:
                out[rid] = round(val, 4)
        return out


_NEURAL = NeuralRetriever()


def get_neural_retriever() -> NeuralRetriever:
    return _NEURAL
