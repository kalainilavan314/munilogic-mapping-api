"""PostGIS parcel queries."""
from __future__ import annotations

from typing import Any

from geoalchemy2.functions import ST_AsGeoJSON
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.parcel import Parcel


class ParcelRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_by_parcel_num(self, parcel_num: str) -> Parcel | None:
        stmt = select(Parcel).where(Parcel.parcel_num == parcel_num)
        return self.session.scalar(stmt)

    def list(
        self,
        limit: int = 100,
        offset: int = 0,
        with_geometry_only: bool = False,
    ) -> list[Parcel]:
        stmt = select(Parcel).order_by(Parcel.parcel_num)
        if with_geometry_only:
            stmt = stmt.where(Parcel.geom.isnot(None))
        stmt = stmt.limit(limit).offset(offset)
        return list(self.session.scalars(stmt).all())

    def count(self) -> int:
        return self.session.scalar(select(func.count()).select_from(Parcel)) or 0

    def count_with_geometry(self) -> int:
        stmt = select(func.count()).select_from(Parcel).where(Parcel.geom.isnot(None))
        return self.session.scalar(stmt) or 0

    def as_geojson_features(
        self, limit: int = 1000, bbox: tuple[float, float, float, float] | None = None
    ) -> list[dict[str, Any]]:
        """Return parcels (with geometry) as GeoJSON Feature dicts for MapLibre.

        Args:
            bbox: Optional (min_lon, min_lat, max_lon, max_lat) spatial filter.
        """
        stmt = select(
            Parcel.parcel_num,
            Parcel.full_address,
            Parcel.city,
            Parcel.unit_id,
            ST_AsGeoJSON(Parcel.geom).label("geojson"),
        ).where(Parcel.geom.isnot(None))

        if bbox is not None:
            min_lon, min_lat, max_lon, max_lat = bbox
            stmt = stmt.where(
                func.ST_Intersects(
                    Parcel.geom,
                    func.ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, 4326),
                )
            )

        stmt = stmt.limit(limit)

        import json

        features = []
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
