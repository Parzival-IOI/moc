"""Shared Leaflet/OpenStreetMap choropleth builder (folium + streamlit-folium)."""

from __future__ import annotations

import folium
import pandas as pd

CAMBODIA_CENTER = (12.5657, 104.9910)

PCODE_FIELD_BY_LEVEL = {
    "province": "ADM1_PCODE",
    "district": "ADM2_PCODE",
    "commune": "ADM3_PCODE",
}
NAME_FIELD_BY_LEVEL = {
    "province": "ADM1_EN",
    "district": "ADM2_EN",
    "commune": "ADM3_EN",
}
ZOOM_BY_LEVEL = {"province": 7, "district": 7, "commune": 8}


def render_choropleth(
    geojson: dict,
    df: pd.DataFrame,
    level: str,
    value_col: str,
    legend_name: str,
    value_label: str = "Value",
    fill_color: str = "YlOrRd",
) -> folium.Map:
    """Build a folium Choropleth over the given admin level.

    df must have a `pcode` column matching the GeoJSON's ADM*_PCODE field and
    the given value_col to color by.
    """
    pcode_field = PCODE_FIELD_BY_LEVEL[level]
    name_field = NAME_FIELD_BY_LEVEL[level]

    fmap = folium.Map(
        location=CAMBODIA_CENTER,
        zoom_start=ZOOM_BY_LEVEL[level],
        tiles="OpenStreetMap",
    )

    agg = df.dropna(subset=["pcode"]).copy()
    value_by_code = agg.groupby("pcode")[value_col].sum()

    # Attach the value directly onto each feature so tooltip + choropleth
    # can both read it, and features with no data still render (as 0).
    features = geojson["features"]
    lookup = value_by_code.to_dict()
    for feat in features:
        code = feat["properties"].get(pcode_field)
        feat["properties"]["_value"] = float(lookup.get(code, 0))

    choropleth_data = pd.DataFrame(
        {
            "pcode": [f["properties"].get(pcode_field) for f in features],
            "value": [f["properties"]["_value"] for f in features],
        }
    )

    folium.Choropleth(
        geo_data=geojson,
        data=choropleth_data,
        columns=["pcode", "value"],
        key_on=f"feature.properties.{pcode_field}",
        fill_color=fill_color,
        fill_opacity=0.75,
        line_opacity=0.3,
        legend_name=legend_name,
        nan_fill_color="lightgrey",
    ).add_to(fmap)

    folium.GeoJson(
        geojson,
        style_function=lambda _: {
            "fillOpacity": 0,
            "color": "transparent",
            "weight": 0,
        },
        tooltip=folium.GeoJsonTooltip(
            fields=[name_field, "_value"],
            aliases=["Name", value_label],
            localize=True,
        ),
    ).add_to(fmap)

    return fmap
