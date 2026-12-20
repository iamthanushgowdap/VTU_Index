"""Academic resource classification and factual metadata extraction engine.

Strict rule: Never invent missing academic metadata. If a field cannot be
confidently identified from the title, URL, headings, or description, store
it as None with confidence 0.0.
"""

from dataclasses import dataclass, field
from urllib.parse import urlparse

from app.classifier.normalizer import normalize_subject_code, normalize_text
from app.classifier.patterns import (
    BRANCH_ALIASES,
    CATEGORY_RULES,
    COMMON_SUBJECT_NAMES,
    EXAM_MONTH_REGEX,
    SCHEME_REGEX,
    SCHEME_STANDALONE_REGEX,
    SCHEME_URL_REGEX,
    SEMESTER_PATTERNS,
    SUBJECT_ABBREVIATIONS,
    SUBJECT_CODE_BLACKLIST,
    SUBJECT_CODE_REGEX,
)
from app.crawler.url_utils import detect_document_format


@dataclass
class ClassificationResult:
    category_slug: str = "other_academic_resources"
    branch_code: str | None = None
    department: str | None = None
    semester_number: int | None = None
    scheme_year: str | None = None
    subject_code: str | None = None
    subject_name: str | None = None
    exam_month: str | None = None
    exam_year: str | None = None
    academic_year: str | None = None
    document_format: str = "html"
    metadata_confidence: float = 0.0
    field_confidence: dict[str, float] = field(default_factory=dict)


