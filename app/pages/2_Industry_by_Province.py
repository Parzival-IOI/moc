import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import db  # noqa: E402

st.set_page_config(page_title="Industry by Province", layout="wide")
st.title("Industry Composition by Province")

companies = db.load_companies_slim()
activities = db.load_business_activities_current()
desc_lookup = db.load_objective_desc_lookup()

acts = activities.dropna(subset=["business_objective_code"]).drop_duplicates("single_id")
df = companies[["single_id", "province_name_en"]].merge(acts, on="single_id", how="inner")
df = df.dropna(subset=["province_name_en"])
df["industry"] = df["business_objective_code"].map(desc_lookup).fillna(
    df["business_objective_code"]
)

top_industries = df["industry"].value_counts().head(15).index
df_top = df[df["industry"].isin(top_industries)]

st.subheader("Top industries across provinces (heatmap)")
pivot = (
    df_top.groupby(["province_name_en", "industry"])
    .size()
    .reset_index(name="count")
)
heat = pivot.pivot(index="industry", columns="province_name_en", values="count").fillna(0)
fig = px.imshow(
    heat,
    aspect="auto",
    labels=dict(x="Province", y="Industry", color="Companies"),
    color_continuous_scale="YlOrRd",
)
fig.update_layout(height=650)
st.plotly_chart(fig, use_container_width=True)

st.divider()
st.subheader("Drill into a province")
province = st.selectbox(
    "Province", sorted(df["province_name_en"].unique())
)
prov_df = df[df["province_name_en"] == province]
industry_counts = prov_df["industry"].value_counts().head(12)
fig2 = px.bar(
    industry_counts.iloc[::-1],
    orientation="h",
    labels={"value": "Companies", "index": "Industry"},
    title=f"{province}: top declared industries",
)
st.plotly_chart(fig2, use_container_width=True)
