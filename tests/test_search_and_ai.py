import pytest
from app.ai.base import LLMProvider
from app.ai.query_understanding import QueryUnderstandingService
from app.search.engine import SearchEngine
from app.search.query_parser import parse_query_deterministic


def test_deterministic_parser_complex_query():
    pq = parse_query_deterministic("Give me ISE 6th sem machine learning notes for 2022 scheme")
    assert pq.branch == "ISE"
    assert pq.semester == 6
    assert pq.scheme == "2022"
    assert "notes" in pq.resource_types


def test_deterministic_parser_subject_code():
    pq = parse_query_deterministic("Find all previous papers for BIS701")
    assert pq.subject_code == "BIS701"
    assert "previous_year_question_papers" in pq.resource_types
    assert pq.intent == "exact_code"


def test_deterministic_parser_ambiguity():
    pq = parse_query_deterministic("notes")
    assert pq.intent == "ambiguous"
    assert pq.ambiguity_prompt is not None


def test_search_exact_code_ranks_working_above_broken(db_session, seeded_resources):
    engine = SearchEngine(db_session)
    res = engine.search("BIS701")
    assert res["total"] == 2
    assert res["results"][0]["verification_status"] == "working"
    assert res["results"][1]["verification_status"] == "broken"
    assert res["results"][0]["relevance_score"] > res["results"][1]["relevance_score"]


def test_search_abbreviation_expansion(db_session, seeded_resources):
    engine = SearchEngine(db_session)
    res = engine.search("DBMS lab manual")
    assert res["total"] >= 1
    assert res["results"][0]["subject_code"] == "BCSL404"


def test_search_filters_multi_source(db_session, seeded_resources):
    engine = SearchEngine(db_session)
    res = engine.search("notes", scheme="2022")
    assert res["total"] >= 2
    assert len(res["source_breakdown"]) >= 2


class _MockLLMProvider(LLMProvider):
    name = "mock"

    async def parse_academic_query(self, query: str) -> dict | None:
        return {"branch": "ISE", "semester": 6, "expanded_terms": ["ml"]}


class _FailingLLMProvider(LLMProvider):
    name = "failing"

    async def parse_academic_query(self, query: str) -> dict | None:
        return None


@pytest.mark.asyncio
async def test_ai_query_understanding_merge_and_fallback():
    svc = QueryUnderstandingService(provider=_MockLLMProvider())
    parsed, used, prov = await svc.understand("machine learning")
    assert used is True and prov == "mock"
    assert parsed.branch == "ISE"
    assert parsed.semester == 6

    svc_fail = QueryUnderstandingService(provider=_FailingLLMProvider())
    parsed2, used2, prov2 = await svc_fail.understand("BIS701 papers")
    assert used2 is False and prov2 is None
    assert parsed2.subject_code == "BIS701"


def test_score_breakdown_and_search_modes(db_session, seeded_resources):
    from app.search.semantic import reciprocal_rank_fusion

    rrf = reciprocal_rank_fusion([["a", "b"], ["b", "c"]], weights=[1.0, 1.0], k=60)
    assert rrf["b"] > rrf["a"] and rrf["b"] > rrf["c"]

    engine = SearchEngine(db_session)
    for mode in ("keyword", "semantic", "hybrid"):
        res = engine.search("BIS701", search_mode=mode)
        assert res["search_mode"] == mode
        assert res["total"] >= 1
        assert "score_breakdown" in res["results"][0]
        assert isinstance(res["results"][0]["score_breakdown"], dict)
    hyb = engine.search("BIS701", search_mode="hybrid")
    assert hyb["results"][0]["verification_status"] == "working"
    assert "rrf_fusion" in hyb["results"][0]["score_breakdown"]

