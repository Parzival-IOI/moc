"""GeoJSON boundary loaders and DB<->GeoJSON pcode join-key helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent.parent

PROVINCE_GEOJSON = ROOT / "CambodiaProvinceBoundaries.geojson"
DISTRICT_GEOJSON = ROOT / "CambodiaDistrictBoundaries.geojson"
COMMUNE_GEOJSON = ROOT / "CambodiaCommuneBoundaries.geojson"

_DISTRICT_CODE_RE = re.compile(r"^\d{4}$")
_COMMUNE_CODE_RE = re.compile(r"^\d{6}$")


@st.cache_resource(show_spinner="Loading province boundaries...")
def load_provinces() -> dict:
    with open(PROVINCE_GEOJSON, encoding="utf-8") as f:
        return json.load(f)


@st.cache_resource(show_spinner="Loading district boundaries...")
def load_districts() -> dict:
    with open(DISTRICT_GEOJSON, encoding="utf-8") as f:
        return json.load(f)


@st.cache_resource(show_spinner="Loading commune boundaries...")
def load_communes() -> dict:
    with open(COMMUNE_GEOJSON, encoding="utf-8") as f:
        return json.load(f)


def add_province_key(df: pd.DataFrame, code_col: str = "province_code") -> pd.DataFrame:
    df = df.copy()
    df["pcode"] = "KH" + df[code_col].astype(str).str.zfill(2)
    df.loc[df[code_col].isna(), "pcode"] = pd.NA
    return df


def add_district_key(df: pd.DataFrame, code_col: str = "district_code") -> pd.DataFrame:
    df = df.copy()
    codes = df[code_col].astype(str)
    valid = codes.str.match(_DISTRICT_CODE_RE) & df[code_col].notna()
    df["pcode"] = pd.NA
    df.loc[valid, "pcode"] = "KH" + codes[valid]
    df["mappable"] = valid
    return df


def add_commune_key(df: pd.DataFrame) -> pd.DataFrame:
    """Join key for the commune choropleth.

    Uses `commune_repair.repair_commune_codes` to recover a subset of the
    malformed `commune_code` rows (see that module's docstring) before
    building the pcode. `df` must include `district_code` and
    `commune_name_kh` alongside `code_col` for the repair step to run.
    """
    from . import commune_repair

    repaired = commune_repair.repair_commune_codes(df)
    codes = repaired["commune_code_repaired"].astype(str)
    valid = codes.str.match(_COMMUNE_CODE_RE) & repaired["commune_code_repaired"].notna()

    df = df.copy()
    df["pcode"] = pd.NA
    df.loc[valid, "pcode"] = "KH" + codes[valid]
    df["mappable"] = valid
    df["commune_repair_status"] = repaired["commune_repair_status"].values
    return df
