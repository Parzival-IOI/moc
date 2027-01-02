"""Upsert logic: maps raw API payloads onto the schema and tracks changes.

Two entry points mirror the two API endpoints:
  - upsert_company_from_search(): one row from the search endpoint's `companies` list.
  - upsert_company_detail(): the full detail payload, including directors and
    business activities (synced as SCD2 history via sync_directors /
    sync_business_activities).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import psycopg

TRACKED_COMPANY_FIELDS = [
    "name_en",
    "name_kh",
    "company_type",
    "status",
    "province_code",
    "district_code",
    "commune_code",
    "village_code",
    "house_number",
    "street_number",
    "contact_email",
    "contact_phone",
    "contact_mobile_phone",
    "employee_total",
    "employee_female",
    "employee_total_foreigner",
    "employee_female_foreigner",
]

DIRECTOR_FIELDS = [
    "first_name_en",
    "first_name_kh",
    "last_name_en",
    "last_name_kh",
    "type_code",
    "is_board_director",
    "email",
    "telephone",
    "mobile_phone",
    "country_code",
    "province_code",
    "district_code",
    "commune_code",
    "village_code",
    "house_number",
    "street_number",
]

ACTIVITY_FIELDS = [
    "business_objective_code",
    "business_objective_desc_kh",
    "business_activity_code",
    "business_activity_desc_kh",
]


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalize(value: Any) -> str:
    return "" if value is None else str(value)


def _stringify(value: Any) -> str | None:
    return None if value is None else str(value)


def _blank_to_none(value: Any) -> Any:
    """For numeric columns, where PostgreSQL rejects an empty string."""
    return None if value == "" else value


def _bool_to_int(value: Any) -> int | None:
    return None if value is None else int(bool(value))


def _get_company(conn: psycopg.Connection, single_id: str) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM companies WHERE single_id = %s", (single_id,)
    ).fetchone()


def _coalesce_with_existing(
    values: dict[str, Any], existing: dict[str, Any], skip_keys: set[str]
) -> dict[str, Any]:
    """Merge semantics for a quarterly re-scrape: if this fetch came back
    with a null/empty value for a field that already has a known non-empty
    value on file, keep the value on file instead of overwriting it. The
    API can return sparse payloads (a field just isn't in this response),
    and a blind overwrite would silently erase previously-scraped data
    every quarter instead of merging with it."""
    merged = dict(values)
    existing_keys = existing.keys()
    for key, new_value in values.items():
        if key in skip_keys or new_value not in (None, ""):
            continue
        if key not in existing_keys:
            continue
        old_value = existing[key]
        if old_value not in (None, ""):
            merged[key] = old_value
    return merged


def _record_history(
    conn: psycopg.Connection,
    single_id: str,
    fetch_run_id: int | None,
    field_name: str,
    old_value: Any,
    new_value: Any,
) -> None:
    conn.execute(
        """INSERT INTO company_history
           (single_id, fetch_run_id, field_name, old_value, new_value, changed_at)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (single_id, fetch_run_id, field_name, _stringify(old_value), _stringify(new_value), _iso_now()),
    )


def _upsert_company_row(
    conn: psycopg.Connection,
    single_id: str,
    values: dict[str, Any],
    raw_json_col: str,
    raw_json_value: str,
    fetch_run_id: int | None,
    now: str,
) -> str:
    """Insert a new company row, or diff+update an existing one against
    TRACKED_COMPANY_FIELDS, logging any differences to company_history.
    Returns "created" | "updated" | "unchanged"."""
    existing = _get_company(conn, single_id)
    values = {**values, raw_json_col: raw_json_value}

    if existing is None:
        columns = {
            **values,
            "single_id": single_id,
            "first_seen_at": now,
            "last_seen_at": now,
            "created_at": now,
            "updated_at": now,
        }
        columns.setdefault("detail_fetched", 0)
        cols = list(columns.keys())
        conn.execute(
            f"INSERT INTO companies ({','.join(cols)}) VALUES ({','.join('%s' for _ in cols)})",
            [columns[c] for c in cols],
        )
        return "created"

    values = _coalesce_with_existing(values, existing, skip_keys={raw_json_col})

    changed = False
    if existing["missing_since"]:
        _record_history(conn, single_id, fetch_run_id, "missing_since", existing["missing_since"], None)
        values["missing_since"] = None
        changed = True

    for field_name in TRACKED_COMPANY_FIELDS:
        if field_name not in values:
            continue
        new_value = values[field_name]
        old_value = existing[field_name]
        if _normalize(new_value) != _normalize(old_value):
            _record_history(conn, single_id, fetch_run_id, field_name, old_value, new_value)
            changed = True

    update_values = {**values, "last_seen_at": now, "updated_at": now}
    if changed:
        update_values["last_changed_at"] = now

    set_clause = ", ".join(f"{col} = %s" for col in update_values)
    conn.execute(
        f"UPDATE companies SET {set_clause} WHERE single_id = %s",
        [*update_values.values(), single_id],
    )
    return "updated" if changed else "unchanged"


