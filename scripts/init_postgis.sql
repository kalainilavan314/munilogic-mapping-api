-- ─────────────────────────────────────────────────────────────
-- PostGIS mapping database initialization
-- Run against the `munilogic_mapping` database (created by setup_db.py).
-- Idempotent: safe to run repeatedly.
-- ─────────────────────────────────────────────────────────────

-- 1. Enable PostGIS
CREATE EXTENSION IF NOT EXISTS postgis;

-- 2. Dedicated schema for mapping objects
CREATE SCHEMA IF NOT EXISTS mapping;

-- 3. Parcels table: geometry + a synced attribute cache from SQL Server.
--    parcel_num is the universal join key (matches Prop_Main.Parcel_Num).
CREATE TABLE IF NOT EXISTS mapping.parcels (
    id                    SERIAL PRIMARY KEY,
    parcel_num            VARCHAR(100) NOT NULL UNIQUE,
    unit_id               INTEGER,
    feature_id            VARCHAR(100),
    alternate_parcel_num  VARCHAR(50),
    full_address          VARCHAR(200),
    city                  VARCHAR(50),
    state                 VARCHAR(2),
    zip                   VARCHAR(20),
    inactive              BOOLEAN NOT NULL DEFAULT FALSE,
    attributes            JSONB,
    -- Geometry stays NULL until loaded from county shapefile / ArcGIS export.
    geom                  geometry(MultiPolygon, 4326),
    synced_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 4. Indexes
CREATE INDEX IF NOT EXISTS idx_parcels_geom
    ON mapping.parcels USING GIST (geom);

CREATE INDEX IF NOT EXISTS idx_parcels_unit_id
    ON mapping.parcels (unit_id);

CREATE INDEX IF NOT EXISTS idx_parcels_city
    ON mapping.parcels (city);

-- 5. Parcel selections: the FastAPI replacement for the legacy SOAP
--    CreateTemporaryData / GetTemporaryData handshake. A selection is a
--    short-lived token holding a set of parcel numbers, handed between the
--    app and the map (exactly like the old TemporaryData_Id).
CREATE TABLE IF NOT EXISTS mapping.parcel_selections (
    token        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username     VARCHAR(100),
    module_id    INTEGER,
    asset_id     INTEGER,
    parcel_nums  TEXT[] NOT NULL,
    source_url   VARCHAR(500),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_selections_created_at
    ON mapping.parcel_selections (created_at);
