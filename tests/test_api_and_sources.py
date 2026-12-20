from app.sources.registry import get_adapter, list_adapters
from app.verification.verifier import classify_http_status


def test_all_six_source_adapters_registered():
    adapters = list_adapters()
    for slug in ("vtucircle", "vtusync", "vtugo", "vtuadda", "takeiteasyengineers", "vtunotesforall", "generic"):
        assert slug in adapters


def test_vtunotesforall_skips_html_sitemap():
    adapter = get_adapter("vtunotesforall", "https://vtunotesforall.in/")
    assert adapter.get_sitemap_urls() == []
    assert adapter.should_crawl_page("https://vtunotesforall.in/branch/cse")
    assert not adapter.should_crawl_page("https://vtunotesforall.in/private/secret")


def test_http_status_classification():
    assert classify_http_status(200, False) == "working"
    assert classify_http_status(200, True) == "redirected"
    assert classify_http_status(404, False) == "broken"
    assert classify_http_status(403, False) == "access_restricted"
    assert classify_http_status(503, False) == "temporarily_unavailable"
    assert classify_http_status(None, False) == "unknown"


def test_public_endpoints(client, seeded_resources):
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/sources").json()["count"] == 7
    assert client.get("/api/v1/branches").json()["count"] >= 10
    assert client.get("/api/v1/semesters").json()["count"] == 8
    assert client.get("/api/v1/schemes").json()["count"] >= 4
    assert client.get("/api/v1/categories").json()["count"] >= 15
    assert client.get("/api/v1/subjects").status_code == 200
    assert client.get("/api/v1/statistics").json()["indexed_resources"] == 5

    s = client.get("/api/v1/search?q=BIS701")
    assert s.status_code == 200
    data = s.json()
    assert data["total"] == 2
    rid = data["results"][0]["resource_id"]

    assert client.get(f"/api/v1/resources/{rid}").status_code == 200
    assert client.get(f"/api/v1/resources/{rid}/sources").json()["count"] >= 1
    assert client.get("/api/v1/openapi.json").status_code == 200


def test_admin_auth_required(client):
    assert client.get("/api/v1/admin/crawl-jobs").status_code == 401
    r = client.get("/api/v1/admin/crawl-jobs", headers={"X-API-Key": "test-admin-secret"})
    assert r.status_code == 200
    r2 = client.post("/api/v1/admin/reindex", headers={"Authorization": "Bearer test-admin-secret"})
    assert r2.status_code == 200


def test_suggest_ask_facets_cache_and_metrics(client, seeded_resources):
    # Facets + cache hit
    r1 = client.get("/api/v1/search?q=BIS701")
    assert r1.status_code == 200
    d1 = r1.json()
    assert "facets" in d1 and "source" in d1["facets"]
    assert d1["cache_hit"] is False
    r2 = client.get("/api/v1/search?q=BIS701")
    assert r2.json()["cache_hit"] is True

    # Autocomplete & Did-you-mean
    sg = client.get("/api/v1/suggest?q=BIS")
    assert sg.status_code == 200
    assert any("BIS701" in item["text"] for item in sg.json()["suggestions"])

    # Grounded citation Q&A
    ask = client.get("/api/v1/ask?q=BIS701+previous+papers")
    assert ask.status_code == 200
    ad = ask.json()
    assert ad["grounded"] is True
    assert len(ad["citations"]) >= 1
    assert "[1]" in ad["answer"]

    # Prometheus metrics
    m = client.get("/api/v1/metrics")
    assert m.status_code == 200
    assert "vtu_search_requests_total" in m.text
    assert "vtu_search_cache_hits_total" in m.text

