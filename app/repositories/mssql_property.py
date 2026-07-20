"""Read parcel/property rows from the SQL Server ``Prop_Main`` table.

This is the *source* side of the sync. We select the mapping-relevant core
columns plus an enriched JSON blob of display attributes — resolving lookup
codes to text (via the ``Lookup`` table) and the primary owner name (via
``Group_Contacts``), so the map popup shows real detail rather than raw IDs.
"""
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterator

from app.core.logging import get_logger
from app.db.mssql import mssql_connection

logger = get_logger(__name__)

# Columns pulled into dedicated PostGIS parcel columns.
CORE_COLUMNS = [
    "Unit_Id",
    "Parcel_Num",
    "Feature_Id",
    "Alternate_Parcel_Num",
    "Full_Address",
    "City",
    "State",
    "Zip",
    "Inactive",
]

# Enriched source query: Prop_Main + resolved lookups + primary owner.
# Lookup_Type values come from the MuniLogic DB documentation:
#   6=Land_Use, 13=Zoning_District, 607=Property_Type, 7=School_District.
_SELECT_SQL = """
SELECT
    p.Unit_Id, p.Parcel_Num, p.Feature_Id, p.Alternate_Parcel_Num,
    p.Full_Address, p.City, p.State, p.Zip, p.Inactive,
    p.Year_Built, p.Bedrooms, p.Full_Baths, p.Half_Baths, p.Total_Rooms,
    p.Acres, p.Lot_Area, p.Lot_Width, p.Lot_Depth, p.Living_Area,
    p.Land_Value, p.Improve_Value, p.Total_Value, p.Property_Tax,
    p.Sale_Date, p.Sale_Price, p.Deed_Book, p.Deed_Page,
    p.Legal_Description, p.Tax_Account_Number,
    lu.Description AS Land_Use,
    zn.Description AS Zoning,
    pt.Description AS Property_Type,
    sd.Description AS School_District,
    own.Owner_Name
FROM dbo.Prop_Main p
LEFT JOIN dbo.Lookup lu ON lu.Lookup_Type = 6   AND lu.Lookup_ID = p.Land_Use
LEFT JOIN dbo.Lookup zn ON zn.Lookup_Type = 13  AND zn.Lookup_ID = p.Zoning_District
LEFT JOIN dbo.Lookup pt ON pt.Lookup_Type = 607 AND pt.Lookup_ID = p.Property_Type
LEFT JOIN dbo.Lookup sd ON sd.Lookup_Type = 7   AND sd.Lookup_ID = p.School_District
OUTER APPLY (
    SELECT TOP 1 LTRIM(RTRIM(
        CASE WHEN ISNULL(gc.Business, '') <> '' THEN gc.Business
             ELSE LTRIM(RTRIM(ISNULL(gc.First_Name, '') + ' ' + ISNULL(gc.Last_Name, '')))
        END)) AS Owner_Name
    FROM dbo.Group_Contacts gc
    WHERE gc.Module_Id = 1 AND gc.Unit_Id = p.Unit_Id
    ORDER BY gc.Contact_Flag DESC, gc.Multiple_Id ASC
) own
"""

# Attribute grouping for display. Text/lookup fields kept even if short;
# numeric "characteristics" are dropped when zero (Marple leaves them unset).
_TEXT_ATTRS = [
    "Owner_Name", "Land_Use", "Zoning", "Property_Type", "School_District",
    "Legal_Description", "Deed_Book", "Deed_Page", "Tax_Account_Number",
]
_MONEY_ATTRS = ["Land_Value", "Improve_Value", "Total_Value", "Property_Tax", "Sale_Price"]
_CHAR_ATTRS = [
    "Year_Built", "Bedrooms", "Full_Baths", "Half_Baths", "Total_Rooms",
    "Acres", "Lot_Area", "Lot_Width", "Lot_Depth", "Living_Area",
]
_DATE_ATTRS = ["Sale_Date"]


def iter_properties(
    database: str | None = None,
    include_inactive: bool = False,
    batch_size: int = 1000,
) -> Iterator[dict[str, Any]]:
    """Yield enriched property rows from Prop_Main as normalized dicts.

    Args:
        database: SQL Server database (municipality/tenant) to read from.
        include_inactive: If False, only active parcels (Inactive = 0) are returned.
        batch_size: Cursor fetch size.
    """
    where = "" if include_inactive else " WHERE ISNULL(p.Inactive, 0) = 0"
    sql = _SELECT_SQL + where

    with mssql_connection(database) as conn:
        cursor = conn.cursor()
        cursor.execute(sql)
        columns = [d[0] for d in cursor.description]
        while True:
            rows = cursor.fetchmany(batch_size)
            if not rows:
                break
            for row in rows:
                yield _normalize(dict(zip(columns, row)))


def _normalize(record: dict[str, Any]) -> dict[str, Any]:
    """Split a raw enriched row into core columns + an ``attributes`` dict."""
    core = {
        "unit_id": record.get("Unit_Id"),
        "parcel_num": (record.get("Parcel_Num") or "").strip() or None,
        "feature_id": _clean(record.get("Feature_Id")),
        "alternate_parcel_num": _clean(record.get("Alternate_Parcel_Num")),
        "full_address": _clean(record.get("Full_Address")),
        "city": _clean(record.get("City")),
        "state": _clean(record.get("State")),
        "zip": _clean(record.get("Zip")),
        "inactive": bool(record.get("Inactive") or 0),
    }

    attributes: dict[str, Any] = {}
    for key in _TEXT_ATTRS:
        val = _jsonable(record.get(key))
        if val not in (None, ""):
            attributes[key] = val
    for key in _MONEY_ATTRS:
        val = _jsonable(record.get(key))
        if val is not None:
            attributes[key] = val
    for key in _CHAR_ATTRS:
        val = _jsonable(record.get(key))
        # Unset characteristics are stored as 0 (int/float) or "0" (varchar).
        if val in (None, 0, 0.0, "", "0", "0.0"):
            continue
        attributes[key] = val
    for key in _DATE_ATTRS:
        val = _jsonable(record.get(key))
        if val:
            attributes[key] = val

    core["attributes"] = attributes
    return core


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _jsonable(value: Any) -> Any:
    """Coerce SQL Server types (Decimal, datetime) to JSON-friendly values."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, str):
        return value.strip()
    return value