def upsert_company_from_search(
    conn: psycopg.Connection, company: dict[str, Any], fetch_run_id: int | None
) -> str:
    single_id = company["single_id"]
    addr = company.get("address") or {}
    village = addr.get("village") or {}
    commune = addr.get("commune") or {}
    district = addr.get("district") or {}
    province = addr.get("province") or {}
    type_info = company.get("type") or {}

    values = {
        "source_id": company.get("_id"),
        "name_en": company.get("name_en"),
        "name_kh": company.get("name_kh"),
        "company_type": company.get("company_type"),
        "type_desc_en": type_info.get("desc_en"),
        "type_desc_kh": type_info.get("desc_kh"),
        "type_parent_code": type_info.get("parent_code"),
        "status": company.get("status"),
        "reg_date": company.get("reg_date"),
        "submitted_date": company.get("submitted_date"),
        "country_code": addr.get("country_code"),
        "province_code": addr.get("province_code"),
        "province_name_en": province.get("name_en"),
        "province_name_kh": province.get("name_kh"),
        "district_code": addr.get("district_code"),
        "district_name_en": district.get("name_en"),
        "district_name_kh": district.get("name_kh"),
        "commune_code": addr.get("commune_code"),
        "commune_name_en": commune.get("name_en"),
        "commune_name_kh": commune.get("name_kh"),
        "village_code": addr.get("village_code"),
        "village_name_en": village.get("name_en"),
        "village_name_kh": village.get("name_kh"),
        "house_number": addr.get("house_number"),
        "street_number": addr.get("street_number"),
        "postcode": addr.get("postcode"),
        "foreign_address": addr.get("foreign_address"),
        "latitude": _blank_to_none(addr.get("latitude")),
        "longitude": _blank_to_none(addr.get("longitude")),
    }
    return _upsert_company_row(
        conn,
        single_id,
        values,
        raw_json_col="raw_search_json",
        raw_json_value=json.dumps(company, ensure_ascii=False),
        fetch_run_id=fetch_run_id,
        now=_iso_now(),
    )


def upsert_company_detail(
    conn: psycopg.Connection, detail: dict[str, Any], fetch_run_id: int | None
) -> str:
    single_id = detail["single_id"]
    addr = detail.get("address") or {}
    village = addr.get("village") or {}
    commune = addr.get("commune") or {}
    district = addr.get("district") or {}
    province = addr.get("province") or {}
    contact = detail.get("contact") or {}
    employee = detail.get("employee") or {}
    now = _iso_now()

    values = {
        "source_id": detail.get("_id"),
        "name_en": detail.get("name_en"),
        "name_kh": detail.get("name_kh"),
        "type_code": detail.get("type_code"),
        "status": detail.get("status"),
        "origin": detail.get("origin"),
        "is_reregister": _bool_to_int(detail.get("is_reregister")),
        "reg_date": detail.get("reg_date"),
        "submitted_date": detail.get("submittedAt"),
        "country_code": addr.get("country_code"),
        "province_code": addr.get("province_code"),
        "province_name_en": province.get("name_en"),
        "province_name_kh": province.get("name_kh"),
        "district_code": addr.get("district_code"),
        "district_name_en": district.get("name_en"),
        "district_name_kh": district.get("name_kh"),
        "commune_code": addr.get("commune_code"),
        "commune_name_en": commune.get("name_en"),
        "commune_name_kh": commune.get("name_kh"),
        "village_code": addr.get("village_code"),
        "village_name_en": village.get("name_en"),
        "village_name_kh": village.get("name_kh"),
        "house_number": addr.get("house_number"),
        "street_number": addr.get("street_number"),
        "postcode": addr.get("postcode"),
        "foreign_address": addr.get("foreign_address"),
        "latitude": _blank_to_none(addr.get("latitude")),
        "longitude": _blank_to_none(addr.get("longitude")),
        "contact_email": contact.get("email"),
        "contact_phone": contact.get("phone"),
        "contact_mobile_phone": contact.get("mobile_phone"),
        "employee_total": _blank_to_none(employee.get("total")),
        "employee_female": _blank_to_none(employee.get("female")),
        "employee_total_foreigner": _blank_to_none(employee.get("total_foreigner")),
        "employee_female_foreigner": _blank_to_none(employee.get("female_foreigner")),
        "detail_fetched": 1,
        "last_detail_synced_at": now,
    }
    result = _upsert_company_row(
        conn,
        single_id,
        values,
        raw_json_col="raw_detail_json",
        raw_json_value=json.dumps(detail, ensure_ascii=False),
        fetch_run_id=fetch_run_id,
        now=now,
    )
    sync_directors(conn, single_id, detail.get("directors") or [], fetch_run_id)
    sync_business_activities(conn, single_id, detail.get("business_activities") or [], fetch_run_id)
    return result


