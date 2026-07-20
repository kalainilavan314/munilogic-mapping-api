"""Parcel endpoints — the FastAPI replacement for the legacy ArcGIS/SOAP calls."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.repositories.parcel_repo import ParcelRepository
from app.schemas.parcel import (
    GeoJSONFeatureCollection,
    ParcelOut,
)

router = APIRouter(prefix="/parcels", tags=["parcels"])


@router.get("", response_model=list[ParcelOut])
def list_parcels(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    with_geometry_only: bool = False,
    session: Session = Depends(get_session),
) -> list[ParcelOut]:
    repo = ParcelRepository(session)
    parcels = repo.list(limit=limit, offset=offset, with_geometry_only=with_geometry_only)
    return [
        ParcelOut(
            **{k: getattr(p, k) for k in ParcelOut.model_fields if k != "has_geometry"},
            has_geometry=p.geom is not None,
        )
        for p in parcels
    ]


@router.get("/stats")
def parcel_stats(session: Session = Depends(get_session)) -> dict:
    repo = ParcelRepository(session)
    total = repo.count()
    with_geom = repo.count_with_geometry()
    return {
        "total_parcels": total,
        "with_geometry": with_geom,
        "without_geometry": total - with_geom,
    }


@router.get("/geojson", response_model=GeoJSONFeatureCollection)
def parcels_geojson(
    limit: int = Query(1000, ge=1, le=10000),
    bbox: str | None = Query(
        None,
        description="Spatial filter as 'min_lon,min_lat,max_lon,max_lat' (WGS84).",
    ),
    session: Session = Depends(get_session),
) -> GeoJSONFeatureCollection:
    """GeoJSON FeatureCollection for direct consumption by MapLibre."""
    parsed_bbox = None
    if bbox:
        try:
            parts = [float(x) for x in bbox.split(",")]
            if len(parts) != 4:
                raise ValueError
            parsed_bbox = (parts[0], parts[1], parts[2], parts[3])
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="bbox must be 'min_lon,min_lat,max_lon,max_lat'",
            )

    repo = ParcelRepository(session)
    features = repo.as_geojson_features(limit=limit, bbox=parsed_bbox)
    return GeoJSONFeatureCollection(features=features)


@router.get("/{parcel_num}", response_model=ParcelOut)
def get_parcel(
    parcel_num: str,
    session: Session = Depends(get_session),
) -> ParcelOut:
    repo = ParcelRepository(session)
    parcel = repo.get_by_parcel_num(parcel_num)
    if parcel is None:
        raise HTTPException(status_code=404, detail=f"Parcel '{parcel_num}' not found")
    return ParcelOut(
        **{k: getattr(parcel, k) for k in ParcelOut.model_fields if k != "has_geometry"},
        has_geometry=parcel.geom is not None,
    )
