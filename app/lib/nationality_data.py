"""Shared training-frame prep for director-name -> country_code models.

Used by both the classical baseline (`ml_nationality.py`) and the deep
learning model (`app/models_dl/train_nationality.py`, `dl_nationality.py`)
so the two are trained on directly comparable data.
"""

from __future__ import annotations

import pandas as pd

TOP_N_COUNTRIES = 10
MAX_PER_CLASS = 5000
MIN_PER_CLASS = 30


def build_training_frame(directors: pd.DataFrame) -> pd.DataFrame:
    df = directors.dropna(subset=["first_name_en", "last_name_en", "country_code"]).copy()
    df["full_name"] = (df["first_name_en"] + " " + df["last_name_en"]).str.strip()
    df = df[df["full_name"] != ""]

    counts = df["country_code"].value_counts()
    top_countries = counts[counts >= MIN_PER_CLASS].head(TOP_N_COUNTRIES).index
    df = df[df["country_code"].isin(top_countries)]

    parts = [
        g.sample(min(len(g), MAX_PER_CLASS), random_state=42)
        for _, g in df.groupby("country_code")
    ]
    return pd.concat(parts, ignore_index=True)
