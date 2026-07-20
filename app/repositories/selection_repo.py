"""PostGIS queries for parcel selections."""
from __future__ import annotations

import json
import uuid
from typing import Any

from geoalchemy2.functions import ST_AsGeoJSON
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.parcel import Parcel
from app.models.selection import ParcelSelection


class SelectionRepository:
    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        parcel_nums: list[str],
        username: str | None = None,
        module_id: int | None = None,
        asset_id: int | None = None,
        source_url: str | None = None,
    ) -> ParcelSelection:
        # De-duplicate while preserving order.
        seen: set[str] = set()
        cleaned = [p.strip() for p in parcel_nums if p and p.strip()]
        unique = [p for p in cleaned if not (p in seen or seen.add(p))]

        selection = ParcelSelection(
            parcel_nums=unique,
            username=username,
            module_id=module_id,
            asset_id=asset_id,
            source_url=source_url,
        )
        self.session.add(selection)
        self.session.commit()
        self.session.refresh(selection)
        return selection

    def get(self, token: uuid.UUID) -> ParcelSelection | None:
        return self.session.get(ParcelSelection, token)

    def matched_count(self, parcel_nums: list[str]) -> int:
        if not parcel_nums:
            return 0
        stmt = (
            select(func.count())
            .select_from(Parcel)
            .where(Parcel.parcel_num.in_(parcel_nums))
        )
        return self.session.scalar(stmt) or 0

    def as_geojson_features(self, parcel_nums: list[str]) -> list[dict[str, Any]]:
        """GeoJSON for exactly the parcels in a selection (for MapLibre)."""
        if not parcel_nums:
            return []
        stmt = (
            select(
                Parcel.parcel_num,
                Parcel.full_address,
                Parcel.city,
                Parcel.unit_id,
                ST_AsGeoJSON(Parcel.geom).label("geojson"),
            )
            .where(Parcel.parcel_num.in_(parcel_nums))
            .where(Parcel.geom.isnot(None))
        )
        features: list[dict[str, Any]] = []
        for row in self.session.execute(stmt):
            features.append(
                {
                    "type": "Feature",
                    "geometry": json.loads(row.geojson) if row.geojson else None,
                    "properties": {
                        "parcel_num": row.parcel_num,
                        "full_address": row.full_address,
                        "city": row.city,
                        "unit_id": row.unit_id,
                    },
                }
            )
        return features
