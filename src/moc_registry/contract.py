"""The API contract the sync relies on, checked before anything is written.

The baseline below is the set of field names and types seen in the live API
on 2027-01-02. Anything outside it (a new field, a changed type, a missing
core field, a filter that stops filtering) raises ContractError, and the run
stops. If a change turns out to be harmless, add the field here.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any


class ContractError(RuntimeError):
    def __init__(self, context: str, problems: list[str]) -> None:
        self.context = context
        self.problems = problems
        super().__init__(f"{context}: " + "; ".join(problems))


# Spec: "str" | "num" | "bool" | "coord" (string or number), {key: spec} for an
# object, [spec] for a list. Null is accepted anywhere; core fields are
# checked for presence separately.
def _strings(*names: str) -> dict[str, str]:
    return {name: "str" for name in names}


_GEO = {
    **_strings(
        "_id", "code", "commune_code", "createdAt", "desc", "district_code", "name_en",
        "name_kh", "note", "prefix", "province_code", "reference", "type_en", "type_kh",
        "updatedAt",
    ),
    "__v": "num",
    "is_active": "bool",
}
_ADDRESS = {
    **_strings(
        "commune_code", "country_code", "district_code", "foreign_address", "house_number",
        "other", "postcode", "province_code", "street_number", "village_code", "website",
    ),
    "latitude": "coord",
    "longitude": "coord",
    "commune": _GEO,
    "district": _GEO,
    "province": _GEO,
    "village": _GEO,
}
_DIRECTOR = {
    **_strings("first_name_en", "first_name_kh", "last_name_en", "last_name_kh", "type_code"),
    "is_board_director": "bool",
    "contact": _strings("email", "mobile_phone", "telephone"),
    "address": {**_ADDRESS, "country": _strings("name_en", "name_kh", "nationality_en", "nationality_kh")},
}
_CODED = _strings("code", "desc_kh")

COMPANY = {
    **_strings(
        "_id", "single_id", "name_en", "name_kh", "company_type", "status", "reg_date",
        "submitted_date",
    ),
    "address": _ADDRESS,
    "type": _strings("desc_en", "desc_kh", "parent_code"),
}
SEARCH = {
    "status": "num",
    "message": "str",
    "data": {"companies": [COMPANY], "pagination": {"page": "num", "limit": "num", "total": "num"}},
}
DETAIL = {
    "status": "num",
    "message": "str",
    "data": {
        **_strings(
            "_id", "single_id", "name_en", "name_kh", "status", "reg_date", "submittedAt",
            "type_code", "origin",
        ),
        "is_reregister": "bool",
        "address": _ADDRESS,
        "contact": _strings("email", "mobile_phone", "phone"),
        "employee": {k: "num" for k in ("total", "female", "total_foreigner", "female_foreigner")},
        "directors": [_DIRECTOR],
        "business_activities": [{"business_activity": _CODED, "business_objective": _CODED}],
    },
}

# Must be non-empty on every record.
_NON_EMPTY = ("_id", "single_id", "status", "reg_date")
# Must be present on every record.
_COMPANY_PRESENT = ("name_en", "name_kh", "company_type", "address", "type")
_DETAIL_PRESENT = ("name_en", "address", "contact", "employee", "directors", "business_activities")

# Fields every sampled record had. One record lacking such a field is a quirk
# of that record; every record lacking it means the API changed. Checked by
# preflight. "[]" steps into each item of a list.
_USUAL_SEARCH = (
    "submitted_date", "type.desc_en", "type.desc_kh", "type.parent_code",
    "address.province_code", "address.district_code", "address.house_number",
    "address.street_number", "address.latitude", "address.longitude", "address.commune",
    "address.district.name_en", "address.province.name_en", "address.village",
)
_USUAL_DETAIL = (
    "name_kh", "type_code", "submittedAt", "is_reregister",
    "address.province_code", "address.district_code", "address.commune_code",
    "contact.email", "contact.phone", "contact.mobile_phone",
    "employee.total", "employee.female", "employee.total_foreigner",
    "employee.female_foreigner",
    "directors[].first_name_en", "directors[].last_name_en", "directors[].type_code",
    "directors[].is_board_director", "directors[].address.country_code",
    "directors[].contact.email",
    "business_activities[].business_activity.code",
    "business_activities[].business_objective.code",
)

_LEAF_TYPES: dict[str, tuple[type, ...]] = {
    "str": (str,),
    "num": (int, float),
    "bool": (bool,),
    "coord": (str, int, float),
}


def _walk(value: Any, spec: Any, path: str, problems: set[str]) -> None:
    if value is None:
        return
    if isinstance(spec, dict):
        if not isinstance(value, dict):
            problems.add(f"{path or 'response'} is {type(value).__name__}, expected object")
            return
        for key, item in value.items():
            child = f"{path}.{key}" if path else key
            if key not in spec:
                problems.add(f"new field {child}")
            else:
                _walk(item, spec[key], child, problems)
    elif isinstance(spec, list):
        if not isinstance(value, list):
            problems.add(f"{path} is {type(value).__name__}, expected list")
            return
        for item in value:
            _walk(item, spec[0], f"{path}[]", problems)
    else:
        # bool is a subclass of int, so it needs its own test.
        if not isinstance(value, _LEAF_TYPES[spec]) or (isinstance(value, bool) and spec != "bool"):
            problems.add(f"{path} is {type(value).__name__}, expected {spec}")


def _check_core(record: Any, present: tuple[str, ...], where: str, problems: set[str]) -> None:
    if not isinstance(record, dict):
        problems.add(f"{where} is not an object")
        return
    for key in _NON_EMPTY:
        if not record.get(key):
            problems.add(f"{where}.{key} is missing or empty")
    for key in present:
        if key not in record:
            problems.add(f"{where}.{key} is missing")
    reg_date = record.get("reg_date")
    if isinstance(reg_date, str) and reg_date:
        try:
            datetime.fromisoformat(reg_date.replace("Z", "+00:00"))
        except ValueError:
            problems.add(f"{where}.reg_date is not an ISO date: {reg_date[:40]!r}")


def _objects_at(records: list[Any], parts: list[str]) -> list[dict[str, Any]]:
    objects = [r for r in records if isinstance(r, dict)]
    for part in parts:
        name, is_list = part.removesuffix("[]"), part.endswith("[]")
        children = [o.get(name) for o in objects]
        if is_list:
            children = [item for child in children if isinstance(child, list) for item in child]
        objects = [c for c in children if isinstance(c, dict)]
    return objects


def _check_usual(records: list[Any], paths: tuple[str, ...], where: str, problems: set[str]) -> None:
    for path in paths:
        *parents, leaf = path.split(".")
        holders = _objects_at(records, parents)
        if holders and not any(leaf in h for h in holders):
            problems.add(f"{where}.{path} is missing from every record")


def day_before(day: str) -> str:
    """reg_date is in UTC and may carry a time of day, while Cambodia is
    UTC+7, so a company on the boundary can read as the previous day."""
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def check_search(
    payload: Any, *, company_type: str, page: int, start_date: str | None = None
) -> None:
    """Validate one search page, including that the filters sent were applied."""
    context = f"search {company_type} page {page}" + (f" from {start_date}" if start_date else "")
    problems: set[str] = set()
    _walk(payload, SEARCH, "", problems)

    if not isinstance(payload, dict) or payload.get("status") != 1:
        message = payload.get("message") if isinstance(payload, dict) else None
        problems.add(f"status is not 1 (message: {str(message)[:100]!r})")
        raise ContractError(context, sorted(problems))

    data = payload.get("data")
    companies = data.get("companies") if isinstance(data, dict) else None
    pagination = data.get("pagination") if isinstance(data, dict) else None
    if not isinstance(companies, list) or not isinstance(pagination, dict):
        problems.add("data.companies or data.pagination is missing")
        raise ContractError(context, sorted(problems))

    if not isinstance(pagination.get("total"), int):
        problems.add("data.pagination.total is missing")
    if pagination.get("page") != page:
        problems.add(f"asked for page {page}, got page {pagination.get('page')!r}")

    for company in companies:
        _check_core(company, _COMPANY_PRESENT, "company", problems)
        if not isinstance(company, dict):
            continue
        parent = company.get("type")
        parent = parent.get("parent_code") if isinstance(parent, dict) else None
        if parent != company_type:
            problems.add(f"company_type filter ignored: got {parent!r} when asking for {company_type}")
        if start_date and str(company.get("reg_date") or "")[:10] < day_before(start_date):
            problems.add(f"date filter ignored: got a company registered before {start_date}")

    if problems:
        raise ContractError(context, sorted(problems))


def check_detail(payload: Any, *, source_id: str) -> None:
    context = f"detail {source_id}"
    problems: set[str] = set()
    _walk(payload, DETAIL, "", problems)
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(payload, dict) or payload.get("status") != 1 or not isinstance(data, dict):
        problems.add("status is not 1 or data is missing")
    else:
        _check_core(data, _DETAIL_PRESENT, "data", problems)
        if data.get("_id") != source_id:
            problems.add("returned a different company than the one requested")
    if problems:
        raise ContractError(context, sorted(problems))


def is_not_found(payload: Any) -> bool:
    return (
        isinstance(payload, dict)
        and payload.get("status") == -1
        and payload.get("message") == "Company not found"
    )


def preflight(client: Any, company_types: tuple[str, ...], page_limit: int) -> dict[str, int]:
    """Exercise both endpoints before a run. Returns each register's total."""
    register = company_types[0]
    totals: dict[str, int] = {}
    for company_type in company_types:
        payload = client.search(txt_search="", page=1, limit=page_limit, company_type=company_type)
        check_search(payload, company_type=company_type, page=1)
        totals[company_type] = payload["data"]["pagination"]["total"]
        if company_type == register:
            first = payload["data"]["companies"]

    problems: set[str] = set()
    empty = [t for t, total in totals.items() if total == 0]
    if empty:
        problems.add(f"register(s) returned no companies: {', '.join(empty)}")
        raise ContractError("preflight", sorted(problems))
    _check_usual(first, _USUAL_SEARCH, "company", problems)

    # Paging must advance.
    if totals[register] > page_limit:
        payload = client.search(txt_search="", page=2, limit=page_limit, company_type=register)
        check_search(payload, company_type=register, page=2)
        if {c["_id"] for c in payload["data"]["companies"]} & {c["_id"] for c in first}:
            problems.add("page 2 repeats companies from page 1")

    # The date filter must filter. The API silently ignores a date it cannot
    # read and returns everything, so test both directions.
    today = datetime.now(timezone.utc).date()
    for start in ((today - timedelta(days=30)).isoformat(), date(today.year + 2, 1, 1).isoformat()):
        payload = client.search(
            txt_search="", page=1, limit=page_limit, company_type=register,
            date_operator="GTE", start_date=start,
        )
        check_search(payload, company_type=register, page=1, start_date=start)
        if payload["data"]["pagination"]["total"] >= totals[register]:
            problems.add(f"date filter ignored: {start} returned the whole register")

    source_id = first[0]["_id"]
    detail = client.get_company_detail(source_id)
    check_detail(detail, source_id=source_id)
    _check_usual([detail["data"]], _USUAL_DETAIL, "data", problems)

    # Disappearance detection depends on this exact answer.
    if not is_not_found(client.get_company_detail("0" * 24)):
        problems.add("unknown company id no longer answers 'Company not found'")

    if problems:
        raise ContractError("preflight", sorted(problems))
    return totals


def check_totals(
    totals: dict[str, int], previous: dict[str, int], max_drop: float
) -> None:
    """A register shrinking sharply since the last good run is suspect data."""
    problems = []
    for company_type, before in previous.items():
        now = totals.get(company_type)
        # The absolute floor keeps tiny registers from tripping on one removal.
        if now is not None and before - now > max(5, before * max_drop):
            problems.append(
                f"{company_type} total fell from {before} to {now} "
                "(raise MOC_MAX_TOTAL_DROP if this is real)"
            )
    if problems:
        raise ContractError("register totals", problems)
