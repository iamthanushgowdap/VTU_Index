"""Reference data seeding for taxonomy entities and configurable sources."""

from pathlib import Path
import yaml
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    Branch,
    ResourceCategory,
    Scheme,
    Semester,
    Source,
    SourcePolicy,
)

DEFAULT_BRANCHES = [
    ("CSE", "Computer Science and Engineering", "CS", ["cs", "cse", "computer science", "comp sci"]),
    ("ISE", "Information Science and Engineering", "IS", ["is", "ise", "information science"]),
    ("ECE", "Electronics and Communication Engineering", "EC", ["ec", "ece", "electronics"]),
    ("EEE", "Electrical and Electronics Engineering", "EE", ["ee", "eee", "electrical"]),
    ("ME", "Mechanical Engineering", "ME", ["me", "mech", "mechanical"]),
    ("CV", "Civil Engineering", "CV", ["cv", "ce", "civil"]),
    ("AI_ML", "Artificial Intelligence and Machine Learning", "AI", ["aiml", "ai&ml", "ai-ml", "ai and ml", "ai ml"]),
    ("AI_DS", "Artificial Intelligence and Data Science", "AD", ["aids", "ai&ds", "ai-ds", "data science", "ds"]),
    ("CSD", "Computer Science and Design", "CG", ["csd", "computer science and design"]),
    ("CY", "Cyber Security", "CY", ["cy", "csc", "cyber security", "cybersecurity"]),
    ("BT", "Biotechnology", "BT", ["bt", "biotech", "biotechnology"]),
    ("CH", "Chemical Engineering", "CH", ["ch", "che", "chemical"]),
    ("AE", "Aeronautical Engineering", "AE", ["ae", "aero", "aeronautical"]),
    ("FIRST_YEAR", "First Year / Basic Sciences", "BS", ["1st year", "first year", "p-cycle", "c-cycle", "physics cycle", "chemistry cycle"]),
]

DEFAULT_SEMESTERS = [
    (1, "1st Semester", "P-Cycle/C-Cycle"),
    (2, "2nd Semester", "P-Cycle/C-Cycle"),
    (3, "3rd Semester", "branch"),
    (4, "4th Semester", "branch"),
    (5, "5th Semester", "branch"),
    (6, "6th Semester", "branch"),
    (7, "7th Semester", "branch"),
    (8, "8th Semester", "branch"),
]

DEFAULT_SCHEMES = [
    ("2018", "2018 CBCS Scheme", True, "VTU 2018 Choice Based Credit System scheme."),
    ("2021", "2021 Scheme", True, "VTU 2021 NEP-aligned engineering scheme."),
    ("2022", "2022 Scheme", True, "VTU 2022 revised engineering scheme."),
    ("2025", "2025 Scheme", True, "VTU 2025 engineering scheme."),
]

DEFAULT_CATEGORIES = [
    ("notes", "Notes", None, "General academic lecture and study notes."),
    ("handwritten_notes", "Handwritten Notes", "notes", "Handwritten class or student notes."),
    ("digital_notes", "Digital Notes", "notes", "Typed/digital lecture notes and slides."),
    ("question_papers", "Question Papers", None, "University examination question papers."),
    ("previous_year_question_papers", "Previous Year Question Papers", "question_papers", "Past VTU exam question papers."),
    ("model_question_papers", "Model Question Papers", "question_papers", "Official or sample model question papers."),
    ("question_banks", "Question Banks", "question_papers", "Compiled question banks."),
    ("important_questions", "Important Questions", "question_papers", "Subject-wise important exam questions."),
    ("lab_manuals", "Lab Manuals", None, "Laboratory manuals and procedure guides."),
    ("lab_programs", "Lab Programs", "lab_manuals", "Laboratory programs and code implementations."),
    ("practical_records", "Practical Records", "lab_manuals", "Practical record templates and manuals."),
    ("syllabus", "Syllabus", None, "Official course syllabus documents."),
    ("course_materials", "Course Materials", None, "General course handouts and materials."),
    ("reference_materials", "Reference Materials", None, "Supplementary academic references."),
    ("textbooks", "Textbooks", None, "Engineering textbooks and ebooks."),
    ("study_guides", "Study Guides", None, "Exam preparation and revision guides."),
    ("projects", "Projects", None, "Engineering mini and major projects."),
    ("project_reports", "Project Reports", "projects", "Project reports and documentation."),
    ("vtu_notifications", "VTU Notifications", None, "Official VTU notifications and announcements."),
    ("circulars", "Circulars", "vtu_notifications", "Official circulars and memos."),
    ("internship_resources", "Internship Resources", None, "Internship guides and opportunities."),
    ("placement_preparation", "Placement Preparation", None, "Placement, aptitude, and interview prep."),
    ("other_academic_resources", "Other Academic Resources", None, "Uncategorized academic resources."),
]


