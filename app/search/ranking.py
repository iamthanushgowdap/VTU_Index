"""Configurable hybrid search ranking engine.

Ranking never incorporates advertising or sponsorship signals.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import SequenceMatcher

from app.db.models import AcademicResource
from app.search.query_parser import ParsedQuery


@dataclass
class RankingWeights:
    exact_subject_code: float = 100.0
    subject_name_match: float = 35.0
    branch_match: float = 14.0
    semester_match: float = 14.0
    scheme_match: float = 14.0
    category_match: float = 18.0
    title_token_match: float = 20.0
    description_match: float = 8.0
    phrase_match: float = 22.0
    fuzzy_match: float = 10.0
    url_working_bonus: float = 12.0
    url_redirected_bonus: float = 6.0
    url_broken_penalty: float = -35.0
    source_reliability: float = 6.0
    metadata_confidence: float = 8.0
    recent_verification_bonus: float = 4.0


DEFAULT_WEIGHTS = RankingWeights()

CATEGORY_PARENTS = {
    "handwritten_notes": "notes",
    "digital_notes": "notes",
    "previous_year_question_papers": "question_papers",
    "model_question_papers": "question_papers",
    "question_banks": "question_papers",
    "important_questions": "question_papers",
    "lab_programs": "lab_manuals",
    "practical_records": "lab_manuals",
    "project_reports": "projects",
    "circulars": "vtu_notifications",
}


def category_matches(resource_cat: str, requested_cats: list[str]) -> bool:
    if not requested_cats:
        return False
    for req in requested_cats:
        if resource_cat == req:
            return True
        if CATEGORY_PARENTS.get(resource_cat) == req:
            return True
        if CATEGORY_PARENTS.get(req) == resource_cat:
            return True
    return False


def score_resource_explained(
    res: AcademicResource,
    parsed: ParsedQuery,
    source_reliability: float = 0.75,
    weights: RankingWeights = DEFAULT_WEIGHTS,
) -> tuple[float, dict[str, float]]:
    """Compute hybrid relevance score plus a per-factor breakdown for explainability."""
    bd: dict[str, float] = {}
    title_low = (res.normalized_title or res.title or "").lower()
    desc_low = (res.description or "").lower()
    subj_low = (res.subject_name or "").lower()
    search_low = (res.search_text or "").lower()

    # 1. Exact subject code match (highest priority)
    if parsed.subject_code:
        if res.subject_code and res.subject_code.upper() == parsed.subject_code.upper():
            bd["exact_subject_code"] = round(weights.exact_subject_code, 3)
        elif parsed.subject_code.lower() in title_low or parsed.subject_code.lower() in search_low:
            bd["subject_code_partial"] = round(weights.exact_subject_code * 0.65, 3)

    # 2. Subject name match (including abbreviation expansions)
    subj_score = 0.0
    if parsed.subject and parsed.subject.lower() in subj_low:
        subj_score += weights.subject_name_match
    for exp in parsed.expanded_terms:
        if exp in title_low or exp in subj_low:
            subj_score += weights.subject_name_match * 0.85
        elif exp in search_low:
            subj_score += weights.subject_name_match * 0.55
    if subj_score:
        bd["subject_name"] = round(subj_score, 3)

    # 3. Branch, semester, scheme
    if parsed.branch and res.branch_code == parsed.branch:
        bd["branch"] = round(weights.branch_match, 3)
    if parsed.semester and res.semester_number == parsed.semester:
        bd["semester"] = round(weights.semester_match, 3)
    if parsed.scheme and res.scheme_year == parsed.scheme:
        bd["scheme"] = round(weights.scheme_match, 3)

    # 4. Category match
    if parsed.resource_types and category_matches(res.category_slug, parsed.resource_types):
        bd["category"] = round(weights.category_match, 3)

    # 5. Keyword overlap in title & description
    if parsed.keywords:
        title_hits = sum(1 for kw in parsed.keywords if kw in title_low)
        desc_hits = sum(1 for kw in parsed.keywords if kw in desc_low)
        total = len(parsed.keywords)
        if title_hits:
            bd["title_keywords"] = round(weights.title_token_match * (title_hits / total), 3)
        if desc_hits:
            bd["description_keywords"] = round(weights.description_match * (desc_hits / total), 3)

        # Typo tolerance via fuzzy match on short missing tokens
        if title_hits < total:
            fuzzy_score = 0.0
            title_words = title_low.split()
            for kw in parsed.keywords:
                if kw not in title_low and len(kw) >= 4 and title_words:
                    best = max(SequenceMatcher(None, kw, w).ratio() for w in title_words)
                    if best >= 0.78:
                        fuzzy_score += weights.fuzzy_match * best * (1.0 / total)
            if fuzzy_score:
                bd["fuzzy_typo"] = round(fuzzy_score, 3)

    # 6. Exact phrase match
    if parsed.is_exact_phrase and parsed.phrase:
        pl = parsed.phrase.lower()
        if pl in title_low or pl in desc_low or pl in search_low:
            bd["exact_phrase"] = round(weights.phrase_match, 3)

    # 7. URL availability
    if res.verification_status == "working":
        bd["url_availability"] = round(weights.url_working_bonus, 3)
    elif res.verification_status == "redirected":
        bd["url_availability"] = round(weights.url_redirected_bonus, 3)
    elif res.verification_status == "access_restricted":
        bd["url_availability"] = round(weights.url_broken_penalty * 0.5, 3)
    elif res.verification_status == "broken":
        bd["url_availability"] = round(weights.url_broken_penalty, 3)

    # 8. Source reliability & metadata confidence (never based on site popularity/ads)
    rel_score = weights.source_reliability * max(0.0, min(1.0, source_reliability))
    conf_score = weights.metadata_confidence * max(0.0, min(1.0, res.metadata_confidence or 0.0))
    if rel_score:
        bd["source_reliability"] = round(rel_score, 3)
    if conf_score:
        bd["metadata_confidence"] = round(conf_score, 3)

    # 9. Recent verification bonus (within last 14 days)
    if res.last_verified_at:
        lv = res.last_verified_at
        if lv.tzinfo is None:
            lv = lv.replace(tzinfo=timezone.utc)
        age_days = (datetime.now(timezone.utc) - lv).days
        if age_days <= 14:
            bd["recent_verification"] = round(weights.recent_verification_bonus, 3)

    total_score = round(sum(bd.values()), 4)
    return total_score, bd


def score_resource(
    res: AcademicResource,
    parsed: ParsedQuery,
    source_reliability: float = 0.75,
    weights: RankingWeights = DEFAULT_WEIGHTS,
) -> float:
    total, _ = score_resource_explained(res, parsed, source_reliability=source_reliability, weights=weights)
    return total
