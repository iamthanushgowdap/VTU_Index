from app.classifier.academic_classifier import AcademicClassifier


def test_classifier_extracts_full_metadata():
    clf = AcademicClassifier()
    res = clf.classify(
        title="ISE 6th Semester Machine Learning BIS602 Handwritten Notes 2022 Scheme",
        url="https://vtucircle.com/ise-6th-sem-2022-scheme-machine-learning-notes.pdf",
        description="June 2024 VTU exam preparation notes.",
    )
    assert res.subject_code == "BIS602"
    assert res.branch_code == "ISE"
    assert res.semester_number == 6
    assert res.scheme_year == "2022"
    assert res.category_slug == "handwritten_notes"
    assert res.subject_name == "Machine Learning"
    assert res.exam_month == "June"
    assert res.exam_year == "2024"
    assert res.document_format == "pdf"
    assert res.metadata_confidence > 0.7


def test_classifier_never_invents_missing_metadata():
    clf = AcademicClassifier()
    res = clf.classify(
        title="General Campus Welcome Page",
        url="https://example.com/welcome",
    )
    assert res.subject_code is None
    assert res.branch_code is None
    assert res.semester_number is None
    assert res.scheme_year is None
    assert res.subject_name is None
    assert res.category_slug == "other_academic_resources"
    assert res.metadata_confidence < 0.2


def test_classifier_supports_2018_2021_2022_2025_schemes():
    clf = AcademicClassifier()
    for yr in ("2018", "2021", "2022", "2025"):
        res = clf.classify(title=f"CSE 5th Sem Notes {yr} Scheme", url=f"https://x.com/{yr}-scheme")
        assert res.scheme_year == yr
