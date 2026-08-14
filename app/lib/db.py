"""Read-only cached loaders for the MOC registry SQLite database."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "moc.db"


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)


@st.cache_data(show_spinner="Loading companies...")
def load_companies_slim() -> pd.DataFrame:
    """Company rows without the raw JSON blobs."""
    cols = """
        single_id, name_en, name_kh, company_type, type_code, type_desc_en,
        type_desc_kh, company_sub_type, status, origin, is_reregister,
        reg_date, submitted_date, country_code,
        province_code, province_name_en, province_name_kh,
        district_code, district_name_en, district_name_kh,
        commune_code, commune_name_en, commune_name_kh,
        latitude, longitude,
        employee_total, employee_female,
        employee_total_foreigner, employee_female_foreigner
    """
    with _connect() as con:
        df = pd.read_sql_query(f"SELECT {cols} FROM companies", con)
    df["reg_date"] = pd.to_datetime(df["reg_date"], errors="coerce")
    df["submitted_date"] = pd.to_datetime(df["submitted_date"], errors="coerce")
    return df


@st.cache_data(show_spinner="Loading directors...")
def load_directors_slim() -> pd.DataFrame:
    cols = """
        single_id, first_name_en, last_name_en, first_name_kh, last_name_kh,
        type_code, is_board_director, country_code,
        province_code, district_code, commune_code
    """
    with _connect() as con:
        df = pd.read_sql_query(
            f"SELECT {cols} FROM company_directors WHERE is_current = 1", con
        )
    return df


@st.cache_data(show_spinner="Loading business activities...")
def load_business_activities_current() -> pd.DataFrame:
    cols = """
        single_id, business_objective_code, business_objective_desc_kh,
        business_activity_code, business_activity_desc_kh
    """
    with _connect() as con:
        df = pd.read_sql_query(
            f"SELECT {cols} FROM company_business_activities WHERE is_current = 1",
            con,
        )
    return df


@st.cache_data(show_spinner=False)
def load_objective_desc_lookup() -> pd.DataFrame:
    """One row per business_objective_code -> most common Khmer description."""
    acts = load_business_activities_current()
    acts = acts.dropna(subset=["business_objective_code"])
    lookup = (
        acts.groupby(["business_objective_code", "business_objective_desc_kh"])
        .size()
        .reset_index(name="n")
        .sort_values("n", ascending=False)
        .drop_duplicates("business_objective_code")
        .set_index("business_objective_code")["business_objective_desc_kh"]
    )
    return lookup
