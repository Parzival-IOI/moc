"""Daily and quarterly flows against a fake API and a real PostgreSQL.

The tables are dropped before every test, so this only runs against a database
whose name ends in "_test":

    MOC_TEST_DB_NAME=moc_test MOC_DB_PASSWORD=... \\
        uv run python -m unittest discover tests
"""

from __future__ import annotations

import copy
import dataclasses
import os
import time
import unittest
from datetime import date, timedelta
from unittest import mock

import httpx

TEST_DB = os.environ.get("MOC_TEST_DB_NAME", "")
if not TEST_DB.endswith("_test"):
    raise unittest.SkipTest("set MOC_TEST_DB_NAME to a database ending in _test")
os.environ["MOC_DB_NAME"] = TEST_DB
# Set before config loads .env, so tests can never message the real chat.
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["TELEGRAM_CHAT_ID"] = ""

from prefect.testing.utilities import prefect_test_harness

from moc_registry import contract, flows
from moc_registry.api_client import MocApiClient
from moc_registry.db import get_connection, init_db

TODAY = date.today()
OLD = "2015-01-01"
RECENT = (TODAY - timedelta(days=3)).isoformat()


def company(number: int, register: str = "INCORP", reg_date: str = OLD) -> dict:
    place = {"name_en": "Place", "name_kh": "ទីកន្លែង"}
    return {
        "_id": f"{number:024x}",
        "single_id": str(1000000000 + number),
        "name_en": f"COMPANY {number}",
        "name_kh": f"ក្រុមហ៊ុន {number}",
        "company_type": "Private Limited Company",
        "type": {"desc_en": "d", "desc_kh": "d", "parent_code": register},
        "address": {
            "province_code": "12", "district_code": "1201", "commune_code": "120101",
            "house_number": "1", "street_number": "2", "latitude": 0, "longitude": 0,
            "commune": place, "district": place, "province": place, "village": place,
        },
        "status": "APPROVED",
        "reg_date": f"{reg_date}T00:00:00.000Z",
        "submitted_date": f"{reg_date}T00:00:00.000Z",
    }


def detail(record: dict) -> dict:
    keys = ("_id", "single_id", "name_en", "name_kh", "status", "reg_date")
    return {
        **{k: record[k] for k in keys},
        "type_code": "PLC",
        "submittedAt": record["submitted_date"],
        "is_reregister": False,
        "address": record["address"],
        "contact": {"email": "", "phone": "", "mobile_phone": ""},
        "employee": {"total": 1, "female": 0, "total_foreigner": 0, "female_foreigner": 0},
        "directors": [{
            "first_name_en": "A", "last_name_en": "B", "first_name_kh": "ក",
            "last_name_kh": "ខ", "type_code": "DIR", "is_board_director": True,
            "contact": {"email": "", "telephone": "", "mobile_phone": ""},
            "address": {"country_code": "KH"},
        }],
        "business_activities": [{
            "business_objective": {"code": "1", "desc_kh": "a"},
            "business_activity": {"code": "2", "desc_kh": "b"},
        }],
    }


class FakeApi:
    """Stands in for MocApiClient. The attributes switch on misbehaviour."""

    def __init__(self) -> None:
        self.companies = [company(n) for n in range(1, 121)]
        self.companies += [company(500, "SOLE_PROP"), company(600, "GENE_PARNER"),
                           company(700, "FORIEGN")]
        self.detail_calls: list[str] = []
        self.ignore_date_filter = False
        self.extra_search_field = False
        self.bad_detail_id: str | None = None
        self.hidden_from_search: set[str] = set()
        self.drop_from_page_2 = 0

    def __call__(self) -> "FakeApi":
        return self

    def __enter__(self) -> "FakeApi":
        return self

    def __exit__(self, *exc_info: object) -> None:
        pass

    def search(self, txt_search="", page=1, limit=50, company_type="", date_operator="",
               start_date="") -> dict:
        found = [
            c for c in self.companies
            if c["type"]["parent_code"] == company_type
            and c["_id"] not in self.hidden_from_search
            and (not start_date or self.ignore_date_filter or c["reg_date"][:10] >= start_date)
        ]
        rows = copy.deepcopy(found[(page - 1) * limit : page * limit])
        if page == 2:
            rows = rows[self.drop_from_page_2:]
        if self.extra_search_field and rows and not start_date:
            rows[0]["surprise"] = 1
        return {"status": 1, "message": "Success", "data": {
            "companies": rows,
            "pagination": {"page": page, "limit": limit, "total": len(found)},
        }}

    def get_company_detail(self, company_id: str) -> dict:
        self.detail_calls.append(company_id)
        for record in self.companies:
            if record["_id"] == company_id:
                data = copy.deepcopy(detail(record))
                if company_id == self.bad_detail_id:
                    data["employee"]["total"] = "many"
                return {"status": 1, "message": "Success", "data": data}
        return {"status": -1, "message": "Company not found", "data": None}


def query(sql: str) -> list[dict]:
    with get_connection() as conn:
        return conn.execute(sql).fetchall()


def count(table: str, where: str = "true") -> int:
    return query(f"SELECT count(*) AS n FROM {table} WHERE {where}")[0]["n"]


class SyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.harness = prefect_test_harness(server_startup_timeout=120)
        cls.harness.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.harness.__exit__(None, None, None)

    def setUp(self) -> None:
        with get_connection() as conn:
            conn.execute(
                "DROP TABLE IF EXISTS company_history, company_directors, "
                "company_business_activities, companies, fetch_runs"
            )
        init_db()
        self.api = FakeApi()
        self.messages: list[str] = []
        for target, value in (
            ("MocApiClient", self.api),
            ("send_telegram_message", self.messages.append),
        ):
            patcher = mock.patch.object(flows, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def quarterly(self) -> None:
        time.sleep(1.1)  # timestamps have one-second resolution
        flows.quarterly_sync_flow()

    def last_status(self) -> str:
        return query("SELECT status FROM fetch_runs ORDER BY id DESC LIMIT 1")[0]["status"]

    def test_quarterly_loads_everything_and_resumes(self) -> None:
        self.quarterly()
        self.assertEqual(count("companies", "detail_fetched = 1"), 123)
        self.assertEqual(self.last_status(), "success")
        self.api.detail_calls.clear()
        self.quarterly()
        # Only preflight asks for detail: this quarter's is already on file.
        self.assertEqual(len(self.api.detail_calls), 2)

    def test_daily_fetches_only_new_companies(self) -> None:
        self.quarterly()
        self.api.companies.append(company(900, reg_date=RECENT))
        self.api.detail_calls.clear()
        flows.daily_sync_flow()
        self.assertEqual(count("companies"), 124)
        self.assertEqual(count("companies", "detail_fetched = 1"), 124)
        self.assertEqual(len(self.api.detail_calls), 3)  # two preflight, one new
        self.assertIn("COMPANY 900", self.messages[-1])

    def test_disappeared_then_reappeared(self) -> None:
        self.quarterly()
        gone = self.api.companies.pop(10)
        self.quarterly()
        self.assertEqual(count("companies", "missing_since IS NOT NULL"), 1)
        self.api.companies.append(gone)
        self.quarterly()
        self.assertEqual(count("companies", "missing_since IS NOT NULL"), 0)
        self.assertEqual(count("company_history", "field_name = 'missing_since'"), 2)

    def test_unlisted_but_existing_company_is_not_marked(self) -> None:
        self.quarterly()
        self.api.hidden_from_search.add(self.api.companies[10]["_id"])
        self.quarterly()
        self.assertEqual(count("companies", "missing_since IS NOT NULL"), 0)

    def test_mass_disappearance_marks_nothing(self) -> None:
        self.quarterly()
        del self.api.companies[10:20]
        loose = dataclasses.replace(flows.settings, max_total_drop=0.5)
        with mock.patch.object(flows, "settings", loose):
            self.quarterly()
        self.assertEqual(count("companies", "missing_since IS NOT NULL"), 0)
        self.assertTrue(any("Nothing marked missing" in m for m in self.messages))

    def test_register_total_drop_blocks(self) -> None:
        self.quarterly()
        del self.api.companies[10:20]
        with self.assertRaises(contract.ContractError):
            self.quarterly()
        self.assertEqual(self.last_status(), "blocked")

    def test_new_field_blocks_before_anything_is_written(self) -> None:
        self.api.extra_search_field = True
        with self.assertRaises(contract.ContractError):
            self.quarterly()
        self.assertEqual(count("companies"), 0)
        self.assertEqual(self.last_status(), "blocked")
        self.assertIn("new field data.companies[].surprise", self.messages[-1])

    def test_ignored_date_filter_blocks(self) -> None:
        self.api.ignore_date_filter = True
        with self.assertRaises(contract.ContractError):
            flows.daily_sync_flow()
        self.assertEqual(count("companies"), 0)
        self.assertIn("date filter ignored", self.messages[-1])

    def test_changed_detail_stops_the_run(self) -> None:
        self.api.bad_detail_id = self.api.companies[60]["_id"]
        with self.assertRaises(contract.ContractError):
            self.quarterly()
        self.assertEqual(self.last_status(), "blocked")
        # The first batch was saved, nothing after the bad record was.
        self.assertEqual(count("companies", "detail_fetched = 1"), 60)

    def test_incomplete_sweep_marks_nothing(self) -> None:
        self.quarterly()
        self.api.drop_from_page_2 = 10
        with self.assertRaises(RuntimeError):
            self.quarterly()
        self.assertEqual(self.last_status(), "failed")
        self.assertEqual(count("companies", "missing_since IS NOT NULL"), 0)

    def test_daily_skips_while_another_run_holds_the_lock(self) -> None:
        with flows._run_lock(wait=True):
            flows.daily_sync_flow()
        self.assertEqual(count("fetch_runs"), 0)


class DateFilterTests(unittest.TestCase):
    def check(self, reg_date: str) -> None:
        payload = {"status": 1, "message": "Success", "data": {
            "companies": [company(1, reg_date=reg_date)],
            "pagination": {"page": 1, "limit": 50, "total": 1},
        }}
        contract.check_search(payload, company_type="INCORP", page=1, start_date="2026-12-10")

    def test_timezone_boundary_is_allowed(self) -> None:
        self.check("2026-12-09")

    def test_older_company_is_not(self) -> None:
        with self.assertRaises(contract.ContractError):
            self.check("2026-12-08")


class ClientTests(unittest.TestCase):
    def client(self, response: httpx.Response) -> MocApiClient:
        client = MocApiClient(base_url="http://fake")
        client._client = httpx.Client(
            base_url="http://fake", transport=httpx.MockTransport(lambda _: response)
        )
        return client

    def test_html_instead_of_json(self) -> None:
        with self.assertRaises(contract.ContractError):
            self.client(httpx.Response(200, text="<html>")).get_company_detail("x")

    def test_endpoint_gone(self) -> None:
        with self.assertRaises(contract.ContractError):
            self.client(httpx.Response(404)).get_company_detail("x")


if __name__ == "__main__":
    unittest.main()
