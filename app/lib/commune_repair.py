"""Recover commune_code for rows where the MOC API returned the Khmer
commune name in the code field instead of the numeric code (see Home page
data-quality note; ~35% of rows are affected).

Recovery strategy — deliberately conservative, no fuzzy/phonetic guessing:
within the same district_code, some OTHER company row has the *same*
commune_name_kh (after stripping whitespace and the "ទី" ordinal marker,
e.g. "ទួលទំពូង១" vs "ទួលទំពូងទី ១") together with a well-formed 6-digit
commune_code. That code is reused for every malformed row sharing the same
normalized name in the same district — but only when the (district,
normalized name) pair maps to exactly one distinct code across the whole
dataset. Pairs with more than one candidate code are ambiguous and are left
unresolved rather than guessed. This mechanically recovers ~22% of the
malformed rows; the remainder have no matching commune anywhere in the
dataset and would need an external gazetteer to resolve.
"""

from __future__ import annotations

import re

import pandas as pd
import streamlit as st

_ORDINAL_RE = re.compile(r"ទី\s*")
_WHITESPACE_RE = re.compile(r"\s+")
_ZERO_WIDTH_SPACE = "​"
_COMMUNE_CODE_RE = re.compile(r"^\d{6}$")


def normalize_commune_name(name: str) -> str:
    if not isinstance(name, str):
        return ""
    name = name.replace(_ZERO_WIDTH_SPACE, "").strip()
    name = _ORDINAL_RE.sub("", name)
    return _WHITESPACE_RE.sub("", name)


@st.cache_data(show_spinner=False)
def build_recovery_lookup(companies: pd.DataFrame) -> pd.DataFrame:
    """Unambiguous (district_code, normalized name) -> commune_code map."""
    df = companies[["district_code", "commune_code", "commune_name_kh"]].copy()
    df["name_norm"] = df["commune_name_kh"].map(normalize_commune_name)
    df["is_valid"] = df["commune_code"].astype(str).str.match(_COMMUNE_CODE_RE)

    good = df[df["is_valid"]][["district_code", "name_norm", "commune_code"]].drop_duplicates()
    n_candidates = good.groupby(["district_code", "name_norm"])["commune_code"].transform("nunique")
    return good[n_candidates == 1].drop_duplicates(["district_code", "name_norm"])


@st.cache_data(show_spinner="Repairing commune codes...")
def repair_commune_codes(companies: pd.DataFrame) -> pd.DataFrame:
    """Returns companies with `commune_code_repaired` and `commune_repair_status`.

    Status is one of: "original" (already well-formed), "recovered"
    (repaired via unambiguous within-district name match), or "unresolved".
    """
    lookup = build_recovery_lookup(companies)

    df = companies.copy()
    df["name_norm"] = df["commune_name_kh"].map(normalize_commune_name)
    df["_is_valid"] = df["commune_code"].astype(str).str.match(_COMMUNE_CODE_RE)

    df = df.merge(
        lookup.rename(columns={"commune_code": "_recovered_code"}),
        on=["district_code", "name_norm"],
        how="left",
    )

    df["commune_code_repaired"] = df["commune_code"]
    recovered_mask = ~df["_is_valid"] & df["_recovered_code"].notna()
    df.loc[recovered_mask, "commune_code_repaired"] = df.loc[recovered_mask, "_recovered_code"]

    df["commune_repair_status"] = "unresolved"
    df.loc[df["_is_valid"], "commune_repair_status"] = "original"
    df.loc[recovered_mask, "commune_repair_status"] = "recovered"
    df.loc[df["commune_code"].isna() | (df["commune_code"].astype(str) == ""), "commune_repair_status"] = "missing"

    return df.drop(columns=["name_norm", "_is_valid", "_recovered_code"])
