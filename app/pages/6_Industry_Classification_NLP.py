import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import db, ml_industry  # noqa: E402

st.set_page_config(page_title="Industry Classification (NLP)", layout="wide")
st.title("Industry Classification from Company Name (NLP)")
st.caption(
    "TF-IDF (character n-grams) + calibrated LinearSVC predicting "
    "`business_objective_code` from `name_en` alone — useful when activity "
    "codes are missing. Trained on the top "
    f"{ml_industry.TOP_N_CLASSES} most common industry codes."
)

companies = db.load_companies_slim()
activities = db.load_business_activities_current()
desc_lookup = db.load_objective_desc_lookup()

model = ml_industry.train_industry_model(companies, activities, desc_lookup)

c1, c2, c3 = st.columns(3)
c1.metric("Test accuracy", f"{model.accuracy*100:.1f}%")
c2.metric("Training examples", f"{model.n_train:,}")
c3.metric("Test examples", f"{model.n_test:,}")

st.divider()
st.subheader("Try it")
default_name = "GOLDEN DRAGON CONSTRUCTION AND TRADING CO., LTD."
name = st.text_input("Company name (English)", value=default_name)
if name.strip():
    preds = ml_industry.predict(model, name, top_k=5)
    preds["confidence"] = (preds["confidence"] * 100).round(1)
    st.dataframe(preds, use_container_width=True, hide_index=True)

st.divider()
c1, c2 = st.columns([1, 1])
with c1:
    st.subheader("Confusion matrix (test set)")
    cm_df = pd.DataFrame(model.confusion, index=model.classes, columns=model.classes)
    fig = px.imshow(
        cm_df,
        labels=dict(x="Predicted", y="Actual", color="Count"),
        color_continuous_scale="Blues",
    )
    fig.update_layout(height=550)
    st.plotly_chart(fig, use_container_width=True)

with c2:
    st.subheader("Classification report")
    st.text(model.report)

with st.expander("Class label -> Khmer description lookup"):
    st.dataframe(
        pd.DataFrame(
            {"code": model.classes, "description_kh": [desc_lookup.get(c, "") for c in model.classes]}
        ),
        use_container_width=True,
        hide_index=True,
    )
