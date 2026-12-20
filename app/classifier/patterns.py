"""Rule patterns and dictionaries for VTU academic metadata extraction."""

import re

# Matches VTU subject codes across 2018/2021/2022/2025 schemes, e.g.:
# BCS502, BIS701, BEC405A, 21CS61, 18CS51, BMATS101, BCSL504, 22MATS11, BDS456B, BAD601
SUBJECT_CODE_REGEX = re.compile(
    r"\b("
    r"(?:1[5-9]|2[0-9])[A-Z]{2,5}\d{2,3}[A-Z]?"  # 2015-2029 numeric-prefix codes e.g. 21CS61, 18CS51
    r"|B[A-Z]{2,5}[LP]?\d{3}[A-Z]?"              # 2022/2025 B-prefix codes e.g. BCS502, BIS701, BMATS101, BCSL504
    r")\b",
    re.IGNORECASE,
)

# Guard against false positives like common English/tech tokens
SUBJECT_CODE_BLACKLIST = {
    "BASIC", "BINARY", "BATCH", "BYTES", "BLOG", "BOOK", "BRANCH",
}

SCHEME_REGEX = re.compile(r"\b(20(?:1[5-9]|2[0-9]|3[0-5]))\s*[-_/]?\s*scheme\b", re.IGNORECASE)
SCHEME_URL_REGEX = re.compile(r"(?:^|[-_/])(20(?:1[5-9]|2[0-9]|3[0-5]))(?:-scheme|scheme)(?:$|[-_/])", re.IGNORECASE)
SCHEME_STANDALONE_REGEX = re.compile(r"\b(2015|2017|2018|2021|2022|2024|2025|2026)\b")

SEMESTER_PATTERNS = [
    re.compile(r"\b([1-8])(?:st|nd|rd|th)?\s*[-_]?\s*(?:sem|semester)\b", re.IGNORECASE),
    re.compile(r"\b(?:sem|semester)\s*[-_:]?\s*([1-8])\b", re.IGNORECASE),
    re.compile(r"(?:^|[-_/])([1-8])(?:st|nd|rd|th)?[-_]sem(?:ester)?(?:$|[-_/])", re.IGNORECASE),
]

EXAM_MONTH_REGEX = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"[\s\-_/]*(20\d{2})\b",
    re.IGNORECASE,
)

# Ordered from most specific to most general
CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("handwritten_notes", ("handwritten", "hand written", "hand-written")),
    ("model_question_papers", ("model question paper", "model paper", "mqp", "model-paper", "sample paper")),
    ("previous_year_question_papers", ("previous year", "pyq", "past paper", "old question paper", "previous paper")),
    ("question_banks", ("question bank", "qb ", "question-bank")),
    ("important_questions", ("important question", "imp question", "imp qs", "expected question")),
    ("question_papers", ("question paper", "exam paper", "vtu paper", "qp ")),
    ("lab_programs", ("lab program", "lab code", "programming lab")),
    ("practical_records", ("practical record", "lab record", "record book")),
    ("lab_manuals", ("lab manual", "laboratory manual", "lab-manual", "/labs")),
    ("syllabus", ("syllabus", "course outline", "curriculum")),
    ("project_reports", ("project report", "report pdf", "dissertation")),
    ("projects", ("mini project", "major project", "final year project", "project idea")),
    ("circulars", ("circular", "official memo", "vtu memo")),
    ("vtu_notifications", ("notification", "announcement", "exam timetable", "time table")),
    ("internship_resources", ("internship", "intern ")),
    ("placement_preparation", ("placement", "aptitude", "interview prep", "roadmap", "career")),
    ("textbooks", ("textbook", "text book", "ebook", "e-book")),
    ("reference_materials", ("reference book", "reference material")),
    ("study_guides", ("study guide", "cheat sheet", "revision guide", "quick revision")),
    ("digital_notes", ("digital notes", "ppt", "slides", "presentation")),
    ("notes", ("notes", "module 1", "module 2", "module 3", "module 4", "module 5", "study material")),
    ("course_materials", ("course material", "handout", "lecture")),
]

