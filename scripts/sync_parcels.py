"""Sync parcel attributes from SQL Server into PostGIS.

Usage:
    python -m scripts.sync_parcels                       # default DB from .env
    python -m scripts.sync_parcels --database MUNI_CE_Marple
    python -m scripts.sync_parcels --include-inactive
"""
import argparse

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.db.postgis import SessionLocal
from app.services.sync_service import sync_parcels

configure_logging()
logger = get_logger("sync_parcels")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync parcels from SQL Server to PostGIS")
    parser.add_argument(
        "--database",
        default=settings.sql_database,
        help="SQL Server database (municipality) to read from.",
    )
    parser.add_argument(
        "--include-inactive",
        action="store_true",
        help="Include inactive parcels (default: active only).",
    )
    parser.add_argument("--batch-size", type=int, default=1000)
    args = parser.parse_args()

    session = SessionLocal()
    try:
        result = sync_parcels(
            session,
            database=args.database,
            include_inactive=args.include_inactive,
            batch_size=args.batch_size,
        )
    finally:
        session.close()

    print(
        f"\nSync summary ({result.database}):\n"
        f"  processed:          {result.processed}\n"
        f"  inserted/updated:   {result.inserted_or_updated}\n"
        f"  skipped (no parcel):{result.skipped_no_parcel}"
    )


if __name__ == "__main__":
    main()
