import sys
from pathlib import Path

import numpy as np
import streamlit as st
from streamlit_folium import st_folium

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import db, geo, maps  # noqa: E402

st.set_page_config(page_title="Geographic Concentration", layout="wide")
st.title("Geographic Concentration of Firms")

companies = db.load_companies_slim()

level = st.radio("Admin level", ["province", "district", "commune"], horizontal=True)

if level == "province":
    df = geo.add_province_key(companies)
    geojson = geo.load_provinces()
elif level == "district":
    df = geo.add_district_key(companies)
    geojson = geo.load_districts()
else:
    df = geo.add_commune_key(companies)
    geojson = geo.load_communes()

if level == "commune":
    n_total = len(df)
    status_counts = df["commune_repair_status"].value_counts()
    n_original = int(status_counts.get("original", 0))
    n_recovered = int(status_counts.get("recovered", 0))
    n_mapped = n_original + n_recovered
    st.caption(
        f"{n_mapped:,} / {n_total:,} companies are shown on the map: "
        f"{n_original:,} had a well-formed commune_code, and "
        f"{n_recovered:,} were recovered by matching the corrupted commune "
        "name to another row's valid code within the same district (see "
        f"Home page data-quality note). {n_total - n_mapped:,} remain "
        "unresolved — no matching commune exists anywhere in the dataset "
        "for those rows, so they're excluded rather than guessed."
    )
elif level != "province":
    n_total = len(df)
    n_mapped = int(df["mappable"].sum())
    st.caption(
        f"{n_mapped:,} / {n_total:,} companies have a valid {level} code and "
        f"are shown on the map ({n_total - n_mapped:,} excluded — see Home "
        "page data-quality note)."
    )

df["count"] = 1
fmap = maps.render_choropleth(
    geojson,
    df,
    level=level,
    value_col="count",
    legend_name=f"Companies per {level}",
    value_label="Companies",
)
st_folium(fmap, width=None, height=560, returned_objects=[])

st.divider()
st.subheader("Concentration index (province level)")

province_counts = companies["province_code"].dropna().value_counts()
shares = province_counts / province_counts.sum()
hhi = float((shares**2).sum())
n = len(shares)
gini = float(
    (2 * np.arange(1, n + 1) - n - 1) @ np.sort(shares.values) / (n * shares.sum())
)

c1, c2 = st.columns(2)
c1.metric("Herfindahl-Hirschman Index (HHI)", f"{hhi:.3f}", help="0 = perfectly dispersed, 1 = one province has all firms")
c2.metric("Gini coefficient", f"{gini:.3f}", help="0 = perfectly equal distribution across provinces, 1 = maximal inequality")

st.bar_chart(province_counts.rename("companies"))
