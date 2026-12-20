"""Configurable LLM provider implementations (no mandatory paid API dependency)."""

import json
import logging
import httpx

from app.ai.base import LLMProvider
from app.core.config import get_settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a query-understanding parser for a VTU (Visvesvaraya Technological University) academic search engine.
Extract ONLY structured search filters as strict JSON. Do NOT invent documents, URLs, or facts.
Allowed keys:
- branch: string or null (e.g., "CSE", "ISE", "ECE", "EEE", "ME", "CV", "AI_ML", "AI_DS")
- semester: integer 1..8 or null
- scheme: string year or null (e.g., "2018", "2021", "2022", "2025")
- subject_code: string or null (e.g., "BIS701", "BCS502")
- subject: string or null (e.g., "Machine Learning")
- resource_types: array of category slugs (e.g., "notes", "handwritten_notes", "previous_year_question_papers", "model_question_papers", "question_banks", "lab_manuals", "syllabus", "textbooks")
- expanded_terms: array of synonyms/abbreviations
- ambiguity_prompt: short question string or null if clear
Respond with ONLY a valid JSON object."""


class NoOpProvider(LLMProvider):
    """Default zero-cost provider; relies on deterministic query parsing."""
    name = "none"

    async def parse_academic_query(self, query: str) -> dict | None:
        return None


class OllamaProvider(LLMProvider):
    """Local Ollama LLM provider (e.g., llama3.2, qwen2.5)."""
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    async def parse_academic_query(self, query: str) -> dict | None:
        payload = {
            "model": self.model,
            "prompt": f"{SYSTEM_PROMPT}\n\nQuery: {query}",
            "stream": False,
            "format": "json",
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(f"{self.base_url}/api/generate", json=payload)
                r.raise_for_status()
                text = r.json().get("response", "")
                return json.loads(text)
        except Exception as exc:
            logger.warning("Ollama provider failed, falling back to deterministic parser: %s", exc)
            return None


class OpenAICompatibleProvider(LLMProvider):
    """Any OpenAI-compatible HTTP endpoint (self-hosted vLLM, Groq, OpenAI, etc.)."""
    name = "openai_compatible"

    def __init__(self, base_url: str, model: str, api_key: str, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    async def parse_academic_query(self, query: str) -> dict | None:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": query},
            ],
            "temperature": 0.0,
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(f"{self.base_url}/v1/chat/completions", headers=headers, json=payload)
                r.raise_for_status()
                content = r.json()["choices"][0]["message"]["content"]
                return json.loads(content)
        except Exception as exc:
            logger.warning("OpenAI-compatible provider failed, falling back to deterministic parser: %s", exc)
            return None


def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    prov = (settings.AI_PROVIDER or "none").lower()
    if prov == "ollama":
        return OllamaProvider(settings.AI_BASE_URL, settings.AI_MODEL, settings.AI_TIMEOUT_SECONDS)
    if prov == "openai_compatible":
        return OpenAICompatibleProvider(
            settings.AI_BASE_URL, settings.AI_MODEL, settings.AI_API_KEY, settings.AI_TIMEOUT_SECONDS
        )
    return NoOpProvider()
