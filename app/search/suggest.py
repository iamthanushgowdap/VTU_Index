"""Fast prefix + fuzzy autocomplete suggestions & 'Did you mean?' correction."""

import time
from difflib import SequenceMatcher
from sqlalchemy.orm import Session

from app.classifier.patterns import COMMON_SUBJECT_NAMES, SUBJECT_ABBREVIATIONS
from app.db.models import AcademicResource, Subject


def get_suggestions(db: Session, query: str, limit: int = 8) -> dict:
    t0 = time.perf_counter()
    raw = (query or "").strip()
    low = raw.lower()
    if not raw:
        return {"query": raw, "suggestions": [], "did_you_mean": None, "latency_ms": 0.0}

    # Build candidate pool from DB subjects, resource titles/codes, and known VTU subjects
    candidates: list[tuple[str, str, int]] = []  # (text, kind, priority)
    seen: set[str] = set()

    def add(text: str | None, kind: str, priority: int) -> None:
        if not text:
            return
        key = text.strip().lower()
        if not key or key in seen:
            return
        seen.add(key)
        candidates.append((text.strip(), kind, priority))

    for subj in db.query(Subject).limit(500).all():
        if subj.code:
            add(subj.code, "subject_code", 100)
        if subj.name and subj.name != subj.code:
            add(subj.name, "subject_name", 85)

    for name in COMMON_SUBJECT_NAMES:
        add(name, "subject_name", 75)

    for abbr, full in SUBJECT_ABBREVIATIONS.items():
        if len(abbr) >= 2:
            add(f"{abbr.upper()} ({full.title()})", "abbreviation", 70)

    for title, code in db.query(AcademicResource.title, AcademicResource.subject_code).limit(500).all():
        if code:
            add(code, "subject_code", 95)
        if title:
            add(title[:90], "resource_title", 50)

    scored: list[tuple[float, dict]] = []
    for text, kind, prio in candidates:
        tl = text.lower()
        score = 0.0
        if tl == low:
            score = 200.0 + prio
        elif tl.startswith(low):
            score = 130.0 + prio
        elif low in tl:
            score = 80.0 + prio
        elif len(low) >= 4:
            # Fuzzy fallback on individual words or whole candidate
            best_sim = SequenceMatcher(None, low, tl[: len(low) + 8]).ratio()
            for w in tl.split():
                if len(w) >= 4:
                    best_sim = max(best_sim, SequenceMatcher(None, low, w).ratio())
            if best_sim >= 0.72:
                score = best_sim * 75.0 + prio * 0.25
        if score > 0:
            scored.append((round(score, 2), {"text": text, "type": kind, "score": round(score, 2)}))

    scored.sort(key=lambda x: (-x[0], x[1]["text"]))
    suggestions = [item for _, item in scored[:limit]]

    # Did-you-mean: only suggest when top fuzzy match differs from query
    did_you_mean = None
    if suggestions and not any(s["text"].lower().startswith(low) for s in suggestions[:3]):
        top_text = suggestions[0]["text"]
        if top_text.lower() != low:
            did_you_mean = top_text

    return {
        "query": raw,
        "suggestions": suggestions,
        "did_you_mean": did_you_mean,
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
