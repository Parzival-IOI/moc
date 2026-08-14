import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import db  # noqa: E402

st.set_page_config(page_title="Province Profile Dashboard", layout="wide")
st.title("Comparative Province Economic Profile Dashboard")

companies = db.load_companies_slim()
directors = db.load_directors_slim()
activities = db.load_business_activities_current()
desc_lookup = db.load_objective_desc_lookup()

provinces = sorted(companies["province_name_en"].dropna().unique())
province = st.selectbox("Province", provinces, index=provinces.index("Phnom Penh") if "Phnom Penh" in provinces else 0)

prov_companies = companies[companies["province_name_en"] == province]
prov_single_ids = set(prov_companies["single_id"])
prov_directors = directors[directors["single_id"].isin(prov_single_ids)]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Companies", f"{len(prov_companies):,}")
c2.metric("Share of national total", f"{len(prov_companies)/len(companies)*100:.1f}%")
female_share = (
    prov_companies["employee_female"].sum() / prov_companies["employee_total"].sum() * 100
    if prov_companies["employee_total"].sum()
    else float("nan")
)
c3.metric("Workforce female share", f"{female_share:.1f}%")
foreign_share = (prov_directors["country_code"] != "KH").mean() * 100 if len(prov_directors) else float("nan")
c4.metric("Foreign director share", f"{foreign_share:.1f}%")

st.divider()
c1, c2 = st.columns(2)

with c1:
    st.subheader("Registrations over time")
    ts = (
        prov_companies.dropna(subset=["reg_date"])
        .set_index("reg_date")
        .resample("QE")
        .size()
    )
    st.plotly_chart(px.line(ts, labels={"value": "New registrations", "reg_date": "Quarter"}), use_container_width=True)

with c2:
    st.subheader("Top industries")
    acts = activities.dropna(subset=["business_objective_code"]).drop_duplicates("single_id")
    prov_ind = prov_companies[["single_id"]].merge(acts, on="single_id", how="inner")
    prov_ind["industry"] = prov_ind["business_objective_code"].map(desc_lookup).fillna(
        prov_ind["business_objective_code"]
    )
    top = prov_ind["industry"].value_counts().head(10).iloc[::-1]
    st.plotly_chart(px.bar(top, orientation="h", labels={"value": "Companies", "index": ""}), use_container_width=True)

st.divider()
st.subheader("All provinces, side by side")

summary = (
    companies.groupby("province_name_en")
    .agg(companies=("single_id", "count"))
    .reset_index()
)
dir_by_prov = (
    directors.merge(companies[["single_id", "province_name_en"]], on="single_id", how="left")
    .groupby("province_name_en")["country_code"]
    .apply(lambda s: (s != "KH").mean() * 100)
    .reset_index(name="foreign_director_pct")
)
summary = summary.merge(dir_by_prov, on="province_name_en", how="left")
summary = summary.sort_values("companies", ascending=False)

fig = px.scatter(
    summary,
    x="companies",
    y="foreign_director_pct",
    text="province_name_en",
    log_x=True,
    labels={"companies": "Companies (log scale)", "foreign_director_pct": "% foreign directors"},
    title="Firm volume vs. foreign-director share, all provinces",
)
fig.update_traces(textposition="top center")
st.plotly_chart(fig, use_container_width=True)

st.dataframe(summary.reset_index(drop=True), use_container_width=True)
