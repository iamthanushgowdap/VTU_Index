from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.rate_limit import enforce_rate_limit
from app.db.models import AcademicResource, ResourceURL, Source
from app.db.session import get_db

router = APIRouter()


@router.get("/resources/{resource_id}", dependencies=[Depends(enforce_rate_limit)])
def get_resource(resource_id: str, db: Session = Depends(get_db)) -> dict:
    res = db.query(AcademicResource).filter_by(id=resource_id).first()
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")

    return {
        "resource_id": res.id,
        "title": res.title,
        "description": res.description,
        "university": res.university,
        "subject": res.subject_name,
        "subject_code": res.subject_code,
        "branch": res.branch_code,
        "department": res.department,
        "semester": res.semester_number,
        "scheme": res.scheme_year,
        "resource_category": res.category_slug,
        "academic_year": res.academic_year,
        "exam_month": res.exam_month,
        "exam_year": res.exam_year,
        "file_format": res.document_format,
        "original_website_name": res.primary_source_name,
        "original_website_url": res.primary_source_url,
        "original_resource_url": res.original_url,
        "original_document_url": res.document_url,
        "metadata_confidence": res.metadata_confidence,
        "field_confidence": res.field_confidence,
        "verification_status": res.verification_status,
        "last_verified_date": res.last_verified_at.isoformat() if res.last_verified_at else None,
        "first_discovered_at": res.first_discovered_at.isoformat(),
        "updated_at": res.updated_at.isoformat(),
        "ad_placement_eligible": res.ad_placement_eligible,
        "ad_page_category": res.ad_page_category,
    }


@router.get("/resources/{resource_id}/sources", dependencies=[Depends(enforce_rate_limit)])
def get_resource_sources(resource_id: str, db: Session = Depends(get_db)) -> dict:
    res = db.query(AcademicResource).filter_by(id=resource_id).first()
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")

    urls = db.query(ResourceURL).filter_by(resource_id=resource_id).all()
    src_map = {s.id: s for s in db.query(Source).all()}

    items = []
    for u in urls:
        src = src_map.get(u.source_id)
        items.append(
            {
                "source_id": u.source_id,
                "source_name": src.name if src else "Unknown",
                "source_url": src.base_url if src else None,
                "resource_url": u.url,
                "document_url": u.document_url,
                "file_format": u.file_format,
                "is_primary": u.is_primary,
                "verification_status": u.verification_status,
                "last_verified_at": u.last_verified_at.isoformat() if u.last_verified_at else None,
            }
        )
    return {"resource_id": resource_id, "count": len(items), "sources": items}
