"""Pydantic response schemas for parcels."""
from typing import Any

from pydantic import BaseModel, ConfigDict


class ParcelBase(BaseModel):
    parcel_num: str
    unit_id: int | None = None
    feature_id: str | None = None
    alternate_parcel_num: str | None = None
    full_address: str | None = None
    city: str | None = None
    state: str | None = None
    zip: str | None = None
    inactive: bool = False


class ParcelOut(ParcelBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    has_geometry: bool = False
    attributes: dict[str, Any] | None = None


# ---- GeoJSON (RFC 7946) response models, consumed directly by MapLibre ----


class GeoJSONFeature(BaseModel):
    type: str = "Feature"
    geometry: dict[str, Any] | None
    properties: dict[str, Any]


class GeoJSONFeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: list[GeoJSONFeature]
