"""CLI to run permitted discovery and metadata extraction for one or all sources."""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.crawler.discovery import CrawlService
from app.db.base import Base
from app.db.models import Source
from app.db.seed import seed_all
from app.db.session import SessionLocal, engine


async def main() -> None:
    parser = argparse.ArgumentParser(description="Run VTU Academic Search crawler")
    parser.add_argument("--source", type=str, default=None, help="Specific source slug (or omit for all permitted)")
    parser.add_argument("--max-pages", type=int, default=8, help="Max pages per source for this run")
    parser.add_argument("--force", action="store_true", help="Force re-processing unchanged pages")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_all(db)
        if args.source:
            sources = db.query(Source).filter_by(slug=args.source).all()
        else:
            sources = db.query(Source).filter_by(enabled=True).order_by(Source.slug).all()

        service = CrawlService(db)
        for src in sources:
            if not src.policy or not src.policy.crawling_allowed:
                print(f"[SKIP] {src.name}: crawling not allowed by policy.")
                continue
            if src.policy.requires_js_rendering:
                print(f"[SKIP] {src.name}: requires Playwright JS rendering (set CRAWLER_ENABLE_PLAYWRIGHT=true).")
                continue
            print(f"[CRAWL] {src.name} ({src.base_url}), max_pages={args.max_pages}...")
            job = await service.run_source_crawl(src, max_pages=args.max_pages, force_refresh=args.force)
            print(
                f"  -> status={job.status} discovered={job.pages_discovered} "
                f"crawled={job.pages_crawled} found={job.resources_found} "
                f"indexed={job.resources_indexed} errors={job.errors_count}"
            )
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
