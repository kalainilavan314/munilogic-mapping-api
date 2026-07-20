"""Shared spatial-analysis queries (PostGIS).

The cross-cutting "geoprocessing service" of the architecture: buffer/abutter
analysis, proximity, spatial joins. These are the operations a GIS foundation
makes trivial and a flat database cannot do at all.
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

# 1 US survey foot in metres — abutter distances are expressed in feet.
_FT_TO_M = 0.3048


class SpatialRepository:
    def __init__(self, session: Session):
        self.session = session

    def abutters(self, parcel_num: str, buffer_ft: float = 200.0) -> dict[str, Any]:
        """Parcels whose geometry lies within ``buffer_ft`` of the target parcel.

        Uses ``ST_DWithin`` on the geography type for a true metric distance
        (not degrees), so "within 200 ft" means 200 ft on the ground. Excludes
        the target parcel itself. This is the classic abutter-notification query.
        """
        buffer_m = buffer_ft * _FT_TO_M
        sql = text(
            """
            WITH target AS (
                SELECT geom FROM mapping.parcels
                WHERE parcel_num = :pn AND geom IS NOT NULL
            )
            SELECT p.parcel_num, p.full_address, p.unit_id,
                   ST_AsGeoJSON(p.geom) AS geojson,
                   ROUND(ST_Distance(p.geom::geography, t.geom::geography) / :ft) AS dist_ft
            FROM mapping.parcels p, target t
            WHERE p.parcel_num <> :pn
              AND p.geom IS NOT NULL
              AND ST_DWithin(p.geom::geography, t.geom::geography, :buf_m)
            ORDER BY dist_ft
            """
        )
        rows = self.session.execute(
            sql, {"pn": parcel_num, "buf_m": buffer_m, "ft": _FT_TO_M}
        ).fetchall()

        features = [
            {
                "type": "Feature",
                "geometry": json.loads(r.geojson) if r.geojson else None,
                "properties": {
                    "parcel_num": r.parcel_num,
                    "full_address": r.full_address,
                    "unit_id": r.unit_id,
                    "distance_ft": int(r.dist_ft) if r.dist_ft is not None else None,
                },
            }
            for r in rows
        ]
        return {
            "parcel_num": parcel_num,
            "buffer_ft": buffer_ft,
            "count": len(features),
            "features": features,
        }

    def target_exists_with_geom(self, parcel_num: str) -> bool:
        row = self.session.execute(
            text(
                "SELECT 1 FROM mapping.parcels "
                "WHERE parcel_num = :pn AND geom IS NOT NULL"
            ),
            {"pn": parcel_num},
        ).first()
        return row is not None
