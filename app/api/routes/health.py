"""Health / readiness endpoints."""
from fastapi import APIRouter
from sqlalchemy import text

from app.db.mssql import check_connection
from app.db.postgis import engine

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    """Liveness probe — does the app respond at all."""
    return {"status": "ok"}


@router.get("/health/ready")
def ready() -> dict:
    """Readiness probe — can we reach both databases."""
    status: dict[str, object] = {"status": "ok", "sql_server": None, "postgis": None}

    try:
        version = check_connection()
        status["sql_server"] = {"ok": True, "version": version}
    except Exception as exc:  # noqa: BLE001
        status["status"] = "degraded"
        status["sql_server"] = {"ok": False, "error": str(exc)[:200]}

    try:
        with engine.connect() as conn:
            postgis_version = conn.execute(text("SELECT PostGIS_Version()")).scalar()
        status["postgis"] = {"ok": True, "version": postgis_version}
    except Exception as exc:  # noqa: BLE001
        status["status"] = "degraded"
        status["postgis"] = {"ok": False, "error": str(exc)[:200]}

    return status
