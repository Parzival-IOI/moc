import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import db, dl_nationality, ml_nationality  # noqa: E402

st.set_page_config(page_title="Name -> Nationality Inference", layout="wide")
st.title("Name-Based Nationality Inference")
st.info(
    "**Ethical framing:** this model predicts a statistical labor-market "
    "proxy learned from name-spelling correlations in this registry. It is "
    "not a claim about any individual's actual nationality or identity, and "
    "should not be used to make decisions about a specific person.",
    icon="⚠️",
)

dl_ready = dl_nationality.is_available()
model_choice = st.radio(
    "Model",
    ["Classical baseline (TF-IDF + LogisticRegression)", "Deep learning (char-BiLSTM)"],
    horizontal=True,
    disabled=not dl_ready,
    help=None if dl_ready else "Run `uv run python app/models_dl/train_nationality.py` first.",
)
use_dl = model_choice.startswith("Deep learning")

if use_dl:
    st.caption(
        "Character-level embedding -> single-layer BiLSTM -> linear classifier "
        "(PyTorch), trained on the same director names and top "
        f"{ml_nationality.TOP_N_COUNTRIES} nationalities as the classical "
        "baseline, via `app/models_dl/train_nationality.py`."
    )
    model = dl_nationality.load_model()
    accuracy, n_train, classes = model.accuracy, model.n_train, model.classes
    confusion, report, class_counts = model.confusion, model.report, model.class_counts
else:
    st.caption(
        "TF-IDF (character n-grams) + LogisticRegression predicting director "
        "`country_code` from `first_name_en` + `last_name_en` spelling patterns, "
        f"trained on the top {ml_nationality.TOP_N_COUNTRIES} best-represented "
        "nationalities in the current director roster."
    )
    directors = db.load_directors_slim()
    model = ml_nationality.train_nationality_model(directors)
    accuracy, n_train, classes = model.accuracy, model.n_train, model.classes
    confusion, report, class_counts = model.confusion, model.report, model.class_counts

c1, c2, c3 = st.columns(3)
c1.metric("Test accuracy", f"{accuracy*100:.1f}%")
c2.metric("Training examples", f"{n_train:,}")
c3.metric("Classes", len(classes))

st.divider()
st.subheader("Try it")
name = st.text_input("Director full name (English spelling)", value="SOK Dara")
if name.strip():
    if use_dl:
        preds = dl_nationality.predict(model, name, top_k=5)
    else:
        preds = ml_nationality.predict(model, name, top_k=5)
    preds["confidence"] = (preds["confidence"] * 100).round(1)
    st.dataframe(preds, use_container_width=True, hide_index=True)

st.divider()
c1, c2 = st.columns([1, 1])
with c1:
    st.subheader("Confusion matrix (test set)")
    cm_df = pd.DataFrame(confusion, index=classes, columns=classes)
    fig = px.imshow(
        cm_df,
        labels=dict(x="Predicted", y="Actual", color="Count"),
        color_continuous_scale="Blues",
    )
    fig.update_layout(height=550)
    st.plotly_chart(fig, use_container_width=True)

with c2:
    st.subheader("Classification report")
    st.text(report)

st.subheader("Class balance used for training")
st.bar_chart(class_counts)
