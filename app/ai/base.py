"""Abstract provider interface for LLM query understanding."""

from abc import ABC, abstractmethod


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def parse_academic_query(self, query: str) -> dict | None:
        """Convert a natural-language academic query into structured JSON filters.

        Must NEVER fabricate document URLs, subjects, or papers.
        Returns None on failure so callers cleanly fall back to deterministic parsing.
        """
