"""Create the PostGIS mapping database and initialize its schema.

Usage:
    python -m scripts.setup_db

Steps:
    1. Connect to the admin database (default: 'postgres').
    2. CREATE DATABASE munilogic_mapping (if it does not exist).
    3. Run scripts/init_postgis.sql against it (PostGIS extension + tables).
"""
from pathlib import Path

from sqlalchemy import create_engine, text

from app.core.config import settings
from app.core.logging import configure_logging, get_logger

configure_logging()
logger = get_logger("setup_db")

INIT_SQL = Path(__file__).parent / "init_postgis.sql"


def create_database() -> None:
    """CREATE DATABASE if missing (must run outside a transaction)."""
    admin_engine = create_engine(
        settings.postgis_admin_url, isolation_level="AUTOCOMMIT"
    )
    with admin_engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": settings.pg_database},
        ).scalar()
        if exists:
            logger.info("Database '%s' already exists.", settings.pg_database)
        else:
            conn.execute(text(f'CREATE DATABASE "{settings.pg_database}"'))
            logger.info("Created database '%s'.", settings.pg_database)
    admin_engine.dispose()


def run_init_sql() -> None:
    """Execute init_postgis.sql against the mapping database."""
    sql = INIT_SQL.read_text(encoding="utf-8")
    engine = create_engine(settings.postgis_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        # psycopg2 executes the whole script in one call.
        conn.exec_driver_sql(sql)
    engine.dispose()
    logger.info("Initialized PostGIS schema from %s", INIT_SQL.name)


def main() -> None:
    logger.info("Setting up PostGIS at %s:%s", settings.pg_host, settings.pg_port)
    create_database()
    run_init_sql()
    logger.info("Done. Database '%s' is ready.", settings.pg_database)


if __name__ == "__main__":
    main()