class AcademicClassifier:
    """Rule-based academic metadata extractor with per-field confidence scores."""

    def classify(
        self,
        title: str | None,
        url: str,
        description: str | None = None,
        headings: list[str] | None = None,
        content_type: str | None = None,
    ) -> ClassificationResult:
        res = ClassificationResult()
        res.document_format = detect_document_format(url, content_type=content_type)

        path_text = urlparse(url).path.replace("-", " ").replace("_", " ").replace("/", " ")
        query_text = urlparse(url).query.replace("&", " ").replace("=", " ").replace("+", " ")
        heading_text = " ".join(headings or [])
        combined = " | ".join(filter(None, [title, heading_text, description, path_text, query_text]))
        primary_text = " | ".join(filter(None, [title, path_text]))
        lower_combined = combined.lower()
        lower_primary = primary_text.lower()

        fc: dict[str, float] = {}

        # 1. Subject code
        code, code_conf = self._extract_subject_code(title or "", path_text, description or "")
        if code:
            res.subject_code = code
            fc["subject_code"] = code_conf

        # 2. Scheme
        scheme, scheme_conf = self._extract_scheme(url, primary_text, combined)
        if scheme:
            res.scheme_year = scheme
            fc["scheme_year"] = scheme_conf

        # 3. Semester
        sem, sem_conf = self._extract_semester(primary_text, combined, res.subject_code)
        if sem:
            res.semester_number = sem
            fc["semester_number"] = sem_conf

        # 4. Branch
        branch, dept, branch_conf = self._extract_branch(lower_primary, lower_combined)
        if branch:
            res.branch_code = branch
            res.department = dept
            fc["branch_code"] = branch_conf

        # 5. Category
        cat, cat_conf = self._extract_category(lower_primary, lower_combined, res.document_format)
        res.category_slug = cat
        fc["category_slug"] = cat_conf

        # 6. Subject name
        subj, subj_conf = self._extract_subject_name(combined)
        if subj:
            res.subject_name = subj
            fc["subject_name"] = subj_conf

        # 7. Exam month / year
        m = EXAM_MONTH_REGEX.search(combined)
        if m:
            res.exam_month = m.group(1).title()
            res.exam_year = m.group(2)
            res.academic_year = m.group(2)
            fc["exam_date"] = 0.85

        res.field_confidence = fc
        if fc:
            # Overall confidence weighted toward key academic identifiers
            weights = {
                "subject_code": 0.25,
                "subject_name": 0.20,
                "category_slug": 0.20,
                "scheme_year": 0.12,
                "branch_code": 0.12,
                "semester_number": 0.11,
            }
            total_w = sum(weights.values())
            score = sum(fc.get(k, 0.0) * w for k, w in weights.items()) / total_w
            res.metadata_confidence = round(min(1.0, score), 3)
        return res

    def _extract_subject_code(self, title: str, path_text: str, desc: str) -> tuple[str | None, float]:
        for text, conf in ((title, 0.96), (path_text, 0.90), (desc, 0.78)):
            for match in SUBJECT_CODE_REGEX.finditer(text):
                candidate = normalize_subject_code(match.group(1))
                if not candidate or candidate in SUBJECT_CODE_BLACKLIST:
                    continue
                if len(candidate) < 5 or len(candidate) > 10:
                    continue
                # Must contain at least 2 digits
                if sum(ch.isdigit() for ch in candidate) < 2:
                    continue
                return candidate, conf
        return None, 0.0

    def _extract_scheme(self, url: str, primary: str, combined: str) -> tuple[str | None, float]:
        m = SCHEME_REGEX.search(primary)
        if m:
            return m.group(1), 0.95
        m = SCHEME_URL_REGEX.search(url)
        if m:
            return m.group(1), 0.92
        m = SCHEME_REGEX.search(combined)
        if m:
            return m.group(1), 0.85
        # Conservative: only use standalone year if "vtu" and "notes/syllabus/paper" context exists
        if any(k in primary.lower() for k in ("notes", "syllabus", "paper", "semester", "sem", "cycle")):
            m = SCHEME_STANDALONE_REGEX.search(primary)
            if m and m.group(1) in ("2015", "2017", "2018", "2021", "2022", "2025"):
                return m.group(1), 0.55
        return None, 0.0

    def _extract_semester(
        self, primary: str, combined: str, subject_code: str | None
    ) -> tuple[int | None, float]:
        for text, conf in ((primary, 0.92), (combined, 0.78)):
            for pat in SEMESTER_PATTERNS:
                m = pat.search(text)
                if m:
                    num = int(m.group(1))
                    if 1 <= num <= 8:
                        return num, conf
        # Infer semester only from well-known 2022/2025 B-prefix codes (e.g. BIS701 -> 7, BCS502 -> 5)
        if subject_code and subject_code.startswith("B"):
            digits = "".join(ch for ch in subject_code if ch.isdigit())
            if len(digits) == 3 and digits[0] in "12345678":
                return int(digits[0]), 0.65
        return None, 0.0

    def _extract_branch(self, lower_primary: str, lower_combined: str) -> tuple[str | None, str | None, float]:
        import re

        for text, conf in ((lower_primary, 0.90), (lower_combined, 0.75)):
            for code, dept, patterns in BRANCH_ALIASES:
                for pat in patterns:
                    if re.search(pat, text, re.IGNORECASE):
                        return code, dept, conf
        return None, None, 0.0

    def _extract_category(self, lower_primary: str, lower_combined: str, doc_format: str) -> tuple[str, float]:
        for slug, keywords in CATEGORY_RULES:
            if any(k in lower_primary for k in keywords):
                return slug, 0.90
        for slug, keywords in CATEGORY_RULES:
            if any(k in lower_combined for k in keywords):
                return slug, 0.72
        if doc_format in ("pdf", "doc", "docx", "ppt", "pptx", "gdrive"):
            return "course_materials", 0.35
        return "other_academic_resources", 0.15

    def _extract_subject_name(self, combined: str) -> tuple[str | None, float]:
        norm = normalize_text(combined)
        for name in COMMON_SUBJECT_NAMES:
            if normalize_text(name) in norm:
                return name, 0.90
        # Check common standalone abbreviations only when bounded
        tokens = set(norm.split())
        for abbr, expanded in SUBJECT_ABBREVIATIONS.items():
            if len(abbr) >= 3 and abbr in tokens:
                return expanded.title(), 0.72
        return None, 0.0
