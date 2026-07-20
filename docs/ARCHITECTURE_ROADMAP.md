# MuniLogic → GIS-Foundation: Architecture & Migration Roadmap

**Status:** Draft for stakeholder review
**Scope:** Conceptual architecture, current-state assessment, and a phased
strangler-fig migration plan for rebuilding MuniLogic on a GIS foundation.
**Reference implementation:** `munilogic-mapping-api` (this repository), proven
against the **Marple Township** tenant (`MUNI_CE_Marple`, 8,594 parcels).

---

## 1. Framing — what "GIS as the foundation" changes

Today ArcGIS Online is a **presentation layer**: it draws maps from data that
lives in the central SQL Server database. A GIS-foundation architecture inverts
this. **Location becomes the organizing principle** — every municipal object
(permit, code case, license, utility asset, work order, tax record, citizen
request) hangs off a spatial feature, and the parcel/feature identity is the
universal key that ties the domains together.

The shift in one line:

> **From** "the database has records, some of which we draw on a map"
> **to** "the map *is* the system — click a place and see everything about it."

---

## 2. Target architecture (5 layers + cross-cutting)

```
 ┌──────────────────────────────────────────────────────────────┐
 │ 5 · PRESENTATION   staff web · field mobile (offline) ·        │
 │                    public portal · dashboards   (map-centric)  │
 ├──────────────────────────────────────────────────────────────┤
 │ 4 · INTEGRATION / API   REST/GraphQL gateway + event bus       │
 ├──────────────────────────────────────────────────────────────┤
 │ 3 · DOMAIN SERVICES   permitting · code · licensing · billing ·│
 │        assets · 311   +  shared geoprocessing/spatial service  │
 │        (every record keyed to the persistent LOCATION ID)      │
 ├──────────────────────────────────────────────────────────────┤
 │ 2 · SYSTEMS-OF-RECORD BOUNDARY   county flows IN (ETL/events); │
 │        municipal data authored locally; master-data strategy   │
 ├──────────────────────────────────────────────────────────────┤
 │ 1 · SPATIAL DATA FOUNDATION   parcel fabric + reference layers │
 │        in PostGIS / Esri GDB;  durable LOCATION-ID spine       │
 ├──────────────────────────────────────────────────────────────┤
 │ 0 · AUTHORITATIVE UPSTREAM   county assessor parcels/deeds,    │
 │        state e-permitting, address authority (consumed, owned  │
 │        by others)                                              │
 └──────────────────────────────────────────────────────────────┘
   Cross-cutting (every layer): identity & access (SSO/RBAC/feature-level),
   audit & compliance, data governance, observability / backup / DR.
```

See `MuniLogic_GIS_Architecture.svg` for the full Esri-vs-open-source layer map.

---

## 3. The linchpin: the persistent Location ID

**This is the single most important design decision, and it must land first.**

Parcels split, merge, and get boundary corrections; county PINs are sometimes
retired or reused. If MuniLogic keys business records on the county PIN
(`Parcel_Num`), it loses the ability to trace a permit or code case back to
*the same place* after a parcel is re-drawn.

**Requirement:** an internal, immutable `location_id` (GUID) that:

- survives geometry edits, splits, and merges;
- maps to the *current* county `Parcel_Num` (which may change over time);
- references a **versioned** geometry (history retained, not overwritten);
- is the foreign key every domain record uses — never the raw PIN.

```
mapping.location            (durable identity — the spine)
  location_id   UUID  PK    ← the universal key
  current_parcel_num        ← may change; FK-ish link to county PIN
  status                    active | split | merged | retired
  created_at, retired_at

mapping.location_geometry   (versioned geometry)
  location_id  FK
  version, valid_from, valid_to
  geom  geometry(MultiPolygon, 4326)

mapping.parcels             (attribute cache, today) → gains location_id FK
Domain tables (permits, cases…) → key on location_id, NOT parcel_num
```

Splits/merges are modeled as lineage rows (parent → child `location_id`s), so a
2019 permit on a since-split parcel still resolves to a real place.

