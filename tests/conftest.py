import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["ADMIN_API_KEY"] = "test-admin-secret"
os.environ["AI_PROVIDER"] = "none"

from app.core.config import get_settings
from app.core.rate_limit import reset_rate_limiter
from app.db.base import Base
from app.db.models import AcademicResource, ResourceURL, Source
from app.db.seed import seed_all
from app.db.session import get_db
from app.crawler.discovery import build_search_text
from app.main import create_app


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = TestingSession()
    seed_all(session)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def seeded_resources(db_session):
    """Add deterministic test fixtures ONLY inside unit tests (never in production DB)."""
    vtucircle = db_session.query(Source).filter_by(slug="vtucircle").first()
    vtugo = db_session.query(Source).filter_by(slug="vtugo").first()

    items = [
        AcademicResource(
            title="ISE 6th Semester Machine Learning Notes 2022 Scheme",
            normalized_title="ise 6th semester machine learning notes 2022 scheme",
            description="Complete module-wise Machine Learning notes for VTU 2022 scheme.",
            subject_name="Machine Learning",
            subject_code="BIS602",
            branch_code="ISE",
            semester_number=6,
            scheme_year="2022",
            category_slug="notes",
            document_format="pdf",
            primary_source_id=vtucircle.id,
            primary_source_name=vtucircle.name,
            primary_source_url=vtucircle.base_url,
            original_url="https://vtucircle.com/ise-6th-sem-ml-notes",
            normalized_url="https://vtucircle.com/ise-6th-sem-ml-notes",
            document_url="https://vtucircle.com/docs/bis602-ml-notes.pdf",
            metadata_confidence=0.92,
            verification_status="working",
        ),
        AcademicResource(
            title="BIS701 Previous Year Question Papers",
            normalized_title="bis701 previous year question papers",
            description="Past VTU examination papers for BIS701.",
            subject_name="Big Data Analytics",
            subject_code="BIS701",
            branch_code="ISE",
            semester_number=7,
            scheme_year="2022",
            category_slug="previous_year_question_papers",
            document_format="pdf",
            primary_source_id=vtugo.id,
            primary_source_name=vtugo.name,
            primary_source_url=vtugo.base_url,
            original_url="https://vtugo.in/notes/ise/bis701-pyq",
            normalized_url="https://vtugo.in/notes/ise/bis701-pyq",
            metadata_confidence=0.88,
            verification_status="working",
        ),
        AcademicResource(
            title="BIS701 Broken Mirror Link",
            normalized_title="bis701 broken mirror link",
            description="Old unavailable link for BIS701.",
            subject_code="BIS701",
            branch_code="ISE",
            semester_number=7,
            scheme_year="2022",
            category_slug="notes",
            document_format="pdf",
            primary_source_id=vtucircle.id,
            primary_source_name=vtucircle.name,
            primary_source_url=vtucircle.base_url,
            original_url="https://vtucircle.com/old-bis701",
            normalized_url="https://vtucircle.com/old-bis701",
            metadata_confidence=0.70,
            verification_status="broken",
        ),
        AcademicResource(
            title="Computer Networks Handwritten Notes 5th Sem",
            normalized_title="computer networks handwritten notes 5th sem",
            description="Handwritten notes for CSE Computer Networks.",
            subject_name="Computer Networks",
            subject_code="BCS502",
            branch_code="CSE",
            semester_number=5,
            scheme_year="2022",
            category_slug="handwritten_notes",
            document_format="pdf",
            primary_source_id=vtugo.id,
            primary_source_name=vtugo.name,
            primary_source_url=vtugo.base_url,
            original_url="https://vtugo.in/notes/cse/bcs502-cn-handwritten",
            normalized_url="https://vtugo.in/notes/cse/bcs502-cn-handwritten",
            metadata_confidence=0.90,
            verification_status="working",
        ),
        AcademicResource(
            title="Database Management Systems Lab Manual",
            normalized_title="database management systems lab manual",
            description="DBMS SQL lab manual with programs.",
            subject_name="Database Management Systems",
            subject_code="BCSL404",
            branch_code="CSE",
            semester_number=4,
            scheme_year="2022",
            category_slug="lab_manuals",
            document_format="pdf",
            primary_source_id=vtucircle.id,
            primary_source_name=vtucircle.name,
            primary_source_url=vtucircle.base_url,
            original_url="https://vtucircle.com/dbms-lab-manual",
            normalized_url="https://vtucircle.com/dbms-lab-manual",
            metadata_confidence=0.85,
            verification_status="redirected",
        ),
    ]
    for item in items:
        item.search_text = build_search_text(item)
        db_session.add(item)
        db_session.flush()
        db_session.add(
            ResourceURL(
                resource_id=item.id,
                source_id=item.primary_source_id,
                url=item.original_url,
                normalized_url=item.normalized_url,
                document_url=item.document_url,
                file_format=item.document_format,
                is_primary=True,
                verification_status=item.verification_status,
            )
        )
    db_session.commit()
    return items


@pytest.fixture()
def client(db_session):
    from app.core.cache import get_search_cache
    reset_rate_limiter()
    get_search_cache().clear()
    get_settings.cache_clear()
    app = create_app()

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
