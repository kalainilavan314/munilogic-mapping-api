"""SQLAlchemy model for the PostGIS ``mapping.parcels`` table.

A parcel is keyed by ``parcel_num`` — the same universal key the legacy .NET
system used to join business records (Prop_Main) to ArcGIS features. Geometry
lives here in PostGIS; attributes are synced from SQL Server.
"""
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import JSON, Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import settings
from app.db.postgis import Base


class Parcel(Base):
    __tablename__ = "parcels"
    __table_args__ = {"schema": "mapping"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Join keys (from SQL Server Prop_Main)
    parcel_num: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    unit_id: Mapped[int | None] = mapped_column(Integer, index=True)
    feature_id: Mapped[str | None] = mapped_column(String(100))
    alternate_parcel_num: Mapped[str | None] = mapped_column(String(50))

    # Display attributes
    full_address: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(50))
    state: Mapped[str | None] = mapped_column(String(2))
    zip: Mapped[str | None] = mapped_column(String(20))
    inactive: Mapped[bool] = mapped_column(Boolean, default=False)

    # Everything else from Prop_Main we might want, without schema churn
    attributes: Mapped[dict | None] = mapped_column(JSON)

    # Spatial column — NULL until geometry is loaded from county/ArcGIS source
    geom: Mapped[object | None] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=settings.geom_srid)
    )

    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
