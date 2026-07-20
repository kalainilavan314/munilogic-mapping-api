"""Load parcel geometry into PostGIS directly from an ArcGIS REST service.

The SQL Server system stores no geometry — parcel polygons live in the county
GIS. Delaware County, PA publishes an open ArcGIS service that returns parcels
as GeoJSON, so we can pull them straight over the REST API (no manual download)
and UPDATE mapping.parcels.geom, joining the county parcel key to a column on
our synced parcels.

Join key note (Marple): the county `PIN` (e.g. "25-01-039:000") matches our
`alternate_parcel_num`, NOT `parcel_num`. This mirrors the legacy .NET code,
which converted to Alternate_Parcel_Num before talking to the map.

Defaults target Delaware County -> Marple Township (MUNICIPALITY=25).

Usage:
    python -m scripts.load_arcgis_parcels
    python -m scripts.load_arcgis_parcels --where "MUNICIPALITY=25" \
        --pin-field PIN --join-column alternate_parcel_num
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request

from shapely.geometry import shape
from shapely.geometry.multipolygon import MultiPolygon
from shapely.geometry.polygon import Polygon
from sqlalchemy import text

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.db.postgis import SessionLocal

configure_logging()
logger = get_logger("load_arcgis_parcels")

# Delaware County, PA — Assessment Parcels (public open data).
DEFAULT_SERVICE = (
    "https://gis.delcopa.gov/arcgis/rest/services/"
    "AssessmentViewers/Parcels/MapServer/0/query"
)
ALLOWED_COLUMNS = {"alternate_parcel_num", "parcel_num", "feature_id"}


def _query(service: str, params: dict, retries: int = 4) -> dict:
    url = service + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "munilogic-mapping/1.0"})
    last_err = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # IncompleteRead, URLError, timeout, etc.
            last_err = exc
            wait = 2 * (attempt + 1)
            logger.warning("query failed (%s); retry %d/%d in %ds",
                           type(exc).__name__, attempt + 1, retries, wait)
            time.sleep(wait)
    raise RuntimeError(f"ArcGIS query failed after {retries} attempts: {last_err}")


def fetch_features(service: str, where: str, pin_field: str, page: int):
    """Yield GeoJSON features from an ArcGIS layer, paginating on resultOffset."""
    offset = 0
    while True:
        data = _query(
            service,
            {
                "where": where,
                "outFields": pin_field,
                "returnGeometry": "true",
                "outSR": settings.geom_srid,   # request WGS84 (4326)
                "resultOffset": offset,
                "resultRecordCount": page,
                "orderByFields": "OBJECTID",
                "f": "geojson",
            },
        )
        feats = data.get("features", [])
        if not feats:
            break
        yield from feats
        if len(feats) < page:
            break
        offset += page


def main() -> None:
    parser = argparse.ArgumentParser(description="Load parcel geometry from an ArcGIS service")
    parser.add_argument("--service", default=DEFAULT_SERVICE, help="ArcGIS layer /query URL.")
    parser.add_argument("--where", default="MUNICIPALITY=25", help="ArcGIS where clause.")
    parser.add_argument("--pin-field", default="PIN", help="Feature property holding the parcel key.")
    parser.add_argument(
        "--join-column",
        default="alternate_parcel_num",
        choices=sorted(ALLOWED_COLUMNS),
        help="mapping.parcels column to match the county PIN against.",
    )
    parser.add_argument("--page", type=int, default=1000, help="Records per request.")
    args = parser.parse_args()

    logger.info(
        "Fetching parcels from %s where '%s' (join %s = %s)",
        args.service, args.where, args.join_column, args.pin_field,
    )

    session = SessionLocal()
    seen = matched = missing_key = bad_geom = 0
    sql = text(
        f"UPDATE mapping.parcels "
        f"SET geom = ST_GeomFromText(:wkt, :srid), synced_at = now() "
        f"WHERE {args.join_column} = :pn"  # column is validated against ALLOWED_COLUMNS
    )
    try:
        for feat in fetch_features(args.service, args.where, args.pin_field, args.page):
            seen += 1
            props = feat.get("properties") or {}
            pin = props.get(args.pin_field)
            geom = feat.get("geometry")
            if not pin or not geom:
                missing_key += 1
                continue

            geometry = shape(geom)
            if isinstance(geometry, Polygon):
                geometry = MultiPolygon([geometry])
            elif not isinstance(geometry, MultiPolygon):
                bad_geom += 1
                continue

            res = session.execute(
                sql,
                {"wkt": geometry.wkt, "srid": settings.geom_srid, "pn": str(pin).strip()},
            )
            matched += res.rowcount or 0
            if seen % 1000 == 0:
                logger.info("...processed %d features (matched %d)", seen, matched)
        session.commit()
    finally:
        session.close()

    logger.info(
        "Done. features=%d, geom_updated=%d, missing_key=%d, non_polygon=%d",
        seen, matched, missing_key, bad_geom,
    )
    print(
        f"\nGeometry load ({args.where}):\n"
        f"  county features:   {seen}\n"
        f"  parcels updated:   {matched}\n"
        f"  features w/o key:  {missing_key}\n"
        f"  non-polygon:       {bad_geom}"
    )


if __name__ == "__main__":
    main()
