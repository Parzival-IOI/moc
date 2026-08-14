import sys
from pathlib import Path

import plotly.express as px
import streamlit as st
from streamlit_folium import st_folium

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import db, geo, maps  # noqa: E402

st.set_page_config(page_title="Foreign Ownership Footprint", layout="wide")
st.title("Foreign Ownership / Participation Footprint")

companies = db.load_companies_slim()
directors = db.load_directors_slim()
activities = db.load_business_activities_current()
desc_lookup = db.load_objective_desc_lookup()

directors_geo = directors.drop(columns=["province_code"]).merge(
    companies[["single_id", "province_code"]], on="single_id", how="left"
)
directors_geo["is_foreign"] = directors_geo["country_code"] != "KH"

st.subheader("Foreign-director share by province")
prov_stats = (
    directors_geo.dropna(subset=["province_code"])
    .groupby("province_code")["is_foreign"]
    .mean()
    .reset_index(name="foreign_share")
)
prov_stats["foreign_share_pct"] = prov_stats["foreign_share"] * 100

geo_df = geo.add_province_key(prov_stats)
geojson = geo.load_provinces()
fmap = maps.render_choropleth(
    geojson,
    geo_df,
    level="province",
    value_col="foreign_share_pct",
    legend_name="% foreign directors",
    value_label="% foreign",
)
st_folium(fmap, width=None, height=560, returned_objects=[])

st.divider()
c1, c2 = st.columns(2)

with c1:
    st.subheader("Director nationality mix (top 12, excl. Cambodia)")
    nat_counts = (
        directors[directors["country_code"] != "KH"]["country_code"]
        .value_counts()
        .head(12)
    )
    fig = px.bar(nat_counts.iloc[::-1], orientation="h", labels={"value": "Directors", "index": "Country code"})
    st.plotly_chart(fig, use_container_width=True)

with c2:
    st.subheader("Foreign-director share by industry (top 12)")
    acts = activities.dropna(subset=["business_objective_code"]).drop_duplicates("single_id")
    ind = directors_geo.merge(acts[["single_id", "business_objective_code"]], on="single_id", how="inner")
    ind["industry"] = ind["business_objective_code"].map(desc_lookup).fillna(ind["business_objective_code"])
    top_ind = ind["industry"].value_counts().head(12).index
    ind_stats = (
        ind[ind["industry"].isin(top_ind)]
        .groupby("industry")["is_foreign"]
        .mean()
        .sort_values()
        * 100
    )
    fig2 = px.bar(ind_stats, orientation="h", labels={"value": "% foreign directors", "industry": ""})
    st.plotly_chart(fig2, use_container_width=True)
