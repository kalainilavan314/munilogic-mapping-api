"""Read municipal domain records (permits, code cases, licenses) from SQL Server.

This is the *domain-services* layer of the GIS-foundation architecture: business
records stay in their system of record (SQL Server) and are joined to a place by
the location key. NOTE: in MuniLogic each module has its own ``Unit_Id`` space,
so domain records link to a property by **Parcel_Num**, not Unit_Id. We never
copy transactional data into PostGIS — we read it live, keyed by location.
"""
from typing import Any

from app.core.logging import get_logger
from app.db.mssql import mssql_connection

logger = get_logger(__name__)

# MuniLogic status codes are small enums (see Lookup_Type 34: 1=Open, 3=Completed).
_STATUS = {0: "New", 1: "Open", 2: "Closed", 3: "Completed", 4: "Void"}


def _status(v: Any) -> str | None:
    if v is None:
        return None
    return _STATUS.get(int(v), f"Status {v}")


def _date(d: Any) -> str | None:
    """ISO date, treating MuniLogic's 1900-01-01 sentinel as empty."""
    if d is None or getattr(d, "year", 0) <= 1901:
        return None
    return d.date().isoformat()


def record_counts(parcel_num: str, database: str | None = None) -> dict[str, int]:
    """Count permits / code cases / licenses at a location, in one round-trip."""
    sql = """
        SELECT
            (SELECT COUNT(*) FROM dbo.Permit    WHERE Parcel_Num = ?) AS permits,
            (SELECT COUNT(*) FROM dbo.Code_Case WHERE Parcel_Num = ?) AS code_cases,
            (SELECT COUNT(*) FROM dbo.License   WHERE Parcel_Num = ?) AS licenses
    """
    with mssql_connection(database) as conn:
        cur = conn.cursor()
        cur.execute(sql, parcel_num, parcel_num, parcel_num)
        row = cur.fetchone()
        return {"permits": row[0], "code_cases": row[1], "licenses": row[2]}


def permits_for_parcel(parcel_num: str, limit: int = 25, database: str | None = None) -> list[dict]:
    sql = f"""
        SELECT TOP {int(limit)} Unit_Id, Application_Date, Status,
               LEFT(ISNULL(NULLIF(Site_Notes, ''), ISNULL(Approval_Notes, '')), 120) AS notes
        FROM dbo.Permit
        WHERE Parcel_Num = ?
        ORDER BY Application_Date DESC
    """
    out: list[dict] = []
    with mssql_connection(database) as conn:
        cur = conn.cursor()
        cur.execute(sql, parcel_num)
        for pid, date_val, status_val, notes in cur.fetchall():
            out.append(
                {
                    "kind": "permit",
                    "id": pid,
                    "date": date_val.date().isoformat() if date_val else None,
                    "status": _status(status_val),
                    "notes": (notes or "").strip() or None,
                }
            )
    return out


# Sub-permit types (Permit_Type.Asset_Id) resolve via Lookup_Type 286 in MuniLogic:
# 1=Building, 3=Electrical, 4=Misc, 5=Plumbing, 9=Use & Occupancy, 14=Mechanical, ...
_PERMIT_TYPE_LOOKUP = 286


