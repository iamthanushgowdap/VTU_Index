"""Text normalization helpers for academic titles, subjects, and codes."""

import re


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    s = text.lower()
    s = re.sub(r"[^a-z0-9\s]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def normalize_subject_code(code: str | None) -> str | None:
    if not code:
        return None
    cleaned = re.sub(r"[^A-Za-z0-9]", "", code).upper()
    return cleaned if cleaned else None


def normalize_title(title: str | None) -> str:
    if not title:
        return ""
    # Strip common trailing site branding like " - VTU Circle", " | vtuadda"
    cleaned = re.split(r"\s+(?:\||»|–|-)\s+(?:vtu\s*circle|vtu\s*sync|vtugo|vtu\s*adda|tie|take it easy engineers|vtu notes for all)\b", title, maxsplit=1, flags=re.IGNORECASE)[0]
    return normalize_text(cleaned)
