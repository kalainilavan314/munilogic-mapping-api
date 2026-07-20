"""Schemas for domain records and spatial analysis."""
from typing import Any

from pydantic import BaseModel


class DomainRecord(BaseModel):
    kind: str            # permit | code_case | license
    id: int | None = None  # module-local record id (permits are clickable by this)
    date: str | None = None
    status: str | None = None
    notes: str | None = None


class PermitType(BaseModel):
    name: str
    status: str | None = None
    issued: str | None = None
    expires: str | None = None
    use_occupancy: str | None = None


class PermitDetail(BaseModel):
    id: int
    parcel_num: str | None = None
    application_date: str | None = None
    status: str | None = None
    site_notes: str | None = None
    approval_notes: str | None = None
    inspection_count: int = 0
    types: list[PermitType] = []


class ParcelRecords(BaseModel):
    """Everything municipal about a location — the "click a place, see all" payload."""

    parcel_num: str
    unit_id: int | None = None
    full_address: str | None = None
    counts: dict[str, int]
    permits: list[DomainRecord]
    code_cases: list[DomainRecord]
    licenses: list[DomainRecord]


class Violation(BaseModel):
    date: str | None = None
    description: str | None = None
    ordinance: str | None = None
    corrected: str | None = None
    compliance_date: str | None = None


class CodeCaseDetail(BaseModel):
    id: int
    parcel_num: str | None = None
    case_date: str | None = None
    status: str | None = None
    priority: int | None = None
    details: str | None = None
    comments: str | None = None
    due_date: str | None = None
    completed_date: str | None = None
    violations: list[Violation] = []


class InsuranceItem(BaseModel):
    kind: str
    policy: str | None = None
    expires: str | None = None


class LicenseDetail(BaseModel):
    id: int
    parcel_num: str | None = None
    application_date: str | None = None
    status: str | None = None
    type: str | None = None
    notes: str | None = None
    insurance: list[InsuranceItem] = []


class AbutterResult(BaseModel):
    parcel_num: str
    buffer_ft: float
    count: int
    # GeoJSON FeatureCollection of the abutting parcels (with distance_ft each).
    type: str = "FeatureCollection"
    features: list[dict[str, Any]]
