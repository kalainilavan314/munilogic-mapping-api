"""Application settings loaded from environment / .env file."""
from functools import lru_cache
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # App
    app_name: str = "MuniLogic Mapping API"
    app_env: str = "development"
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"

    # SQL Server (source)
    sql_server: str
    sql_database: str = "MUNI_CE_Marple"
    sql_username: str
    sql_password: str
    sql_driver: str = "ODBC Driver 18 for SQL Server"
    sql_schema: str = "dbo"
    sql_encrypt: str = "yes"
    sql_trust_server_certificate: str = "yes"
    sql_conn_timeout: int = 30

    # PostgreSQL / PostGIS
    pg_host: str = "localhost"
    pg_port: int = 5432
    pg_database: str = "munilogic_mapping"
    pg_username: str = "postgres"
    pg_password: str = ""
    pg_admin_database: str = "postgres"

    # Geometry
    geom_srid: int = 4326

    # ---- Derived connection strings ----

    def mssql_odbc_connection_string(self, database: str | None = None) -> str:
        """Raw pyodbc connection string for the SQL Server source."""
        db = database or self.sql_database
        return (
            f"DRIVER={{{self.sql_driver}}};"
            f"SERVER={self.sql_server};"
            f"DATABASE={db};"
            f"UID={self.sql_username};"
            f"PWD={self.sql_password};"
            f"Encrypt={self.sql_encrypt};"
            f"TrustServerCertificate={self.sql_trust_server_certificate};"
            f"Connection Timeout={self.sql_conn_timeout}"
        )

    def _pg_url(self, database: str) -> str:
        user = quote_plus(self.pg_username)
        pwd = quote_plus(self.pg_password)
        return (
            f"postgresql+psycopg2://{user}:{pwd}"
            f"@{self.pg_host}:{self.pg_port}/{database}"
        )

    @property
    def postgis_url(self) -> str:
        """SQLAlchemy URL for the mapping database."""
        return self._pg_url(self.pg_database)

    @property
    def postgis_admin_url(self) -> str:
        """SQLAlchemy URL for the admin database (used to CREATE the mapping DB)."""
        return self._pg_url(self.pg_admin_database)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


settings = get_settings()
