from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.rate_limit import enforce_rate_limit
from app.db.models import Branch, ResourceCategory, Scheme, Semester, Subject
from app.db.session import get_db

router = APIRouter()


@router.get("/subjects", dependencies=[Depends(enforce_rate_limit)])
def list_subjects(
    q: str | None = Query(default=None, description="Optional subject code or name filter"),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(Subject)
    if q:
        like = f"%{q.lower()}%"
        query = query.filter((Subject.normalized_name.ilike(like)) | (Subject.code.ilike(like)))
    rows = query.order_by(Subject.code.asc().nullslast()).limit(limit).all()
    return {
        "count": len(rows),
        "items": [
            {"id": r.id, "code": r.code, "name": r.name, "aliases": r.aliases}
            for r in rows
        ],
    }


@router.get("/branches", dependencies=[Depends(enforce_rate_limit)])
def list_branches(db: Session = Depends(get_db)) -> dict:
    rows = db.query(Branch).order_by(Branch.code.asc()).all()
    return {
        "count": len(rows),
        "items": [
            {"id": r.id, "code": r.code, "name": r.name, "department": r.department, "aliases": r.aliases}
            for r in rows
        ],
    }


@router.get("/semesters", dependencies=[Depends(enforce_rate_limit)])
def list_semesters(db: Session = Depends(get_db)) -> dict:
    rows = db.query(Semester).order_by(Semester.number.asc()).all()
    return {
        "count": len(rows),
        "items": [
            {"id": r.id, "number": r.number, "label": r.label, "cycle": r.cycle}
            for r in rows
        ],
    }


@router.get("/schemes", dependencies=[Depends(enforce_rate_limit)])
def list_schemes(db: Session = Depends(get_db)) -> dict:
    rows = db.query(Scheme).order_by(Scheme.year.asc()).all()
    return {
        "count": len(rows),
        "items": [
            {"id": r.id, "year": r.year, "label": r.label, "is_active": r.is_active, "description": r.description}
            for r in rows
        ],
    }


@router.get("/categories", dependencies=[Depends(enforce_rate_limit)])
def list_categories(db: Session = Depends(get_db)) -> dict:
    rows = db.query(ResourceCategory).order_by(ResourceCategory.slug.asc()).all()
    return {
        "count": len(rows),
        "items": [
            {"id": r.id, "slug": r.slug, "name": r.name, "parent_slug": r.parent_slug, "description": r.description}
            for r in rows
        ],
    }
