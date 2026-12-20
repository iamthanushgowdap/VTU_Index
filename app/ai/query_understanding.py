"""AI query understanding service merging optional LLM output with deterministic parsing."""

from app.ai.base import LLMProvider
from app.ai.providers import get_llm_provider
from app.search.query_parser import ParsedQuery, parse_query_deterministic


class QueryUnderstandingService:
    """Converts natural-language queries to structured search parameters.

    Always succeeds even when no LLM is configured or when an LLM fails.
    """

    def __init__(self, provider: LLMProvider | None = None) -> None:
        self.provider = provider or get_llm_provider()

    async def understand(self, raw_query: str, use_ai: bool = True) -> tuple[ParsedQuery, bool, str | None]:
        parsed = parse_query_deterministic(raw_query)
        if not use_ai or self.provider.name == "none" or not raw_query.strip():
            return parsed, False, None

        ai_data = await self.provider.parse_academic_query(raw_query)
        if not isinstance(ai_data, dict):
            return parsed, False, None

        # Merge AI interpretations conservatively without overwriting high-confidence deterministic hits
        if not parsed.branch and isinstance(ai_data.get("branch"), str):
            parsed.branch = ai_data["branch"].upper()
        if parsed.semester is None and isinstance(ai_data.get("semester"), int) and 1 <= ai_data["semester"] <= 8:
            parsed.semester = ai_data["semester"]
        if not parsed.scheme and isinstance(ai_data.get("scheme"), str):
            parsed.scheme = ai_data["scheme"]
        if not parsed.subject_code and isinstance(ai_data.get("subject_code"), str):
            parsed.subject_code = ai_data["subject_code"].upper()
        if not parsed.subject and isinstance(ai_data.get("subject"), str):
            parsed.subject = ai_data["subject"]
        if isinstance(ai_data.get("resource_types"), list):
            for rt in ai_data["resource_types"]:
                if isinstance(rt, str) and rt not in parsed.resource_types:
                    parsed.resource_types.append(rt)
        if isinstance(ai_data.get("expanded_terms"), list):
            for term in ai_data["expanded_terms"]:
                if isinstance(term, str) and term.lower() not in parsed.expanded_terms:
                    parsed.expanded_terms.append(term.lower())
        if not parsed.ambiguity_prompt and isinstance(ai_data.get("ambiguity_prompt"), str):
            parsed.ambiguity_prompt = ai_data["ambiguity_prompt"]

        return parsed, True, self.provider.name