def _director_record(d: dict[str, Any]) -> dict[str, Any]:
    contact = d.get("contact") or {}
    addr = d.get("address") or {}
    return {
        "first_name_en": d.get("first_name_en"),
        "first_name_kh": d.get("first_name_kh"),
        "last_name_en": d.get("last_name_en"),
        "last_name_kh": d.get("last_name_kh"),
        "type_code": d.get("type_code"),
        "is_board_director": _bool_to_int(d.get("is_board_director")),
        "email": contact.get("email"),
        "telephone": contact.get("telephone"),
        "mobile_phone": contact.get("mobile_phone"),
        "country_code": addr.get("country_code"),
        "province_code": addr.get("province_code"),
        "district_code": addr.get("district_code"),
        "commune_code": addr.get("commune_code"),
        "village_code": addr.get("village_code"),
        "house_number": addr.get("house_number"),
        "street_number": addr.get("street_number"),
    }


def sync_directors(
    conn: psycopg.Connection, single_id: str, directors: list[dict[str, Any]], fetch_run_id: int | None
) -> None:
    """SCD2 sync: matches directors within a company by
    (first_name_en, last_name_en, type_code) since the API assigns no
    stable director ID. Closes rows that disappeared, inserts new/changed
    ones, leaves unchanged ones untouched."""
    now = _iso_now()
    current_rows = conn.execute(
        "SELECT * FROM company_directors WHERE single_id = %s AND is_current = 1",
        (single_id,),
    ).fetchall()
    current_by_key = {
        (row["first_name_en"] or "", row["last_name_en"] or "", row["type_code"] or ""): row
        for row in current_rows
    }

    seen_keys: set[tuple[str, str, str]] = set()
    for d in directors:
        record = _director_record(d)
        key = (record["first_name_en"] or "", record["last_name_en"] or "", record["type_code"] or "")
        seen_keys.add(key)

        existing = current_by_key.get(key)
        if existing is not None and all(
            _normalize(existing[f]) == _normalize(record[f]) for f in DIRECTOR_FIELDS
        ):
            continue

        if existing is not None:
            conn.execute(
                "UPDATE company_directors SET is_current = 0, valid_to = %s WHERE id = %s",
                (now, existing["id"]),
            )

        cols = [*record.keys(), "single_id", "valid_from", "is_current", "fetch_run_id"]
        vals = [*record.values(), single_id, now, 1, fetch_run_id]
        conn.execute(
            f"INSERT INTO company_directors ({','.join(cols)}) VALUES ({','.join('%s' for _ in cols)})",
            vals,
        )

    for key, row in current_by_key.items():
        if key not in seen_keys:
            conn.execute(
                "UPDATE company_directors SET is_current = 0, valid_to = %s WHERE id = %s",
                (now, row["id"]),
            )


