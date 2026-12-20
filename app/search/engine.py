"""Unified academic search engine: keyword, semantic (TF-IDF), neural (optional), hybrid RRF, facets, cache, metrics."""

import time
from collections import Counter
from sqlalchemy.orm import Session

from app.core.cache import get_search_cache
from app.core.config import get_settings
from app.core.metrics import get_metrics
from app.db.models import AcademicResource, SearchAnalytics, SearchQuery, Source
from app.search.neural import get_neural_retriever
from app.search.query_parser import ParsedQuery, parse_query_deterministic
from app.search.ranking import CATEGORY_PARENTS, DEFAULT_WEIGHTS, score_resource_explained
from app.search.semantic import get_semantic_retriever, reciprocal_rank_fusion


def _compute_facets(resources: list[AcademicResource]) -> dict[str, dict[str, int]]:
    branch_c: Counter[str] = Counter()
    sem_c: Counter[str] = Counter()
    scheme_c: Counter[str] = Counter()
    cat_c: Counter[str] = Counter()
    fmt_c: Counter[str] = Counter()
    src_c: Counter[str] = Counter()

    for r in resources:
        if r.branch_code:
            branch_c[r.branch_code] += 1
        if r.semester_number is not None:
            sem_c[str(r.semester_number)] += 1
        if r.scheme_year:
            scheme_c[r.scheme_year] += 1
        cat_c[r.category_slug] += 1
        fmt_c[r.document_format] += 1
        src_c[r.primary_source_name] += 1

    return {
        "branch": dict(branch_c.most_common()),
        "semester": dict(sorted(sem_c.items(), key=lambda x: int(x[0]))),
        "scheme": dict(sorted(scheme_c.items())),
        "category": dict(cat_c.most_common()),
        "file_format": dict(fmt_c.most_common()),
        "source": dict(src_c.most_common()),
    }


