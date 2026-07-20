"""Pydantic schemas for parcel selections (SOAP TemporaryData replacement)."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SelectionCreate(BaseModel):
    """Request body for POST /selections — mirrors CreateTemporaryData args."""

    parcel_nums: list[str] = Field(..., min_length=1, description="Parcel numbers to select.")
    username: str | None = None
    module_id: int | None = None
    asset_id: int | None = None
    source_url: str | None = None


class SelectionOut(BaseModel):
    """A stored selection — the token is the equivalent of TemporaryData_Id."""

    model_config = ConfigDict(from_attributes=True)

    token: uuid.UUID
    username: str | None = None
    module_id: int | None = None
    asset_id: int | None = None
    parcel_nums: list[str]
    source_url: str | None = None
    created_at: datetime
    # How many of the requested parcels actually exist in mapping.parcels.
    matched_count: int = 0
