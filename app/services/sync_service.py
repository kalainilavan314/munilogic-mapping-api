"""Sync parcel attributes from SQL Server (Prop_Main) into PostGIS.

Geometry is never touched here — only attributes. An upsert keyed on
``parcel_num`` keeps PostGIS current while preserving any geometry already loaded.
"""
from dataclasses import dataclass

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models.parcel import Parcel
from app.repositories.mssql_property import iter_properties

logger = get_logger(__name__)


@dataclass
class SyncResult:
    database: str
    processed: int
    inserted_or_updated: int
    skipped_no_parcel: int


def sync_parcels(
    session: Session,
    database: str | None = None,
    include_inactive: bool = False,
    batch_size: int = 1000,
) -> SyncResult:
    """Upsert parcels from SQL Server into ``mapping.parcels``.

    Rows without a parcel number are skipped (they cannot be joined to geometry).
    Existing ``geom`` values are preserved — only attribute columns are updated.
    """
    processed = 0
    upserted = 0
    skipped = 0
    buffer: list[dict] = []

    def flush(rows: list[dict]) -> int:
        if not rows:
            return 0
        stmt = pg_insert(Parcel).values(rows)
        update_cols = {
            c: stmt.excluded[c]
            for c in (
                "unit_id",
                "feature_id",
                "alternate_parcel_num",
                "full_address",
                "city",
                "state",
                "zip",
                "inactive",
                "attributes",
            )
        }
        stmt = stmt.on_conflict_do_update(
            index_elements=["parcel_num"], set_=update_cols
        )
        session.execute(stmt)
        session.commit()
        return len(rows)

    for record in iter_properties(
        database=database, include_inactive=include_inactive, batch_size=batch_size
    ):
        processed += 1
        if not record.get("parcel_num"):
            skipped += 1
            continue
        buffer.append(record)
        if len(buffer) >= batch_size:
            upserted += flush(buffer)
            buffer = []

    upserted += flush(buffer)

    result = SyncResult(
        database=database or "(default)",
        processed=processed,
        inserted_or_updated=upserted,
        skipped_no_parcel=skipped,
    )
    logger.info(
        "Sync complete: db=%s processed=%d upserted=%d skipped=%d",
        result.database,
        result.processed,
        result.inserted_or_updated,
        result.skipped_no_parcel,
    )
    return result