class SearchEngine:
    """Executes multi-source academic searches with filtering, hybrid RRF, facets, cache, and metrics."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.retriever = get_semantic_retriever()
        self.neural = get_neural_retriever()
        self.cache = get_search_cache()
        self.metrics = get_metrics()

    def search(
        self,
        query: str,
        branch: str | None = None,
        semester: int | None = None,
        scheme: str | None = None,
        category: str | None = None,
        source_slug: str | None = None,
        document_format: str | None = None,
        include_broken: bool = True,
        search_mode: str = "hybrid",  # keyword | semantic | neural | hybrid
        page: int = 1,
        page_size: int = 20,
        parsed_override: ParsedQuery | None = None,
        ai_used: bool = False,
        ai_provider: str | None = None,
        log_analytics: bool = True,
        use_cache: bool = True,
    ) -> dict:
        t0 = time.perf_counter()
        mode = (search_mode or "hybrid").lower()
        if mode not in ("keyword", "semantic", "neural", "hybrid"):
            mode = "hybrid"

        parsed = parsed_override or parse_query_deterministic(query)

        cache_key = self.cache.make_key({
            "q": parsed.normalized_query,
            "branch": branch,
            "semester": semester,
            "scheme": scheme,
            "category": category,
            "source": source_slug,
            "format": document_format,
            "include_broken": include_broken,
            "mode": mode,
            "page": page,
            "page_size": page_size,
            "ai_used": ai_used,
        })
        if use_cache:
            cached = self.cache.get(cache_key)
            if cached is not None:
                elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                cached["cache_hit"] = True
                cached["latency_ms"] = elapsed
                self.metrics.record_search(mode, elapsed, cached.get("total", 0), cache_hit=True)
                return cached

        eff_branch = branch.upper() if branch else parsed.branch
        eff_sem = semester if semester is not None else parsed.semester
        eff_scheme = scheme if scheme else parsed.scheme

        q = self.db.query(AcademicResource)

        if source_slug:
            src = self.db.query(Source).filter_by(slug=source_slug).first()
            if not src:
                resp = self._empty_response(query, parsed, mode, page, page_size, t0, ai_used, ai_provider)
                self.metrics.record_search(mode, resp["latency_ms"], 0, cache_hit=False)
                return resp
            q = q.filter(AcademicResource.primary_source_id == src.id)

        if eff_branch:
            q = q.filter(AcademicResource.branch_code == eff_branch)
        if eff_sem is not None:
            q = q.filter(AcademicResource.semester_number == eff_sem)
        if eff_scheme:
            q = q.filter(AcademicResource.scheme_year == eff_scheme)
        if document_format:
            q = q.filter(AcademicResource.document_format == document_format.lower())
        if not include_broken:
            q = q.filter(AcademicResource.verification_status != "broken")

        if category:
            expanded_cats = {category}
            for child, parent in CATEGORY_PARENTS.items():
                if parent in expanded_cats:
                    expanded_cats.add(child)
            q = q.filter(AcademicResource.category_slug.in_(expanded_cats))

        all_filtered: list[AcademicResource] = q.limit(1000).all()
        if not all_filtered:
            resp = self._empty_response(query, parsed, mode, page, page_size, t0, ai_used, ai_provider)
            self.metrics.record_search(mode, resp["latency_ms"], 0, cache_hit=False)
            return resp

        source_rel = {s.id: s.reliability_score for s in self.db.query(Source).all()}
        res_by_id = {r.id: r for r in all_filtered}

        # 1. Keyword / structured rule scoring
        kw_scores: dict[str, float] = {}
        kw_breakdowns: dict[str, dict[str, float]] = {}
        has_topic_terms = bool(parsed.subject_code or parsed.keywords or parsed.expanded_terms)
        has_filter_terms = bool(parsed.branch or parsed.semester is not None or parsed.scheme or parsed.resource_types)
        has_text_terms = has_topic_terms

        for res in all_filtered:
            sc, bd = score_resource_explained(
                res,
                parsed,
                source_reliability=source_rel.get(res.primary_source_id, 0.75),
                weights=DEFAULT_WEIGHTS,
            )
            if has_topic_terms:
                # Require an actual topic/code match — never return unrelated subjects
                # solely because their category is "notes" or "syllabus".
                topic_signal = any(
                    k in bd
                    for k in (
                        "exact_subject_code",
                        "subject_code_partial",
                        "subject_name",
                        "title_keywords",
                        "description_keywords",
                        "fuzzy_typo",
                        "exact_phrase",
                    )
                )
                if not topic_signal:
                    continue
            elif has_filter_terms:
                filter_signal = any(k in bd for k in ("branch", "semester", "scheme", "category"))
                if not filter_signal:
                    continue
            kw_scores[res.id] = sc
            kw_breakdowns[res.id] = bd

        kw_ranked = sorted(
            kw_scores.keys(),
            key=lambda rid: (-kw_scores[rid], -(res_by_id[rid].metadata_confidence or 0.0), res_by_id[rid].title),
        )

        # 2. Dual-space TF-IDF semantic scoring
        # When specific topic keywords exist (e.g. "mongodb"), use the topic query so generic
        # words like "study material" don't pull in unrelated subjects like "Strength of Materials".
        sem_scores: dict[str, float] = {}
        sem_ranked: list[str] = []
        if mode in ("semantic", "hybrid") and self.retriever.available:
            if has_topic_terms:
                sem_parts = [parsed.subject_code or "", *parsed.keywords, *parsed.expanded_terms]
                sem_query = " ".join(p for p in sem_parts if p)
                sem_min = 0.14
            else:
                sem_query = query
                sem_min = 0.05
            sem_scores = self.retriever.score_candidates(sem_query, all_filtered, min_score=sem_min)
            sem_ranked = list(sem_scores.keys())

        # 3. Optional dense neural embeddings scoring (all-MiniLM-L6-v2)
        neural_scores: dict[str, float] = {}
        neural_ranked: list[str] = []
        if mode in ("neural", "hybrid") and self.neural.enabled:
            neural_scores = self.neural.score_candidates(query, all_filtered)
            neural_ranked = list(neural_scores.keys())

        # 4. Combine according to search_mode
        final_scored: list[tuple[float, str, dict[str, float]]] = []
        if mode == "keyword":
            for rid in kw_ranked:
                if has_text_terms and kw_scores[rid] < 14.0:
                    continue
                final_scored.append((round(kw_scores[rid], 4), rid, kw_breakdowns[rid]))
        elif mode == "semantic":
            for rid in sem_ranked:
                bd = dict(kw_breakdowns.get(rid, {}))
                bd["semantic_cosine"] = round(sem_scores[rid], 4)
                final_scored.append((round(sem_scores[rid] * 100.0, 4), rid, bd))
        elif mode == "neural":
            for rid in neural_ranked:
                bd = dict(kw_breakdowns.get(rid, {}))
                bd["neural_cosine"] = round(neural_scores[rid], 4)
                final_scored.append((round(neural_scores[rid] * 100.0, 4), rid, bd))
        else:
            kw_filtered = [rid for rid in kw_ranked if (not has_text_terms or kw_scores[rid] >= 14.0)]
            lists: list[list[str]] = [kw_filtered]
            weights: list[float] = [1.35]
            if sem_ranked:
                lists.append(sem_ranked)
                weights.append(1.0)
            if neural_ranked:
                lists.append(neural_ranked)
                weights.append(1.2)

            if len(lists) == 1:
                for rid in kw_filtered:
                    final_scored.append((round(kw_scores[rid], 4), rid, kw_breakdowns[rid]))
            else:
                rrf = reciprocal_rank_fusion(lists, weights=weights, k=60)
                for rid, rrf_val in rrf.items():
                    kw_sc = kw_scores.get(rid, 0.0)
                    sem_sc = sem_scores.get(rid, 0.0)
                    neu_sc = neural_scores.get(rid, 0.0)
                    res_obj = res_by_id[rid]
                    avail_adj = 0.0
                    if res_obj.verification_status == "broken":
                        avail_adj = -20.0
                    elif res_obj.verification_status == "access_restricted":
                        avail_adj = -10.0
                    elif res_obj.verification_status == "working":
                        avail_adj = 4.0

                    exact_boost = 50.0 if "exact_subject_code" in kw_breakdowns.get(rid, {}) else 0.0
                    hybrid_score = round(
                        (rrf_val * 1000.0) + (sem_sc * 18.0) + (neu_sc * 20.0) + (kw_sc * 0.25) + avail_adj + exact_boost,
                        4,
                    )

                    bd = dict(kw_breakdowns.get(rid, {}))
                    if sem_sc:
                        bd["semantic_cosine"] = round(sem_sc, 4)
                    if neu_sc:
                        bd["neural_cosine"] = round(neu_sc, 4)
                    bd["rrf_fusion"] = round(rrf_val * 1000.0, 3)
                    final_scored.append((hybrid_score, rid, bd))

                final_scored.sort(
                    key=lambda item: (-item[0], -(res_by_id[item[1]].metadata_confidence or 0.0), res_by_id[item[1]].title)
                )

        # Deduplicate repeated button/PDF rows that all link back to the same source webpage,
        # preferring the actual HTML page title over generic "Download PDF" anchor text.
        deduped_scored: list[tuple[float, str, dict[str, float]]] = []
        best_by_page: dict[tuple[str, str], tuple[int, bool]] = {}  # (source_id, page_url) -> (idx, is_html)
        for item in final_scored:
            sc_val, rid, bd = item
            robj = res_by_id[rid]
            page_key = (robj.primary_source_id, (robj.original_url or "").rstrip("/").lower())
            is_html = robj.document_format == "html"
            if page_key not in best_by_page:
                best_by_page[page_key] = (len(deduped_scored), is_html)
                deduped_scored.append(item)
            else:
                prev_idx, prev_is_html = best_by_page[page_key]
                # Replace a generic "Download PDF" row with the proper HTML page entry
                if is_html and not prev_is_html:
                    prev_sc = deduped_scored[prev_idx][0]
                    deduped_scored[prev_idx] = (max(sc_val, prev_sc), rid, bd)
                    best_by_page[page_key] = (prev_idx, True)

        final_scored = deduped_scored
        matched_resources = [res_by_id[rid] for _, rid, _ in final_scored]
        facets = _compute_facets(matched_resources)

        total = len(final_scored)
        start = (page - 1) * page_size
        page_items = final_scored[start : start + page_size]

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        if log_analytics:
            sq = SearchQuery(
                raw_query=query[:1000],
                normalized_query=parsed.normalized_query[:1000],
                parsed_params=parsed.to_dict(),
                ai_used=ai_used,
                ai_provider=ai_provider,
                result_count=total,
                latency_ms=latency_ms,
                search_context={
                    "branch": eff_branch,
                    "semester": eff_sem,
                    "scheme": eff_scheme,
                    "category": category,
                    "source": source_slug,
                    "search_mode": mode,
                },
            )
            self.db.add(sq)
            self.db.flush()
            self.db.add(
                SearchAnalytics(
                    query_id=sq.id,
                    event_type="zero_results" if total == 0 else "search",
                    payload={"query": parsed.normalized_query, "total": total, "mode": mode},
                )
            )
            self.db.commit()

        results = []
        for sc, rid, bd in page_items:
            res = res_by_id[rid]
            results.append(
                {
                    "resource_id": res.id,
                    "title": res.title,
                    "subject": res.subject_name,
                    "subject_code": res.subject_code,
                    "branch": res.branch_code,
                    "semester": res.semester_number,
                    "scheme": res.scheme_year,
                    "resource_category": res.category_slug,
                    "short_description": (res.description or "")[:280] or None,
                    "file_format": res.document_format,
                    "original_website_name": res.primary_source_name,
                    "original_website_url": res.primary_source_url,
                    "original_resource_url": res.original_url,
                    "original_document_url": res.document_url,
                    "verification_status": res.verification_status,
                    "last_verified_date": res.last_verified_at.isoformat() if res.last_verified_at else None,
                    "metadata_confidence": res.metadata_confidence,
                    "relevance_score": sc,
                    "score_breakdown": bd,
                }
            )

        response = {
            "query": query,
            "search_mode": mode,
            "semantic_available": self.retriever.available,
            "neural_status": self.neural.status(),
            "cache_hit": False,
            "interpreted_query": parsed.to_dict(),
            "ai_used": ai_used,
            "ai_provider": ai_provider,
            "ambiguity_prompt": parsed.ambiguity_prompt,
            "total": total,
            "page": page,
            "page_size": page_size,
            "latency_ms": latency_ms,
            "source_breakdown": facets["source"],
            "facets": facets,
            "results": results,
        }
        if use_cache:
            self.cache.set(cache_key, response)
        self.metrics.record_search(mode, latency_ms, total, cache_hit=False)
        return response

    def _empty_response(
        self,
        query: str,
        parsed: ParsedQuery,
        mode: str,
        page: int,
        page_size: int,
        t0: float,
        ai_used: bool,
        ai_provider: str | None,
    ) -> dict:
        return {
            "query": query,
            "search_mode": mode,
            "semantic_available": self.retriever.available,
            "neural_status": self.neural.status(),
            "cache_hit": False,
            "interpreted_query": parsed.to_dict(),
            "ai_used": ai_used,
            "ai_provider": ai_provider,
            "ambiguity_prompt": parsed.ambiguity_prompt,
            "total": 0,
            "page": page,
            "page_size": page_size,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "source_breakdown": {},
            "facets": {"branch": {}, "semester": {}, "scheme": {}, "category": {}, "file_format": {}, "source": {}},
            "results": [],
        }