def seed_taxonomy(db: Session) -> None:
    for code, name, dept, aliases in DEFAULT_BRANCHES:
        if not db.query(Branch).filter_by(code=code).first():
            db.add(Branch(code=code, name=name, department=dept, aliases=aliases))

    for num, label, cycle in DEFAULT_SEMESTERS:
        if not db.query(Semester).filter_by(number=num).first():
            db.add(Semester(number=num, label=label, cycle=cycle))

    for year, label, is_active, desc in DEFAULT_SCHEMES:
        if not db.query(Scheme).filter_by(year=year).first():
            db.add(Scheme(year=year, label=label, is_active=is_active, description=desc))

    for slug, name, parent, desc in DEFAULT_CATEGORIES:
        if not db.query(ResourceCategory).filter_by(slug=slug).first():
            db.add(ResourceCategory(slug=slug, name=name, parent_slug=parent, description=desc))

    db.commit()


def seed_sources_from_yaml(db: Session, yaml_path: str | Path | None = None) -> int:
    path = Path(yaml_path or get_settings().SOURCES_CONFIG_PATH)
    if not path.exists():
        return 0

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    items = data.get("sources", [])
    created = 0

    for item in items:
        slug = item["slug"]
        existing = db.query(Source).filter_by(slug=slug).first()
        if existing:
            continue

        source = Source(
            slug=slug,
            name=item["name"],
            base_url=item["base_url"],
            category=item.get("category", "vtu_resource_site"),
            adapter_name=item.get("adapter_name", "generic"),
            enabled=item.get("enabled", True),
            status="unverified",
            reliability_score=item.get("reliability_score", 0.75),
            config_json=item.get("config", {}),
        )
        db.add(source)
        db.flush()

        p = item.get("policy", {})
        policy = SourcePolicy(
            source_id=source.id,
            crawling_allowed=p.get("crawling_allowed", False),
            respect_robots_txt=p.get("respect_robots_txt", True),
            allowed_discovery_methods=p.get("allowed_discovery_methods", ["sitemap", "internal_link"]),
            allowed_paths=p.get("allowed_paths", []),
            disallowed_paths=p.get("disallowed_paths", []),
            crawl_frequency_hours=p.get("crawl_frequency_hours", 24),
            rate_limit_delay_seconds=p.get("rate_limit_delay_seconds", 2.0),
            max_pages_per_crawl=p.get("max_pages_per_crawl", 150),
            max_depth=p.get("max_depth", 3),
            requires_js_rendering=p.get("requires_js_rendering", False),
            terms_notes=p.get("terms_notes"),
            restrictions_summary=p.get("restrictions_summary"),
        )
        db.add(policy)
        created += 1

    db.commit()
    return created


def seed_all(db: Session, yaml_path: str | Path | None = None) -> None:
    seed_taxonomy(db)
    seed_sources_from_yaml(db, yaml_path=yaml_path)
