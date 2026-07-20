"""Selection endpoints — the FastAPI replacement for the legacy SOAP
CreateTemporaryData / GetTemporaryData handshake.

Legacy flow (.NET / SOAP):
    CommonFunctions.CallMappingApiCreateTemporaryData(...) -> TemporaryData_Id
    OpenMap(url?TemporaryData_Id=...)  -> ArcGIS shows those parcels
    GetTemporaryData(TemporaryData_Id) -> parcel numbers back

New flow (REST / this API):
    POST /selections           -> { token, ... }         (== CreateTemporaryData)
    GET  /map?selection=token  -> MapLibre shows them
    GET  /selections/{token}   -> parcel numbers back      (== GetTemporaryData)
    GET  /selections/{token}/geojson -> geometry for the map
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.repositories.selection_repo import SelectionRepository
from app.schemas.parcel import GeoJSONFeatureCollection
from app.schemas.selection import SelectionCreate, SelectionOut

router = APIRouter(prefix="/selections", tags=["selections"])


def _to_out(selection, repo: SelectionRepository) -> SelectionOut:
    return SelectionOut(
        token=selection.token,
        username=selection.username,
        module_id=selection.module_id,
        asset_id=selection.asset_id,
        parcel_nums=selection.parcel_nums,
        source_url=selection.source_url,
        created_at=selection.created_at,
        matched_count=repo.matched_count(selection.parcel_nums),
    )


@router.post("", response_model=SelectionOut, status_code=201)
def create_selection(
    body: SelectionCreate,
    session: Session = Depends(get_session),
) -> SelectionOut:
    """Store a set of parcels and return a token (== CreateTemporaryData)."""
    repo = SelectionRepository(session)
    selection = repo.create(
        parcel_nums=body.parcel_nums,
        username=body.username,
        module_id=body.module_id,
        asset_id=body.asset_id,
        source_url=body.source_url,
    )
    return _to_out(selection, repo)


@router.get("/{token}", response_model=SelectionOut)
def get_selection(
    token: uuid.UUID,
    session: Session = Depends(get_session),
) -> SelectionOut:
    """Return the parcels for a token (== GetTemporaryData)."""
    repo = SelectionRepository(session)
    selection = repo.get(token)
    if selection is None:
        raise HTTPException(status_code=404, detail=f"Selection '{token}' not found")
    return _to_out(selection, repo)


@router.get("/{token}/geojson", response_model=GeoJSONFeatureCollection)
def selection_geojson(
    token: uuid.UUID,
    session: Session = Depends(get_session),
) -> GeoJSONFeatureCollection:
    """GeoJSON of just this selection's parcels — for the map to display."""
    repo = SelectionRepository(session)
    selection = repo.get(token)
    if selection is None:
        raise HTTPException(status_code=404, detail=f"Selection '{token}' not found")
    features = repo.as_geojson_features(selection.parcel_nums)
    return GeoJSONFeatureCollection(features=features)
