"""Multi-tier duplicate detection distinguishing:
- exact_duplicate: same normalized URL or identical document URL/hash on same source
- same_document_diff_source: same content hash or document URL across different sources
- different_edition: same subject code + category but different scheme/exam date
- similar_title_different_doc: high title similarity without proof of identity (NOT auto-merged)
"""

from difflib import SequenceMatcher
from sqlalchemy.orm import Session

from app.db.models import AcademicResource, DuplicateRecord, ResourceURL


def title_similarity(a: str | None, b: str | None) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def detect_and_record_duplicates(
    db: Session,
    resource: AcademicResource,
    title_threshold: float = 0.84,
) -> list[DuplicateRecord]:
    """Compare a newly indexed/updated resource against existing records.

    Never auto-merges resources merely because titles are similar.
    Preserves all valid source URLs.
    """
    created: list[DuplicateRecord] = []

    # 1. Exact URL / document URL / content hash matches
    candidates = (
        db.query(AcademicResource)
        .filter(AcademicResource.id != resource.id)
        .filter(
            (AcademicResource.normalized_url == resource.normalized_url)
            | (
                (AcademicResource.document_url.isnot(None))
                & (AcademicResource.document_url == resource.document_url)
                if resource.document_url
                else False
            )
            | (
                (AcademicResource.content_hash.isnot(None))
                & (AcademicResource.content_hash == resource.content_hash)
                if resource.content_hash
                else False
            )
        )
        .all()
    )

    seen_ids: set[str] = set()
    for other in candidates:
        seen_ids.add(other.id)
        reasons: list[str] = []
        same_source = other.primary_source_id == resource.primary_source_id

        if other.normalized_url == resource.normalized_url:
            reasons.append("normalized_url_match")
        if resource.document_url and other.document_url == resource.document_url:
            reasons.append("document_url_match")
        if resource.content_hash and other.content_hash == resource.content_hash:
            reasons.append("content_hash_match")

        dup_type = "exact_duplicate" if same_source else "same_document_diff_source"
        auto_merge = dup_type == "same_document_diff_source" and (
            "document_url_match" in reasons or "content_hash_match" in reasons
        )

        rec = _upsert_duplicate_record(
            db,
            primary_id=other.id,
            duplicate_id=resource.id,
            duplicate_type=dup_type,
            similarity_score=1.0,
            match_reasons=reasons,
            auto_merged=auto_merge,
        )
        if rec:
            created.append(rec)

        # Preserve alternative source URL on the existing canonical resource
        if auto_merge:
            existing_url = (
                db.query(ResourceURL)
                .filter_by(normalized_url=resource.normalized_url)
                .first()
            )
            if not existing_url:
                db.add(
                    ResourceURL(
                        resource_id=other.id,
                        source_id=resource.primary_source_id,
                        url=resource.original_url,
                        normalized_url=resource.normalized_url,
                        document_url=resource.document_url,
                        url_type="document" if resource.document_format != "html" else "page",
                        file_format=resource.document_format,
                        is_primary=False,
                        verification_status=resource.verification_status,
                        file_hash=resource.content_hash,
                    )
                )

    # 2. Metadata & title similarity checks (scoped by subject_code when present for speed)
    meta_query = db.query(AcademicResource).filter(AcademicResource.id != resource.id)
    if resource.subject_code:
        meta_query = meta_query.filter(AcademicResource.subject_code == resource.subject_code)
    elif resource.branch_code and resource.semester_number:
        meta_query = meta_query.filter(
            AcademicResource.branch_code == resource.branch_code,
            AcademicResource.semester_number == resource.semester_number,
        )
    else:
        return created

    for other in meta_query.limit(200).all():
        if other.id in seen_ids:
            continue
        sim = title_similarity(other.normalized_title, resource.normalized_title)
        same_code = bool(resource.subject_code and other.subject_code == resource.subject_code)
        same_cat = other.category_slug == resource.category_slug

        # Different edition: same subject code & category, different scheme or exam year
        if same_code and same_cat and (
            (resource.scheme_year and other.scheme_year and resource.scheme_year != other.scheme_year)
            or (resource.exam_year and other.exam_year and resource.exam_year != other.exam_year)
        ):
            rec = _upsert_duplicate_record(
                db,
                primary_id=other.id,
                duplicate_id=resource.id,
                duplicate_type="different_edition",
                similarity_score=round(max(sim, 0.7), 3),
                match_reasons=["same_subject_code", "same_category", "different_scheme_or_exam_year"],
                auto_merged=False,
            )
            if rec:
                created.append(rec)
        elif sim >= title_threshold:
            rec = _upsert_duplicate_record(
                db,
                primary_id=other.id,
                duplicate_id=resource.id,
                duplicate_type="similar_title_different_doc",
                similarity_score=round(sim, 3),
                match_reasons=["high_title_similarity"],
                auto_merged=False,
            )
            if rec:
                created.append(rec)

    return created


def _upsert_duplicate_record(
    db: Session,
    primary_id: str,
    duplicate_id: str,
    duplicate_type: str,
    similarity_score: float,
    match_reasons: list[str],
    auto_merged: bool,
) -> DuplicateRecord | None:
    # Deterministic ordering avoids inverted duplicate pairs
    p_id, d_id = (primary_id, duplicate_id)
    existing = (
        db.query(DuplicateRecord)
        .filter(
            ((DuplicateRecord.primary_resource_id == p_id) & (DuplicateRecord.duplicate_resource_id == d_id))
            | ((DuplicateRecord.primary_resource_id == d_id) & (DuplicateRecord.duplicate_resource_id == p_id))
        )
        .first()
    )
    if existing:
        return None
    rec = DuplicateRecord(
        primary_resource_id=p_id,
        duplicate_resource_id=d_id,
        duplicate_type=duplicate_type,
        similarity_score=similarity_score,
        match_reasons=match_reasons,
        auto_merged=auto_merged,
    )
    db.add(rec)
    return rec
