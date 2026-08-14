import re
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import db  # noqa: E402

st.set_page_config(page_title="Name Linguistic Analysis", layout="wide")
st.title("Company Name Linguistic Analysis")
st.caption("`name_en` vs `name_kh` naming-convention patterns (Track A #13).")

companies = db.load_companies_slim()
df = companies[["name_en", "name_kh"]].dropna()
df = df[(df["name_en"].str.strip() != "") & (df["name_kh"].str.strip() != "")]

LATIN_RE = re.compile(r"[A-Za-z]")

df = df.copy()
df["latin_chars_in_kh"] = df["name_kh"].str.count(LATIN_RE)
df["has_loanword"] = df["latin_chars_in_kh"] >= 2
df["name_en_len"] = df["name_en"].str.len()
df["name_kh_len"] = df["name_kh"].str.len()

c1, c2, c3 = st.columns(3)
c1.metric("Names analyzed", f"{len(df):,}")
c2.metric(
    "Khmer names with embedded Latin loanwords",
    f"{df['has_loanword'].mean()*100:.1f}%",
)
c3.metric("Avg. name_en length", f"{df['name_en_len'].mean():.1f} chars")

st.divider()
st.subheader("Common legal-form suffixes in name_en")
SUFFIXES = ["CO., LTD", "CO.,LTD", "LIMITED", "GROUP", "INVESTMENT", "TRADING", "IMPORT", "EXPORT", "CONSTRUCTION"]
suffix_counts = {
    s: int(df["name_en"].str.upper().str.contains(re.escape(s), regex=True).sum())
    for s in SUFFIXES
}
fig = px.bar(
    pd.Series(suffix_counts).sort_values(),
    orientation="h",
    labels={"value": "Companies", "index": ""},
    title="Frequency of common English business-naming tokens",
)
st.plotly_chart(fig, use_container_width=True)

st.divider()
st.subheader("Latin characters embedded in name_kh (loanword proxy)")
fig2 = px.histogram(
    df,
    x="latin_chars_in_kh",
    nbins=30,
    labels={"latin_chars_in_kh": "Latin characters found inside name_kh"},
)
st.plotly_chart(fig2, use_container_width=True)

with st.expander("Sample names with embedded English loanwords in name_kh"):
    st.dataframe(
        df[df["has_loanword"]][["name_en", "name_kh"]].sample(
            min(25, df["has_loanword"].sum()), random_state=1
        ),
        use_container_width=True,
    )

st.subheader("Name length: EN vs KH")
fig3 = px.scatter(
    df.sample(min(5000, len(df)), random_state=1),
    x="name_en_len",
    y="name_kh_len",
    opacity=0.3,
    labels={"name_en_len": "name_en length (chars)", "name_kh_len": "name_kh length (chars)"},
)
st.plotly_chart(fig3, use_container_width=True)
