# MuniLogic Mapping API

A FastAPI service that replaces the legacy ArcGIS + SOAP mapping seam in MuniLogic
(AMS_WEB). It reads property/parcel data from the existing **SQL Server** system and
serves parcel geometry and attributes from a **PostGIS** database as GeoJSON — ready
to be consumed by a **MapLibre** front end.

```
  SQL Server (MUNI_CE_Marple)            PostGIS (munilogic_mapping)          Browser
  ┌───────────────────────┐  sync   ┌─────────────────────────────┐  API   ┌──────────┐
  │ Prop_Main             │───────▶ │ mapping.parcels             │──────▶ │ MapLibre │
  │  Unit_Id, Parcel_Num, │  attrs  │  parcel_num (key) + geom    │ GeoJSON│  map     │
  │  Feature_Id, address  │         │  + attributes (JSONB)       │        └──────────┘
  └───────────────────────┘         └─────────────────────────────┘
```

**Join key:** `Parcel_Num` links a SQL Server property record to its PostGIS geometry —
exactly the key the old `.NET` `CommonFunctions.vb` used against `Prop_Main`.

---

## Architecture

| Layer        | Technology                     | Role                                             |
|--------------|--------------------------------|--------------------------------------------------|
| Source DB    | SQL Server 2017 (read-only)    | System of record for property attributes         |
| Mapping DB   | PostgreSQL 16 + PostGIS        | Home for parcel **geometry** + a synced attribute cache |
| API          | FastAPI + Uvicorn              | Serves parcels as GeoJSON / JSON                 |
| ORM          | SQLAlchemy 2 + GeoAlchemy2     | PostGIS models & spatial queries                 |
| Front end    | MapLibre GL (separate project) | Renders and selects parcels                      |

## Project layout

```
munilogic-mapping-api/
├── app/
│   ├── main.py                 # FastAPI app factory
│   ├── core/config.py          # Settings loaded from .env
│   ├── db/
│   │   ├── mssql.py            # SQL Server (source) connections
│   │   └── postgis.py          # PostGIS engine / session
│   ├── models/parcel.py        # SQLAlchemy Parcel model (geometry)
│   ├── schemas/parcel.py       # Pydantic response models
│   ├── repositories/
│   │   ├── mssql_property.py   # Reads Prop_Main from SQL Server
│   │   └── parcel_repo.py      # PostGIS parcel queries
│   ├── services/sync_service.py# SQL Server -> PostGIS attribute sync
│   └── api/routes/             # health, parcels endpoints
├── scripts/
│   ├── init_postgis.sql        # CREATE EXTENSION postgis + schema + tables
│   ├── setup_db.py             # Creates DB and runs init_postgis.sql
│   └── sync_parcels.py         # CLI: sync parcels from SQL Server
├── tests/
├── .env.example
├── requirements.txt
└── docker-compose.yml          # Optional: run PostGIS in Docker instead of local
```

---

## Setup

### 1. Install PostgreSQL 16 + PostGIS (local)

1. Install **PostgreSQL 16** with the EDB Windows installer.
2. In **Stack Builder** (bundled), add **PostGIS** under "Spatial Extensions".
3. Keep the default port `5432` and remember the `postgres` superuser password.

> Prefer Docker? See [docker-compose.yml](docker-compose.yml) — `docker compose up -d`
> gives the same PostGIS instance with no manual install.

### 2. Python environment

```powershell
cd $HOME\Desktop\munilogic-mapping-api
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure

```powershell
Copy-Item .env.example .env
# then edit .env with your real SQL Server + Postgres passwords
```

### 4. Create the PostGIS database

```powershell
python -m scripts.setup_db
```

Creates the `munilogic_mapping` database, enables PostGIS, and builds the
`mapping.parcels` table with a spatial (GIST) index.

### 5. Sync parcel attributes from SQL Server

```powershell
python -m scripts.sync_parcels --database MUNI_CE_Marple
```

Pulls every active `Prop_Main` row into `mapping.parcels` (attributes only —
`geom` stays NULL until geometry is loaded, see below).

### 6. Run the API

```powershell
uvicorn app.main:app --reload
```

- Swagger docs: http://localhost:8000/docs
- Health:       http://localhost:8000/health
- Parcels:      http://localhost:8000/api/v1/parcels
- GeoJSON:      http://localhost:8000/api/v1/parcels/geojson

---

## Loading geometry

The SQL Server system stores **no geometry** — only `Parcel_Num` / `Feature_Id`,
which today point into ArcGIS. To fill `mapping.parcels.geom` you have two options,
each keyed by `Parcel_Num`:

1. **County parcel shapefile / GeoJSON** — most municipalities get parcels from the
   county GIS. Load with `ogr2ogr` or `shp2pgsql`, then join on parcel number.
2. **Export from ArcGIS** — pull the existing feature layer out of the current
   `MappingArcGIS` setup as GeoJSON and import the same way.

A `scripts/load_geometry.py` stub is provided for whichever source you choose.

---

## Migration mapping (old → new)

| Legacy (.NET / ArcGIS)                         | This project (FastAPI / PostGIS)          |
|------------------------------------------------|-------------------------------------------|
| `CommonFunctions.MappingURL` (ArcGIS web app)  | MapLibre front end + this API             |
| `Munilogic_WebService.asmx` (SOAP)             | FastAPI REST endpoints                    |
| `CreateTemporaryData_new` / `GetTemporaryData` | `/api/v1/parcels` selection endpoints     |
| Parcel geometry in ArcGIS                       | `mapping.parcels.geom` in PostGIS         |
| `Prop_Main` in SQL Server (unchanged)          | Same — read-only source, synced to PostGIS|
```
