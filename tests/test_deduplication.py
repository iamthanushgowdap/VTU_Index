from app.db.models import AcademicResource, DuplicateRecord, ResourceURL, Source
from app.deduplication.engine import detect_and_record_duplicates


def test_same_document_across_sources_preserves_alt_url(db_session):
    s1 = db_session.query(Source).filter_by(slug="vtucircle").first()
    s2 = db_session.query(Source).filter_by(slug="vtugo").first()

    r1 = AcademicResource(
        title="BIS701 Official Syllabus",
        normalized_title="bis701 official syllabus",
        subject_code="BIS701",
        category_slug="syllabus",
        document_format="pdf",
        primary_source_id=s1.id,
        primary_source_name=s1.name,
        primary_source_url=s1.base_url,
        original_url="https://vtucircle.com/bis701-syllabus",
        normalized_url="https://vtucircle.com/bis701-syllabus",
        document_url="https://cdn.example.org/bis701-syllabus.pdf",
    )
    db_session.add(r1)
    db_session.flush()
    db_session.add(
        ResourceURL(
            resource_id=r1.id,
            source_id=s1.id,
            url=r1.original_url,
            normalized_url=r1.normalized_url,
            document_url=r1.document_url,
            file_format="pdf",
            is_primary=True,
        )
    )
    db_session.commit()

    r2 = AcademicResource(
        title="BIS701 Syllabus PDF",
        normalized_title="bis701 syllabus pdf",
        subject_code="BIS701",
        category_slug="syllabus",
        document_format="pdf",
        primary_source_id=s2.id,
        primary_source_name=s2.name,
        primary_source_url=s2.base_url,
        original_url="https://vtugo.in/bis701-syllabus",
        normalized_url="https://vtugo.in/bis701-syllabus",
        document_url="https://cdn.example.org/bis701-syllabus.pdf",
    )
    db_session.add(r2)
    db_session.flush()

    recs = detect_and_record_duplicates(db_session, r2)
    db_session.commit()

    assert any(d.duplicate_type == "same_document_diff_source" for d in recs)
    assert db_session.query(ResourceURL).filter_by(resource_id=r1.id).count() == 2


def test_different_edition_not_auto_merged(db_session):
    s1 = db_session.query(Source).filter_by(slug="vtucircle").first()
    r1 = AcademicResource(
        title="BIS701 Notes 2021 Scheme",
        normalized_title="bis701 notes 2021 scheme",
        subject_code="BIS701",
        scheme_year="2021",
        category_slug="notes",
        primary_source_id=s1.id,
        primary_source_name=s1.name,
        primary_source_url=s1.base_url,
        original_url="https://vtucircle.com/bis701-2021",
        normalized_url="https://vtucircle.com/bis701-2021",
    )
    r2 = AcademicResource(
        title="BIS701 Notes 2022 Scheme",
        normalized_title="bis701 notes 2022 scheme",
        subject_code="BIS701",
        scheme_year="2022",
        category_slug="notes",
        primary_source_id=s1.id,
        primary_source_name=s1.name,
        primary_source_url=s1.base_url,
        original_url="https://vtucircle.com/bis701-2022",
        normalized_url="https://vtucircle.com/bis701-2022",
    )
    db_session.add_all([r1, r2])
    db_session.flush()
    recs = detect_and_record_duplicates(db_session, r2)
    db_session.commit()

    assert len(recs) == 1
    assert recs[0].duplicate_type == "different_edition"
    assert recs[0].auto_merged is False
