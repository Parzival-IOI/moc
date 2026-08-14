import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import commune_repair, db  # noqa: E402

st.set_page_config(page_title="MOC Registry Thesis Dashboard", layout="wide")

st.title("Cambodia MOC Business Registry — Thesis Dashboard")
st.caption(
    "Exploratory analysis and ML prototypes over the Ministry of Commerce "
    "business registration registry, built for thesis scoping."
)

companies = db.load_companies_slim()
directors = db.load_directors_slim()
activities = db.load_business_activities_current()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Companies", f"{len(companies):,}")
c2.metric("Current directors", f"{len(directors):,}")
c3.metric("Provinces represented", companies["province_code"].nunique())
c4.metric(
    "Foreign directors",
    f"{(directors['country_code'] != 'KH').sum():,}",
)

st.divider()
st.subheader("Pages")
st.markdown(
    """
| Page | Thesis idea |
|---|---|
| **1 · Geographic Concentration** | Firm density by province/district/commune, HHI/Gini concentration index |
| **2 · Industry by Province** | `business_objective_code` × province cross-tab, industry specialization |
| **3 · Foreign Ownership Footprint** | Director nationality mix by province and industry |
| **4 · Name Linguistic Analysis** | `name_en` vs `name_kh` naming-convention patterns |
| **5 · Province Profile Dashboard** | Comparative province economic profile (volume, industry, gender, FDI) |
| **6 · Industry Classification (NLP)** | TF-IDF + LinearSVC predicting industry from company name |
| **7 · Bilingual Name Matching** | Unsupervised name_en ↔ name_kh similarity scorer, mismatch flagging |
| **8 · Name → Nationality Inference** | TF-IDF + LogisticRegression predicting director nationality from name spelling |
"""
)

st.divider()
with st.expander("Known data-quality caveats (see docs/thesis-project-ideas.md #18)"):
    bad_district = (
        companies["district_code"].astype(str).str.match(r"^\d{4}$") == False  # noqa: E712
    ).sum()
    bad_commune = (
        companies["commune_code"].astype(str).str.match(r"^\d{6}$") == False  # noqa: E712
    ).sum()
    st.write(
        f"- {bad_district:,} / {len(companies):,} rows have a malformed "
        "`district_code` and are excluded from the district map."
    )

    repaired = commune_repair.repair_commune_codes(companies)
    status = repaired["commune_repair_status"].value_counts()
    n_recovered = int(status.get("recovered", 0))
    n_unresolved = int(status.get("unresolved", 0)) + int(status.get("missing", 0))
    st.write(
        f"- {bad_commune:,} / {len(companies):,} rows have a malformed "
        "`commune_code`: the MOC API returned the Khmer commune **name** in "
        "the code field instead of a numeric code (and duplicated it into "
        "`commune_name_en`/`commune_name_kh` too). "
        f"**{n_recovered:,} of these are mechanically recovered** by "
        "matching the corrupted name against another row's well-formed code "
        "for the same commune within the same district (see "
        "`lib/commune_repair.py`); the map uses these repaired codes. "
        f"**{n_unresolved:,} remain unresolved** — no row anywhere in the "
        "dataset has a valid code for that commune name, so recovery would "
        "require an external gazetteer; these are excluded from the commune "
        "map rather than guessed."
    )
    st.write(
        f"- {companies['province_code'].isna().sum():,} rows have no "
        "province at all."
    )
