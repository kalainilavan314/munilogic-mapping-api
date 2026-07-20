"""Shared FastAPI dependencies."""
from app.db.postgis import get_session  # re-exported for route imports

__all__ = ["get_session"]