**Current gap:** the reference build keys on `parcel_num` (the anti-pattern).
Phase 1 introduces `location_id`. It is cheap now, expensive to retrofit later.

---

## 4. Current-state assessment (reference build)

The `munilogic-mapping-api` in this repo already implements a **vertical slice**
of the target: Layer 1 (partial), Layer 4 (REST), and a basic Layer 5.

| Target layer | Status | What exists today |
|---|---|---|
| 1 · Spatial foundation | 🟡 Partial | PostGIS 18; `mapping.parcels` with geometry for **8,524 / 8,594 (99.2%)** parcels; GIST index. **No** location-ID GUID, reference layers, or tile server. |
| 2 · SoR boundary | 🟡 Partial | County geometry + SQL Server `Prop_Main` attributes sync in (`scripts/sync_parcels.py`). **Manual batch only** — no scheduled/event ETL. |
| 3 · Domain services | 🔴 Missing | Parcels + attributes only. No permits/code/licensing on the map; no spatial-analysis service. |
| 4 · Integration / API | 🟢 Mostly | FastAPI REST: `/parcels`, `/parcels/{id}`, `/parcels/geojson`, `/selections` (the SOAP `CreateTemporaryData`/`GetTemporaryData` replacement). No event bus. |
| 5 · Presentation | 🟡 Partial | Staff web map (MapLibre) with rich click-through detail (owner, assessment, zoning via `Lookup` join, sale/deed). No search, mobile/offline, public portal, or dashboards. |
| Cross-cutting | 🔴 Missing | API is open — no auth/SSO/RBAC, audit logging, or DR. |

**Verdict:** the foundation slice is real and demonstrable, which de-risks the
plan below — the architecture is proven end-to-end on live data, not just drawn.

---

## 5. Phased migration — the strangler-fig approach

Rather than a big-bang rewrite, stand up the spatial foundation + location-ID
scheme first, then peel domains off the legacy .NET/ArcGIS monolith one at a
time, re-keying each to location as you go. The legacy system keeps running;
each phase moves one capability behind the new foundation until nothing is left.

### Phase 0 — Foundation slice ✅ *(done — this repo)*
- PostGIS stood up; parcel fabric loaded from county; SQL Server sync.
- REST API + MapLibre staff map; SOAP selection handshake replaced.
- **Exit criteria met:** click a Marple parcel, see its live attributes on a map.

### Phase 1 — Location-ID backbone & data foundation *(2–4 weeks)*
- Introduce `mapping.location` + versioned `location_geometry` (Section 3).
- Backfill `location_id` for all parcels; add lineage for known splits/merges.
- Finish geometry for the remaining **70** unmatched parcels.
- Reference layers: zoning, address points, rights-of-way (from county/local).
- **Exit:** every parcel has a durable GUID; geometry is versioned; 100% coverage.

### Phase 2 — Spatial services & tiling *(3–5 weeks)*
- Vector **tile server** (Martin / pg_tileserv) to scale past GeoJSON dumps and
  serve multiple layers efficiently.
- **Shared spatial-analysis service**: abutter/buffer ("parcels within N ft"),
  proximity, point-in-polygon, spatial joins for reporting.
- Address/owner **search** API + map search box.
- **Exit:** "notify all abutters within 200 ft of this parcel" works in one call.

### Phase 3 — First domain: Permitting *(4–6 weeks)*
- Expose permits keyed to `location_id` (migrated from SQL Server `Permit`).
- Map view: click a parcel → its permit history, statuses, inspections.
- Prove the write path: create/update a permit against a location.
- **Exit:** permitting fully usable from the map; legacy permit screens retired
  for pilot users.

### Phase 4 — Remaining domains, one at a time *(rolling, ~4–6 weeks each)*
- Code enforcement → licensing → tax/utility billing → assets → 311.
- Each re-keyed to `location_id`; each retired from the monolith as it lands.
- Keep transactional workflows (payments, permit state machines) in
  purpose-built domain stores — **join on `location_id`, do not push them into
  the spatial DB.**

