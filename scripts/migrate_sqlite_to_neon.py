"""Fast bulk migration script to copy local SQLite data (vtu_search.db) into Neon PostgreSQL.

Uses chunked PostgreSQL INSERT ... ON CONFLICT DO UPDATE (500 rows/batch) instead of
slow row-by-row session.merge(), turning a 30+ minute sync into ~10-20 seconds.

Usage:
    set "DATABASE_URL=postgresql://USER:PASS@HOST.neon.tech/neondb?sslmode=require"
    python scripts/migrate_sqlite_to_neon.py
"""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db.base import Base
from app.db import models  # noqa: F401
from app.db.session import _normalize_url

BATCH_SIZE = 500

ORDERED_TABLES = [
    models.Source,
    models.SourcePolicy,
    models.Branch,
    models.Semester,
    models.Scheme,
    models.ResourceCategory,
    models.Subject,
    models.DiscoveredPage,
    models.AcademicResource,
    models.ResourceURL,
    models.DuplicateRecord,
    models.ResourceVerificationHistory,
    models.CrawlJob,
    models.CrawlLog,
    models.SearchQuery,
    models.SearchAnalytics,
]


def main() -> None:
    t_start = time.perf_counter()
    sqlite_path = Path("vtu_search.db")
    if not sqlite_path.exists():
        print("ERROR: vtu_search.db not found in current directory.")
        sys.exit(1)

    target_url = os.getenv("NEON_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not target_url or target_url.startswith("sqlite"):
        print("ERROR: Set DATABASE_URL (or NEON_DATABASE_URL) to your Neon PostgreSQL URL first.")
        sys.exit(1)

    pg_url = _normalize_url(target_url)
    print(f"Source: sqlite:///{sqlite_path}")
    print(f"Target: {pg_url.split('@')[-1]}")
    print(f"Mode:   BULK UPSERT ({BATCH_SIZE} rows/batch)\n")

    src_engine = create_engine(f"sqlite:///{sqlite_path}", connect_args={"check_same_thread": False})
    dst_engine = create_engine(pg_url, pool_pre_ping=True)

    Base.metadata.create_all(bind=dst_engine)

    total_rows = 0
    with src_engine.connect() as src_conn, dst_engine.connect() as dst_conn:
        # Remove deprecated sources from Neon if present
        for old_slug in ("vtunotesforall", "vtu-easy"):
            dst_conn.execute(
                models.Source.__table__.delete().where(models.Source.__table__.c.slug == old_slug)
            )
        dst_conn.commit()

        for model in ORDERED_TABLES:
            table = model.__table__
            t0 = time.perf_counter()
            rows = src_conn.execute(select(table)).mappings().all()
            if not rows:
                continue

            pk_cols = [c.name for c in table.primary_key.columns]
            non_pk_cols = [c.name for c in table.columns if c.name not in pk_cols]

            for i in range(0, len(rows), BATCH_SIZE):
                chunk = [dict(r) for r in rows[i : i + BATCH_SIZE]]
                try:
                    stmt = pg_insert(table).values(chunk)
                    if non_pk_cols:
                        stmt = stmt.on_conflict_do_update(
                            index_elements=pk_cols,
                            set_={col: stmt.excluded[col] for col in non_pk_cols},
                        )
                    else:
                        stmt = stmt.on_conflict_do_nothing(index_elements=pk_cols)
                    dst_conn.execute(stmt)
                    dst_conn.commit()
                except Exception:
                    dst_conn.rollback()
                    # Fallback if a secondary unique constraint conflicts
                    stmt = pg_insert(table).values(chunk).on_conflict_do_nothing()
                    dst_conn.execute(stmt)
                    dst_conn.commit()

            total_rows += len(rows)
            print(f"  [OK] {table.name:30s}: {len(rows):6d} rows ({time.perf_counter() - t0:.2f}s)")

    print(f"\nDone! Synced {total_rows} rows in {time.perf_counter() - t_start:.2f}s.")


if __name__ == "__main__":
    main()
