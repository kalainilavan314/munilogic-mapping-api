"""Domain-services & spatial-analysis endpoints.

These realize Layer 3 of the GIS-foundation architecture: click a place, see
everything about it (permits/code/licenses joined by location), plus shared
spatial analysis (abutter/buffer).
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.core.config import settings
from app.repositories import mssql_domain
from app.repositories.parcel_repo import ParcelRepository
from app.repositories.spatial_repo import SpatialRepository
from app.schemas.domain import (
    AbutterResult,
    CodeCaseDetail,
    DomainRecord,
    LicenseDetail,
    ParcelRecords,
    PermitDetail,
)

router = APIRouter(prefix="/parcels", tags=["domain"])
permits_router = APIRouter(prefix="/permits", tags=["domain"])
records_router = APIRouter(tags=["domain"])


@permits_router.get("/{permit_id}", response_model=PermitDetail)
def permit_detail(
    permit_id: int,
    session: Session = Depends(get_session),
) -> PermitDetail:
    """Full detail for a single permit — header, sub-permit types, inspections."""
    detail = mssql_domain.permit_detail(permit_id, settings.sql_database)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Permit '{permit_id}' not found")
    return PermitDetail(**detail)


@records_router.get("/code-cases/{case_id}", response_model=CodeCaseDetail)
def code_case_detail(
    case_id: int,
    session: Session = Depends(get_session),
) -> CodeCaseDetail:
    """Full detail for a code case — header + its violations."""
    detail = mssql_domain.code_case_detail(case_id, settings.sql_database)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Code case '{case_id}' not found")
    return CodeCaseDetail(**detail)


@records_router.get("/licenses/{license_id}", response_model=LicenseDetail)
def license_detail(
    license_id: int,
    session: Session = Depends(get_session),
) -> LicenseDetail:
    """Full detail for a license — header (resolved type) + insurance items."""
    detail = mssql_domain.license_detail(license_id, settings.sql_database)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"License '{license_id}' not found")
    return LicenseDetail(**detail)


@router.get("/{parcel_num}/records", response_model=ParcelRecords)
def parcel_records(
    parcel_num: str,
    limit: int = Query(25, ge=1, le=100),
    session: Session = Depends(get_session),
) -> ParcelRecords:
    """All municipal records at a location, read live from SQL Server by Unit_Id."""
    parcel = ParcelRepository(session).get_by_parcel_num(parcel_num)
    if parcel is None:
        raise HTTPException(status_code=404, detail=f"Parcel '{parcel_num}' not found")

    db = settings.sql_database
    # Domain records join to the property by Parcel_Num (per-module Unit_Id spaces).
    counts = mssql_domain.record_counts(parcel_num, db)
    return ParcelRecords(
        parcel_num=parcel_num,
        unit_id=parcel.unit_id,
        full_address=parcel.full_address,
        counts=counts,
        permits=[DomainRecord(**r) for r in mssql_domain.permits_for_parcel(parcel_num, limit, db)],
        code_cases=[DomainRecord(**r) for r in mssql_domain.code_cases_for_parcel(parcel_num, limit, db)],
        licenses=[DomainRecord(**r) for r in mssql_domain.licenses_for_parcel(parcel_num, limit, db)],
    )


@router.get("/{parcel_num}/abutters", response_model=AbutterResult)
def parcel_abutters(
    parcel_num: str,
    buffer_ft: float = Query(200.0, ge=1, le=5280, description="Search radius in feet."),
    session: Session = Depends(get_session),
) -> AbutterResult:
    """Parcels within ``buffer_ft`` of the target — the abutter-notification query."""
    repo = SpatialRepository(session)
    if not repo.target_exists_with_geom(parcel_num):
        raise HTTPException(
            status_code=404,
            detail=f"Parcel '{parcel_num}' not found or has no geometry",
        )
    result = repo.abutters(parcel_num, buffer_ft)
    return AbutterResult(**result)
