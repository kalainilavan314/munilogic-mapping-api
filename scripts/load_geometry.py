"""Load parcel geometry into PostGIS, keyed by parcel number.

The SQL Server system has NO geometry — shapes come from the county parcel
layer (shapefile / GeoJSON) or an ArcGIS export. This stub shows the join
strategy: read a GeoJSON whose features carry a parcel-number property, then
UPDATE mapping.parcels.geom where parcel_num matches.

Usage:
    python -m scripts.load_geometry --geojson data/marple_parcels.geojson \
        --parcel-property PARCELID

Prereqs:
    pip install shapely   (already in requirements.txt)
"""
import argparse
import json

from geoalchemy2.shape import from_shape
from shapely.geometry import shape
from shapely.geometry.multipolygon import MultiPolygon
from shapely.geometry.polygon import Polygon
from sqlalchemy import text

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.db.postgis import SessionLocal

configure_logging()
logger = get_logger("load_geometry")


def main() -> None:
    parser = argparse.ArgumentParser(description="Load parcel geometry into PostGIS")
    parser.add_argument("--geojson", required=True, help="Path to source GeoJSON file.")
    parser.add_argument(
        "--parcel-property",
        required=True,
        help="Feature property holding the parcel number (join key).",
    )
    args = parser.parse_args()

    with open(args.geojson, encoding="utf-8") as f:
        data = json.load(f)

    features = data.get("features", [])
    logger.info("Loaded %d features from %s", len(features), args.geojson)

    session = SessionLocal()
    matched = 0
    missing_key = 0
    try:
        for feat in features:
            props = feat.get("properties", {})
            parcel_num = props.get(args.parcel_property)
            geom = feat.get("geometry")
            if not parcel_num or not geom:
                missing_key += 1
                continue

            geometry = shape(geom)
            # Normalize to MultiPolygon to match the column type.
            if isinstance(geometry, Polygon):
                geometry = MultiPolygon([geometry])
            elif not isinstance(geometry, MultiPolygon):
                continue

            wkb = from_shape(geometry, srid=settings.geom_srid)
            result = session.execute(
                text(
                    "UPDATE mapping.parcels SET geom = :geom, synced_at = now() "
                    "WHERE parcel_num = :pn"
                ),
                {"geom": wkb, "pn": str(parcel_num).strip()},
            )
            if result.rowcount:
                matched += result.rowcount
        session.commit()
    finally:
        session.close()

    logger.info(
        "Geometry load complete: matched=%d, features_missing_key=%d", matched, missing_key
    )


if __name__ == "__main__":
    main()
