"""CLI to run a batch of resource URL availability checks."""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal
from app.verification.verifier import URLVerifier


async def main() -> None:
    parser = argparse.ArgumentParser(description="Verify indexed resource URLs")
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()

    db = SessionLocal()
    try:
        result = await URLVerifier().verify_batch(db, limit=args.limit)
        print(f"Verification complete: {result}")
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
