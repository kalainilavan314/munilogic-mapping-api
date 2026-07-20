"""SQLAlchemy model for ``mapping.parcel_selections``.

A selection is the FastAPI-era equivalent of the legacy SOAP ``TemporaryData``:
a short-lived token holding a set of parcel numbers, passed between the app and
the map. Old flow: CreateTemporaryData -> TemporaryData_Id -> GetTemporaryData.
New flow: POST /selections -> token -> GET /selections/{token}.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.postgis import Base


class ParcelSelection(Base):
    __tablename__ = "parcel_selections"
    __table_args__ = {"schema": "mapping"}

    token: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    username: Mapped[str | None] = mapped_column(String(100))
    # Mirrors the legacy Module_ID / Asset_ID that scoped a map request.
    module_id: Mapped[int | None] = mapped_column(Integer)
    asset_id: Mapped[int | None] = mapped_column(Integer)
    parcel_nums: Mapped[list[str]] = mapped_column(ARRAY(String))
    source_url: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
