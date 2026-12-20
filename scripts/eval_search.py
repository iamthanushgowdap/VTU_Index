"""Adversarial Search Evaluation Benchmark (MRR, NDCG@10, Hit@1, Precision@5, Recall@10, p95).

Evaluates 50+ grounded queries across:
- exact subject codes
- subject names
- multi-character typo queries
- paraphrased / abbreviated queries
- filtered branch/semester natural-language queries

Compares keyword vs semantic (TF-IDF dual-space) vs hybrid (RRF) modes.
"""

import math
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.models import AcademicResource
from app.db.session import SessionLocal
from app.search.engine import SearchEngine


def _ndcg_at_k(returned_ids: list[str], relevant_ids: set[str], k: int = 10) -> float:
    dcg = 0.0
    for rank, rid in enumerate(returned_ids[:k], start=1):
        if rid in relevant_ids:
            dcg += 1.0 / math.log2(rank + 1)
    ideal_hits = min(len(relevant_ids), k)
    if ideal_hits == 0:
        return 0.0
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return dcg / idcg


def build_eval_suite(db) -> list[dict]:  # noqa: ANN001
    resources: list[AcademicResource] = db.query(AcademicResource).all()
    suite: list[dict] = []
    seen_q: set[str] = set()

    # 1. Exact subject codes (up to 18)
    for r in resources:
        if r.subject_code and r.subject_code not in seen_q:
            seen_q.add(r.subject_code)
            rel = {x.id for x in resources if x.subject_code == r.subject_code}
            suite.append({"query": r.subject_code, "type": "subject_code", "relevant_ids": rel})
            if len([s for s in suite if s["type"] == "subject_code"]) >= 18:
                break

    # 2. Subject names (up to 12)
    for r in resources:
        if r.subject_name and r.subject_name.lower() not in seen_q:
            target = r.subject_name.lower()
            seen_q.add(target)
            rel = {
                x.id
                for x in resources
                if (x.subject_name and target in x.subject_name.lower()) or target in (x.title or "").lower()
            }
            if rel:
                suite.append({"query": r.subject_name, "type": "subject_name", "relevant_ids": rel})
                if len([s for s in suite if s["type"] == "subject_name"]) >= 12:
                    break

    # 3. Typo & multi-typo queries
    typo_pairs = [
        ("mangodb", "mongodb"),
        ("machin lerning", "machine learning"),
        ("compter netwrks", "computer networks"),
        ("databse managment", "database"),
        ("syallbus", "syllabus"),
        ("queston bank", "question bank"),
        ("operatng systm", "operating system"),
        ("algoritm", "algorithm"),
        ("strenght of materals", "strength of materials"),
        ("artficial inteligence", "artificial intelligence"),
    ]
    for bad_q, real_tok in typo_pairs:
        rel = {
            x.id
            for x in resources
            if real_tok in (x.search_text or "").lower()
            or bad_q.replace(" ", "") in (x.search_text or "").lower().replace(" ", "")
        }
        if rel:
            suite.append({"query": bad_q, "type": "typo", "relevant_ids": rel})

    # 4. Abbreviated / paraphrased queries
    paraphrases = [
        ("DBMS notes", "database"),
        ("CN notes", "computer networks"),
        ("OS notes", "operating"),
        ("ML notes", "machine learning"),
        ("DSP notes", "digital signal"),
        ("question bank pdf", "question bank"),
        ("2022 scheme papers", "2022"),
    ]
    for pq, tok in paraphrases:
        rel = {x.id for x in resources if tok in (x.search_text or "").lower()}
        if rel:
            suite.append({"query": pq, "type": "paraphrase", "relevant_ids": rel})

    # 5. Filtered branch/semester NL queries
    for branch, sem in (
        ("CSE", 3), ("CSE", 4), ("CSE", 5), ("CSE", 6), ("CSE", 7),
        ("ISE", 3), ("ISE", 5), ("ISE", 6), ("ISE", 7),
        ("ECE", 3), ("ECE", 4), ("ECE", 5), ("ECE", 6),
        ("CV", 3), ("ME", 3), ("EEE", 3),
    ):
        q_str = f"{branch} {sem}th sem notes"
        rel = {x.id for x in resources if x.branch_code == branch and x.semester_number == sem}
        if rel:
            suite.append({"query": q_str, "type": "filtered_nl", "relevant_ids": rel})

    return suite