BRANCH_ALIASES: list[tuple[str, str, tuple[str, ...]]] = [
    ("AI_ML", "Artificial Intelligence and Machine Learning", (r"\baiml\b", r"\bai\s*&\s*ml\b", r"\bai[-_\s]?ml\b", r"artificial intelligence and machine learning")),
    ("AI_DS", "Artificial Intelligence and Data Science", (r"\baids\b", r"\bai\s*&\s*ds\b", r"\bai[-_\s]?ds\b", r"artificial intelligence and data science")),
    ("CSD", "Computer Science and Design", (r"\bcsd\b", r"computer science and design")),
    ("ISE", "Information Science and Engineering", (r"\bise\b", r"information science")),
    ("CSE", "Computer Science and Engineering", (r"\bcse\b", r"computer science")),
    ("ECE", "Electronics and Communication Engineering", (r"\bece\b", r"electronics and communication")),
    ("EEE", "Electrical and Electronics Engineering", (r"\beee\b", r"electrical and electronics")),
    ("ME", "Mechanical Engineering", (r"\bmech(?:anical)?\b", r"mechanical engineering")),
    ("CV", "Civil Engineering", (r"\bcivil\b", r"civil engineering")),
    ("CY", "Cyber Security", (r"\bcyber\s*security\b", r"\bcybersecurity\b")),
    ("BT", "Biotechnology", (r"\bbiotech(?:nology)?\b",)),
    ("CH", "Chemical Engineering", (r"\bchemical engineering\b",)),
    ("AE", "Aeronautical Engineering", (r"\baeronautical\b",)),
    ("FIRST_YEAR", "First Year / Basic Sciences", (r"\b(?:1st|first)\s*[-_\s]?year\b", r"\bp[-_\s]?and[-_\s]?c[-_\s]?cycle\b", r"\bp[-_\s]?cycle\b", r"\bc[-_\s]?cycle\b", r"physics cycle", r"chemistry cycle")),
]

# Known VTU subject abbreviation expansions for query/title normalization
SUBJECT_ABBREVIATIONS: dict[str, str] = {
    "ml": "machine learning",
    "ai": "artificial intelligence",
    "dl": "deep learning",
    "dbms": "database management systems",
    "cn": "computer networks",
    "os": "operating systems",
    "dsa": "data structures and algorithms",
    "ds": "data structures",
    "daa": "design and analysis of algorithms",
    "se": "software engineering",
    "sepm": "software engineering and project management",
    "cd": "compiler design",
    "cg": "computer graphics",
    "cc": "cloud computing",
    "bda": "big data analytics",
    "iot": "internet of things",
    "cns": "cryptography and network security",
    "toc": "theory of computation",
    "atcd": "automata theory and compiler design",
    "dsp": "digital signal processing",
    "ddco": "digital design and computer organization",
    "coa": "computer organization and architecture",
    "mp": "microprocessors",
    "mc": "microcontrollers",
    "oops": "object oriented programming",
    "oop": "object oriented programming",
    "java": "object oriented programming with java",
    "math": "mathematics",
    "maths": "mathematics",
    "m1": "mathematics 1",
    "m2": "mathematics 2",
    "m3": "mathematics 3",
    "m4": "mathematics 4",
    "py": "python",
}

COMMON_SUBJECT_NAMES: tuple[str, ...] = (
    "Machine Learning",
    "Deep Learning",
    "Artificial Intelligence",
    "Database Management Systems",
    "Computer Networks",
    "Operating Systems",
    "Data Structures and Applications",
    "Data Structures and Algorithms",
    "Data Structures",
    "Design and Analysis of Algorithms",
    "Analysis and Design of Algorithms",
    "Software Engineering and Project Management",
    "Software Engineering",
    "Theory of Computation",
    "Automata Theory and Compiler Design",
    "Compiler Design",
    "Digital Design and Computer Organization",
    "Computer Organization and Architecture",
    "Digital Signal Processing",
    "Cryptography and Network Security",
    "Cloud Computing",
    "Big Data Analytics",
    "Internet of Things",
    "Computer Graphics",
    "Engineering Mathematics",
    "Object Oriented Programming with Java",
    "Object Oriented Programming",
    "Python Programming",
    "Web Technology",
    "Discrete Mathematical Structures",
    "Microcontrollers",
    "Embedded Systems",
    "Signals and Systems",
    "Control Systems",
    "Analog Electronics",
    "Power Electronics",
    "MongoDB",
    "Full Stack Development",
    "Cyber Security",
    "Parallel Computing",
    "Natural Language Processing",
    "Computer Vision",
    "Research Methodology",
)
