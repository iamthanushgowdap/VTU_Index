"""Deterministic natural-language academic query parser (no LLM required)."""

import re
from dataclasses import dataclass, field

from app.classifier.normalizer import normalize_subject_code, normalize_text
from app.classifier.patterns import (
    BRANCH_ALIASES,
    CATEGORY_RULES,
    SCHEME_REGEX,
    SCHEME_STANDALONE_REGEX,
    SEMESTER_PATTERNS,
    SUBJECT_ABBREVIATIONS,
    SUBJECT_CODE_BLACKLIST,
    SUBJECT_CODE_REGEX,
)

STOP_WORDS = {
    "give", "me", "find", "all", "the", "for", "and", "of", "in", "on", "to",
    "with", "vtu", "scheme", "sem", "semester", "please", "show", "get", "need",
    "want", "i", "a", "an", "is", "are", "from", "by", "pdf", "download",
    # Generic academic request words (already captured in resource_types)
    "study", "material", "materials", "resource", "resources", "notes", "note",
    "paper", "papers", "question", "questions", "previous", "year", "pyq",
    "model", "handwritten", "digital", "doc", "docs", "document", "documents",
}


@dataclass
class ParsedQuery:
    raw_query: str
    normalized_query: str
    subject_code: str | None = None
    subject: str | None = None
    branch: str | None = None
    semester: int | None = None
    scheme: str | None = None
    resource_types: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    expanded_terms: list[str] = field(default_factory=list)
    is_exact_phrase: bool = False
    phrase: str | None = None
    intent: str = "resource_search"  # exact_code | filtered_search | resource_search | ambiguous
    ambiguity_prompt: str | None = None

    def to_dict(self) -> dict:
        return {
            "subject_code": self.subject_code,
            "subject": self.subject,
            "branch": self.branch,
            "semester": self.semester,
            "scheme": self.scheme,
            "resource_types": self.resource_types,
            "keywords": self.keywords,
            "expanded_terms": self.expanded_terms,
            "intent": self.intent,
            "ambiguity_prompt": self.ambiguity_prompt,
        }


def parse_query_deterministic(raw_query: str) -> ParsedQuery:
    raw = (raw_query or "").strip()
    pq = ParsedQuery(raw_query=raw, normalized_query=normalize_text(raw))
    if not raw:
        pq.intent = "ambiguous"
        pq.ambiguity_prompt = "Please enter a subject code, subject name, branch, or semester to search."
        return pq

    # Exact phrase detection
    phrase_match = re.search(r'"([^"]+)"', raw)
    if phrase_match:
        pq.is_exact_phrase = True
        pq.phrase = phrase_match.group(1).strip()

    low = raw.lower()

    # 1. Subject code
    for m in SUBJECT_CODE_REGEX.finditer(raw):
        cand = normalize_subject_code(m.group(1))
        if cand and cand not in SUBJECT_CODE_BLACKLIST and sum(c.isdigit() for c in cand) >= 2:
            pq.subject_code = cand
            break

    # 2. Scheme
    sm = SCHEME_REGEX.search(raw)
    if sm:
        pq.scheme = sm.group(1)
    else:
        sm2 = SCHEME_STANDALONE_REGEX.search(raw)
        if sm2 and sm2.group(1) in ("2015", "2017", "2018", "2021", "2022", "2025"):
            pq.scheme = sm2.group(1)

    # 3. Semester
    for pat in SEMESTER_PATTERNS:
        m = pat.search(raw)
        if m:
            pq.semester = int(m.group(1))
            break

    # 4. Branch
    for code, _dept, patterns in BRANCH_ALIASES:
        if any(re.search(pat, low, re.IGNORECASE) for pat in patterns):
            pq.branch = code
            break

    # 5. Resource categories (collect all distinct matches for multi-intent queries)
    matched_cats: list[str] = []
    for slug, keywords in CATEGORY_RULES:
        if any(k in low for k in keywords):
            if slug not in matched_cats:
                matched_cats.append(slug)
    pq.resource_types = matched_cats[:4]

    # 6. Keywords & abbreviation expansion
    tokens = normalize_text(raw).split()
    keywords: list[str] = []
    expanded: list[str] = []
    for tok in tokens:
        if tok in STOP_WORDS:
            continue
        if pq.subject_code and tok == pq.subject_code.lower():
            continue
        if pq.scheme and tok == pq.scheme:
            continue
        if tok.endswith(("st", "nd", "rd", "th")) and tok[:-2].isdigit():
            continue
        if tok.isdigit() and pq.semester and int(tok) == pq.semester:
            continue
        keywords.append(tok)
        if tok in SUBJECT_ABBREVIATIONS:
            exp = SUBJECT_ABBREVIATIONS[tok]
            if exp not in expanded:
                expanded.append(exp)
            if not pq.subject:
                pq.subject = exp.title()

    pq.keywords = keywords
    pq.expanded_terms = expanded

    # Intent & ambiguity check
    non_generic = [t for t in tokens if t not in ("vtu", "give", "me", "find", "all", "the", "for")]
    if pq.subject_code:
        pq.intent = "exact_code"
    elif (
        not pq.branch
        and pq.semester is None
        and not pq.scheme
        and len(non_generic) == 1
        and non_generic[0] in ("notes", "papers", "paper", "syllabus", "lab", "books", "book")
    ):
        pq.intent = "ambiguous"
        pq.ambiguity_prompt = (
            f"Could you specify a subject name, subject code, branch, or semester for '{non_generic[0]}'?"
        )
    elif pq.branch or pq.semester or pq.scheme or pq.resource_types:
        pq.intent = "filtered_search"
    else:
        pq.intent = "resource_search"

    return pq