def evaluate_mode(engine: SearchEngine, suite: list[dict], mode: str) -> dict:
    rrs, ndcgs, hit1, p5s, r10s, latencies = [], [], [], [], [], []
    for case in suite:
        res = engine.search(case["query"], search_mode=mode, page_size=10, log_analytics=False, use_cache=False)
        latencies.append(res["latency_ms"])
        ret = [item["resource_id"] for item in res["results"]]
        rel = case["relevant_ids"]

        rr = 0.0
        for rank, rid in enumerate(ret, start=1):
            if rid in rel:
                rr = 1.0 / rank
                break
        rrs.append(rr)
        ndcgs.append(_ndcg_at_k(ret, rel, k=10))
        hit1.append(1.0 if ret and ret[0] in rel else 0.0)
        top5 = ret[:5]
        p5s.append(sum(1 for rid in top5 if rid in rel) / max(1, min(5, len(top5) or 1)))
        r10s.append(sum(1 for rid in ret[:10] if rid in rel) / max(1, len(rel)))

    lat_s = sorted(latencies)
    p95 = lat_s[min(len(lat_s) - 1, int(0.95 * len(lat_s)))]
    return {
        "mode": mode,
        "queries": len(suite),
        "mrr": round(statistics.mean(rrs), 4),
        "ndcg_at_10": round(statistics.mean(ndcgs), 4),
        "hit_at_1": round(statistics.mean(hit1), 4),
        "precision_at_5": round(statistics.mean(p5s), 4),
        "recall_at_10": round(statistics.mean(r10s), 4),
        "median_ms": round(statistics.median(latencies), 2),
        "p95_ms": round(p95, 2),
    }


def main() -> None:
    db = SessionLocal()
    try:
        total_res = db.query(AcademicResource).count()
        suite = build_eval_suite(db)
        if not suite:
            print("No evaluation queries generated.")
            return

        engine = SearchEngine(db)
        engine.search("notes", search_mode="hybrid", log_analytics=False, use_cache=False)

        rows = [evaluate_mode(engine, suite, m) for m in ("keyword", "semantic", "hybrid")]

        print(f"\nEvaluated {len(suite)} adversarial queries against {total_res} real indexed resources:")
        for r in rows:
            print(
                f"  - {r['mode']:8s} | MRR={r['mrr']:.4f} | NDCG@10={r['ndcg_at_10']:.4f} | "
                f"Hit@1={r['hit_at_1']:.4f} | P@5={r['precision_at_5']:.4f} | R@10={r['recall_at_10']:.4f} | "
                f"median={r['median_ms']}ms | p95={r['p95_ms']}ms"
            )

        counts = {}
        for c in suite:
            counts[c["type"]] = counts.get(c["type"], 0) + 1

        md = [
            "# Search Evaluation Report (Adversarial Suite)",
            "",
            f"Evaluated **{len(suite)}** ground-truth queries against **{total_res}** real crawled VTU academic resources (cache disabled during timing).",
            "",
            "| Mode | MRR | NDCG@10 | Hit@1 | Precision@5 | Recall@10 | Median | p95 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for r in rows:
            md.append(
                f"| `{r['mode']}` | {r['mrr']:.4f} | {r['ndcg_at_10']:.4f} | {r['hit_at_1']:.4f} | "
                f"{r['precision_at_5']:.4f} | {r['recall_at_10']:.4f} | {r['median_ms']} ms | {r['p95_ms']} ms |"
            )
        md.extend([
            "",
            "## Query Mix",
            *[f"- `{k}`: {v}" for k, v in sorted(counts.items())],
            "",
            "Reproduce anytime with: `python scripts/eval_search.py`",
        ])
        Path("EVAL_REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
        print("\nSaved EVAL_REPORT.md")
    finally:
        db.close()


if __name__ == "__main__":
    main()
