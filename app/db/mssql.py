"""SQL Server (source system) connectivity.

Read-only access to the existing MuniLogic property database. We use raw pyodbc
here rather than an ORM because we only ever *read* a handful of columns and the
schema is owned by the legacy application.
"""
from contextlib import contextmanager
from typing import Iterator

import pyodbc

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


@contextmanager
def mssql_connection(database: str | None = None) -> Iterator[pyodbc.Connection]:
    """Context-managed pyodbc connection to the SQL Server source.

    Args:
        database: Optional database override (e.g. a different municipality/tenant).
                  Defaults to ``settings.sql_database``.
    """
    conn_str = settings.mssql_odbc_connection_string(database)
    conn = pyodbc.connect(conn_str, readonly=True)
    try:
        yield conn
    finally:
        conn.close()


def check_connection(database: str | None = None) -> str:
    """Return the SQL Server version string; raises on failure."""
    with mssql_connection(database) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT @@VERSION")
        return cursor.fetchone()[0].splitlines()[0]
