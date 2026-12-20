"""One-command migration script to copy local SQLite data (vtu_search.db) into Neon PostgreSQL.

Usage:
    $env:DATABASE_URL="postgresql://USER:PASS@HOST.neon.tech/neondb?sslmode=require"
    python scripts/migrate_sqlite_to_neon.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db import models  # noqa: F401
from app.db.session import _normalize_url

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

    src_engine = create_engine(f"sqlite:///{sqlite_path}", connect_args={"check_same_thread": False})
    dst_engine = create_engine(pg_url, pool_pre_ping=True)

    # Ensure tables exist on target (recommended: run `alembic upgrade head` first)
    Base.metadata.create_all(bind=dst_engine)

    SrcSession = sessionmaker(bind=src_engine)
    DstSession = sessionmaker(bind=dst_engine)

    src_db = SrcSession()
    dst_db = DstSession()
    try:
        for model in ORDERED_TABLES:
            rows = src_db.query(model).all()
            if not rows:
                continue
            cols = [c.name for c in model.__table__.columns]
            inserted = 0
            for row in rows:
                data = {col: getattr(row, col) for col in cols}
                dst_db.merge(model(**data))
                inserted += 1
            dst_db.commit()
            print(f"  [OK] {model.__tablename__}: {inserted} rows synced")
        print("\nMigration to Neon PostgreSQL completed successfully!")
    finally:
        src_db.close()
        dst_db.close()


if __name__ == "__main__":
    main()