def permit_detail(permit_id: int, database: str | None = None) -> dict | None:
    """Full detail for one permit: header + its sub-permit types + inspections."""
    with mssql_connection(database) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT Unit_Id, Parcel_Num, Application_Date, Status, Zoning,
                   LEFT(ISNULL(Site_Notes, ''), 300) AS site_notes,
                   LEFT(ISNULL(Approval_Notes, ''), 300) AS approval_notes
            FROM dbo.Permit WHERE Unit_Id = ?
            """,
            permit_id,
        )
        row = cur.fetchone()
        if row is None:
            return None
        detail = {
            "id": row[0],
            "parcel_num": (row[1] or "").strip() or None,
            "application_date": row[2].date().isoformat() if row[2] else None,
            "status": _status(row[3]),
            "site_notes": (row[5] or "").strip() or None,
            "approval_notes": (row[6] or "").strip() or None,
            "types": [],
            "inspection_count": 0,
        }

        cur.execute(
            f"""
            SELECT lk.Description, pt.Asset_Id, pt.Status,
                   pt.Issued_Date, pt.Expiration_Date, pt.Use_Occupancy_Date
            FROM dbo.Permit_Type pt
            LEFT JOIN dbo.Lookup lk
                   ON lk.Lookup_Type = {_PERMIT_TYPE_LOOKUP} AND lk.Lookup_ID = pt.Asset_Id
            WHERE pt.Unit_Id = ?
            ORDER BY pt.Sequence_Number
            """,
            permit_id,
        )
        for desc, aid, st, issued, expires, uo in cur.fetchall():
            detail["types"].append(
                {
                    "name": (desc or f"Type {aid}"),
                    "status": _status(st),
                    "issued": issued.date().isoformat() if issued else None,
                    "expires": expires.date().isoformat() if expires else None,
                    "use_occupancy": uo.date().isoformat() if uo else None,
                }
            )

        try:
            cur.execute("SELECT COUNT(*) FROM dbo.Permit_Inspection WHERE Unit_Id = ?", permit_id)
            detail["inspection_count"] = cur.fetchone()[0]
        except Exception:  # table shape varies by tenant; non-fatal
            pass

        return detail


def code_cases_for_parcel(parcel_num: str, limit: int = 25, database: str | None = None) -> list[dict]:
    sql = f"""
        SELECT TOP {int(limit)} Unit_Id, Case_Date, Status,
               LEFT(ISNULL(NULLIF(Details, ''), ISNULL(Status_Notes, '')), 120) AS notes
        FROM dbo.Code_Case
        WHERE Parcel_Num = ?
        ORDER BY Case_Date DESC
    """
    return _rows(sql, parcel_num, database, kind="code_case")


def licenses_for_parcel(parcel_num: str, limit: int = 25, database: str | None = None) -> list[dict]:
    # Resolve the license type name from Admin_License_Generic_Type.
    sql = f"""
        SELECT TOP {int(limit)} l.Unit_Id, l.Application_Date, l.Status,
               ISNULL(t.Name, '') AS notes
        FROM dbo.License l
        LEFT JOIN dbo.Admin_License_Generic_Type t
               ON t.Generic_License_Type_Id = l.License_Type
        WHERE l.Parcel_Num = ?
        ORDER BY l.Application_Date DESC
    """
    return _rows(sql, parcel_num, database, kind="license")


def _rows(sql: str, parcel_num: str, database: str | None, kind: str) -> list[dict]:
    out: list[dict] = []
    with mssql_connection(database) as conn:
        cur = conn.cursor()
        cur.execute(sql, parcel_num)
        for row in cur.fetchall():
            rid, date_val, status_val, notes = row[0], row[1], row[2], row[3]
            out.append(
                {
                    "kind": kind,
                    "id": rid,
                    "date": date_val.date().isoformat() if date_val else None,
                    "status": _status(status_val),
                    "notes": (notes or "").strip() or None,
                }
            )
    return out


def code_case_detail(case_id: int, database: str | None = None) -> dict | None:
    """A code case: header + its violations (Code_Violation, linked by Unit_Id)."""
    with mssql_connection(database) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT Unit_Id, Parcel_Num, Case_Date, Status, Priority,
                   LEFT(ISNULL(Details, ''), 400) AS details,
                   LEFT(ISNULL(Comments, ''), 300) AS comments,
                   Due_Date, Completed_Date_Time
            FROM dbo.Code_Case WHERE Unit_Id = ?
            """,
            case_id,
        )
        r = cur.fetchone()
        if r is None:
            return None
        detail = {
            "id": r[0],
            "parcel_num": (r[1] or "").strip() or None,
            "case_date": r[2].date().isoformat() if r[2] else None,
            "status": _status(r[3]),
            "priority": r[4],
            "details": (r[5] or "").strip() or None,
            "comments": (r[6] or "").strip() or None,
            "due_date": _date(r[7]),
            "completed_date": _date(r[8]),
            "violations": [],
        }
        cur.execute(
            """
            SELECT Violation_Date, LEFT(ISNULL(Ordinance_Description, ''), 200),
                   Ordinance_Number_Text, Date_Corrected, Compliance_Date
            FROM dbo.Code_Violation WHERE Unit_Id = ?
            ORDER BY Sequence_Number
            """,
            case_id,
        )
        for vd, desc, ordn, corrected, compliance in cur.fetchall():
            detail["violations"].append(
                {
                    "date": _date(vd),
                    "description": (desc or "").strip() or None,
                    "ordinance": (ordn or "").strip() or None,
                    "corrected": _date(corrected),
                    "compliance_date": _date(compliance),
                }
            )
        return detail


def license_detail(license_id: int, database: str | None = None) -> dict | None:
    """A license: header (with resolved type) + insurance/policy items."""
    with mssql_connection(database) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT l.Unit_Id, l.Parcel_Num, l.Application_Date, l.Status,
                   ISNULL(t.Name, '') AS type_name,
                   LEFT(ISNULL(l.Status_Notes, ''), 300) AS notes,
                   l.Liability_Policy_Number, l.Liability_Expiration_Date,
                   l.Workers_Comp_Policy_Number, l.Workers_Comp_Expiration_Date,
                   l.Disability_Policy_Number, l.Disability_Expiration_Date
            FROM dbo.License l
            LEFT JOIN dbo.Admin_License_Generic_Type t
                   ON t.Generic_License_Type_Id = l.License_Type
            WHERE l.Unit_Id = ?
            """,
            license_id,
        )
        r = cur.fetchone()
        if r is None:
            return None

        def _exp(d):
            # MuniLogic uses 1900-01-01 as an "empty" date sentinel.
            return d.date().isoformat() if d and d.year > 1901 else None

        insurance = []
        for label, pol, exp in [
            ("Liability", r[6], r[7]),
            ("Workers' Comp", r[8], r[9]),
            ("Disability", r[10], r[11]),
        ]:
            pol = (pol or "").strip()
            if pol or _exp(exp):
                insurance.append({"kind": label, "policy": pol or None, "expires": _exp(exp)})

        return {
            "id": r[0],
            "parcel_num": (r[1] or "").strip() or None,
            "application_date": r[2].date().isoformat() if r[2] else None,
            "status": _status(r[3]),
            "type": (r[4] or "").strip() or None,
            "notes": (r[5] or "").strip() or None,
            "insurance": insurance,
        }