### Phase 5 — Integration & events *(parallel, from Phase 3)*
- API gateway (Kong/APISIX or Azure APIM) fronting the services.
- Event bus (Kafka/RabbitMQ): when county geometry updates upstream, dependent
  records are flagged/re-linked via location lineage.
- Scheduled/event-driven ETL replacing manual sync; CDC on the county feed.

### Phase 6 — Presentation breadth *(parallel)*
- Field-mobile app with offline tile/data sync for inspectors.
- Public self-service portal with a citizen-facing map.
- Analytics dashboards (Superset/Grafana or ArcGIS Dashboards).

### Phase 7 — Cross-cutting hardening *(continuous)*
- SSO + RBAC + **feature-level** security (field staff ≠ public view).
- Immutable audit logging; data-governance / layer-ownership register.
- Observability, backup & DR; performance and load testing.

**Rough envelope:** a usable GIS-founded system with permitting live in
**~4–5 months**; full domain coverage and hardening a **12–18 month** program,
delivered incrementally with value at each phase.

---

## 6. Platform decision: Esri vs Open-Source

You asked to keep both options open. They can be mixed **per layer** — a hybrid
(PostGIS for storage, Esri Parcel Fabric + Field Maps on top) is common and
fully viable.

| Dimension | Esri Enterprise | Open-Source (this build) |
|---|---|---|
| **Migration friction** | Lowest — natural step from ArcGIS Online | Moderate — new stack, but foundation already proven here |
| **Parcel-fabric tooling** | Strongest (built-in split/merge lineage) | Build on PostGIS (Section 3 scheme) |
| **Field apps / offline** | ArcGIS Field Maps (turnkey) | Build (PWA / offline tiles) |
| **Licensing cost** | High, recurring, per-user | Software $0; pay only for infrastructure |
| **Vendor lock-in** | High | None |
| **Engineering ownership** | Lower (vendor-managed) | Higher (your team owns it) |
| **Spatial analysis** | GeoAnalytics, Utility Network | PostGIS + GEOS + pgRouting |
| **Staffing** | Esri-skilled GIS staff | Web/backend engineers + PostGIS |
| **Best when** | GIS-heavy, small dev team, budget for licenses | Cost/lock-in sensitive, strong dev team |

**Recommendation for MuniLogic:** an **open-source foundation with a hybrid
option held open**. Your actual usage is presentation + selection + domain
records by parcel — not heavy Esri-only analysis — and the open stack (already
working in this repo) removes recurring per-user licensing while keeping your
data in your own database. Keep Esri Parcel Fabric / Field Maps as a hybrid
option for parcel-lineage tooling and turnkey field apps if those prove costly
to build.

---

## 7. Key risks & mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Keying on county PIN instead of a GUID | Lost history after re-draws | **Phase 1 location-ID scheme (do first)** |
| Transactional logic pushed into the spatial DB | Poor performance, contention | Keep workflows in domain stores; join on `location_id` |
| "Whose parcel boundary is right" disputes | Data-trust erosion | Explicit SoR boundary: county owns geometry, city enriches |
| Big-bang rewrite | High failure risk | Strangler-fig: one domain at a time, legacy runs alongside |
| County geometry drift | Stale/mis-linked records | Event/CDC feed + lineage-based re-linking (Phase 5) |
| Open-source engineering burden | Delivery risk | Hybrid escape hatch (Esri for fabric/field) held open |

---

## 8. Immediate next actions

1. **Approve the Location-ID scheme** (Section 3) — it gates everything else.
2. Confirm target scope: which domains go first (recommend **Permitting**).
3. Confirm platform stance: open-source foundation, hybrid held open.
4. Source the reference layers (zoning, address points) from the county.
5. Begin **Phase 1** against Marple as the pilot tenant, then generalize
   multi-tenant (the sync already parameterizes the source database).

---

*Reference build:* `munilogic-mapping-api` — FastAPI + SQLAlchemy/GeoAlchemy2 +
PostGIS, source of truth SQL Server (`MUNI_CE_Marple`), join key `Parcel_Num`
(→ to be superseded by `location_id`).