def sync_business_activities(
    conn: psycopg.Connection,
    single_id: str,
    activities: list[dict[str, Any]],
    fetch_run_id: int | None,
) -> None:
    """SCD2 sync for the business_activities list, matched by
    (business_objective_code, business_activity_code)."""
    now = _iso_now()
    current_rows = conn.execute(
        "SELECT * FROM company_business_activities WHERE single_id = %s AND is_current = 1",
        (single_id,),
    ).fetchall()
    current_by_key = {
        (row["business_objective_code"] or "", row["business_activity_code"] or ""): row
        for row in current_rows
    }

    seen_keys: set[tuple[str, str]] = set()
    for a in activities:
        objective = a.get("business_objective") or {}
        activity = a.get("business_activity") or {}
        record = {
            "business_objective_code": objective.get("code"),
            "business_objective_desc_kh": objective.get("desc_kh"),
            "business_activity_code": activity.get("code"),
            "business_activity_desc_kh": activity.get("desc_kh"),
        }
        key = (record["business_objective_code"] or "", record["business_activity_code"] or "")
        seen_keys.add(key)

        existing = current_by_key.get(key)
        if existing is not None and all(
            _normalize(existing[f]) == _normalize(record[f]) for f in ACTIVITY_FIELDS
        ):
            continue

        if existing is not None:
            conn.execute(
                "UPDATE company_business_activities SET is_current = 0, valid_to = %s WHERE id = %s",
                (now, existing["id"]),
            )

        cols = [*record.keys(), "single_id", "valid_from", "is_current", "fetch_run_id"]
        vals = [*record.values(), single_id, now, 1, fetch_run_id]
        conn.execute(
            f"INSERT INTO company_business_activities ({','.join(cols)}) VALUES ({','.join('%s' for _ in cols)})",
            vals,
        )

    for key, row in current_by_key.items():
        if key not in seen_keys:
            conn.execute(
                "UPDATE company_business_activities SET is_current = 0, valid_to = %s WHERE id = %s",
                (now, row["id"]),
            )


def start_fetch_run(conn: psycopg.Connection, params: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO fetch_runs (started_at, status, params_json) VALUES (%s, 'running', %s) RETURNING id",
        (_iso_now(), json.dumps(params)),
    )
    return cur.fetchone()["id"]


def finish_fetch_run(conn: psycopg.Connection, fetch_run_id: int, status: str, **counters: Any) -> None:
    fields = {"finished_at": _iso_now(), "status": status, **counters}
    set_clause = ", ".join(f"{col} = %s" for col in fields)
    conn.execute(
        f"UPDATE fetch_runs SET {set_clause} WHERE id = %s",
        [*fields.values(), fetch_run_id],
    )


def new_companies_needing_detail(
    conn: psycopg.Connection, registered_from: str
) -> list[tuple[str, str]]:
    """(single_id, source_id) of companies registered on or after
    `registered_from` that have no detail yet."""
    rows = conn.execute(
        "SELECT single_id, source_id FROM companies "
        "WHERE source_id IS NOT NULL AND detail_fetched = 0 AND missing_since IS NULL "
        "AND reg_date >= %s ORDER BY reg_date",
        (registered_from,),
    ).fetchall()
    return [(row["single_id"], row["source_id"]) for row in rows]


def seen_companies_needing_detail(
    conn: psycopg.Connection, seen_since: str, synced_before: str
) -> list[tuple[str, str]]:
    """(single_id, source_id) of companies found by a sweep whose detail is
    absent or older than `synced_before`."""
    rows = conn.execute(
        "SELECT single_id, source_id FROM companies "
        "WHERE source_id IS NOT NULL AND last_seen_at >= %s AND missing_since IS NULL "
        "AND (detail_fetched = 0 OR last_detail_synced_at IS NULL OR last_detail_synced_at < %s) "
        "ORDER BY last_detail_synced_at IS NOT NULL, last_detail_synced_at",
        (seen_since, synced_before),
    ).fetchall()
    return [(row["single_id"], row["source_id"]) for row in rows]


def companies_not_seen_since(
    conn: psycopg.Connection, seen_since: str, company_types: tuple[str, ...]
) -> list[tuple[str, str]]:
    """(single_id, source_id) of companies in the swept registers that the
    sweep did not return and that are not already marked missing."""
    rows = conn.execute(
        "SELECT single_id, source_id FROM companies "
        "WHERE last_seen_at < %s AND missing_since IS NULL AND type_parent_code = ANY(%s)",
        (seen_since, list(company_types)),
    ).fetchall()
    return [(row["single_id"], row["source_id"]) for row in rows]


def count_companies(conn: psycopg.Connection) -> int:
    return conn.execute("SELECT count(*) AS n FROM companies").fetchone()["n"]


def mark_missing(conn: psycopg.Connection, single_id: str, fetch_run_id: int) -> None:
    now = _iso_now()
    conn.execute(
        "UPDATE companies SET missing_since = %s, last_changed_at = %s, updated_at = %s "
        "WHERE single_id = %s",
        (now, now, now, single_id),
    )
    _record_history(conn, single_id, fetch_run_id, "missing_since", None, now)


def last_successful_run(conn: psycopg.Connection) -> dict[str, Any] | None:
    """The newest successful run that recorded register totals."""
    return conn.execute(
        "SELECT started_at, register_totals FROM fetch_runs "
        "WHERE status = 'success' AND register_totals IS NOT NULL ORDER BY id DESC LIMIT 1"
    ).fetchone()
