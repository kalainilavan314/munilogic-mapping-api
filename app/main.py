"""FastAPI application entrypoint."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.api.routes import domain, health, parcels, selections
from app.core.config import settings
from app.core.logging import configure_logging

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def create_app() -> FastAPI:
    configure_logging()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "Serves MuniLogic parcel geometry (PostGIS) and attributes "
            "(SQL Server) as GeoJSON for a MapLibre front end. Replaces the "
            "legacy ArcGIS + SOAP mapping seam."
        ),
    )

    # CORS — allow the MapLibre front end to call the API during development.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.app_env == "development" else [],
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    # Health at root, parcels under the API prefix.
    app.include_router(health.router)
    app.include_router(parcels.router, prefix=settings.api_prefix)
    app.include_router(domain.router, prefix=settings.api_prefix)
    app.include_router(domain.permits_router, prefix=settings.api_prefix)
    app.include_router(domain.records_router, prefix=settings.api_prefix)
    app.include_router(selections.router, prefix=settings.api_prefix)

    @app.get("/map", include_in_schema=False)
    def map_viewer() -> FileResponse:
        """Serve the MapLibre parcel viewer."""
        return FileResponse(WEB_DIR / "map.html")

    return app


app = create_app()
