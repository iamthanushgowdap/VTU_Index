"""Quick live verification script against the real crawled database."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app


def main() -> None:
    with TestClient(app) as client:
        print("=== HEALTH ===")
        print(client.get("/api/v1/health").json())

        print("\n=== STATISTICS ===")
        stats = client.get("/api/v1/statistics").json()
        print(f"Sources: {stats['sources']} | Pages: {stats['discovered_pages']} | Resources: {stats['indexed_resources']} | Subjects: {stats['subjects']}")
        print(f"By source: {stats['resources_by_source']}")
        print(f"By status: {stats['resources_by_verification_status']}")

        for q in ["notes", "CSE 5th sem notes", "2022 scheme", "syllabus", "BEC502", "MongoDB"]:
            r = client.get("/api/v1/search", params={"q": q, "page_size": 3}).json()
            print(f"\n=== SEARCH: {q!r} | total={r['total']} | latency={r['latency_ms']}ms | sources={r['source_breakdown']} ===")
            if r.get("ambiguity_prompt"):
                print(f"  Ambiguity prompt: {r['ambiguity_prompt']}")
            for item in r["results"]:
                print(
                    f"  - [{item['original_website_name']}] {item['title']} | "
                    f"code={item['subject_code']} sem={item['semester']} scheme={item['scheme']} "
                    f"fmt={item['file_format']} status={item['verification_status']} score={item['relevance_score']}"
                )
                print(f"    URL: {item['original_resource_url']}")


if __name__ == "__main__":
    main()
