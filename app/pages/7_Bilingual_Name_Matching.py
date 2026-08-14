import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import db, dl_matching, ml_matching  # noqa: E402

st.set_page_config(page_title="Bilingual Name Matching", layout="wide")
st.title("Bilingual Company-Name Matching")
st.caption(
    "There is no labeled ground truth for 'correct transliteration' in this "
    "dataset, so both models below score **pair correctness** rather than "
    "predicting a transliteration label. Use them to flag likely data-entry "
    "mismatches for manual review, not as ground truth."
)

dl_ready = dl_matching.is_available()
model_choice = st.radio(
    "Model",
    ["Classical baseline (TF-IDF cosine similarity)", "Deep learning (Siamese char-BiLSTM)"],
    horizontal=True,
    disabled=not dl_ready,
    help=None if dl_ready else "Run `uv run python app/models_dl/train_matching.py` first.",
)
use_dl = model_choice.startswith("Deep learning")

companies = db.load_companies_slim()

if use_dl:
    st.caption(
        "Two char-BiLSTM encoders (Latin script for name_en, Khmer script for "
        "name_kh) trained with a cosine-embedding contrastive loss: a "
        "company's own (name_en, name_kh) is a positive pair, name_en paired "
        "with a different, randomly sampled company's name_kh is a negative "
        "pair — free supervision, no hand-labeled ground truth needed. See "
        "`app/models_dl/train_matching.py`."
    )
    dl_model = dl_matching.load_model()
    c1, c2, c3 = st.columns(3)
    c1.metric("Test AUC (pair correctness)", f"{dl_model.test_auc:.3f}")
    c2.metric("Mean similarity — real pairs", f"{dl_model.mean_pos_similarity:.3f}")
    c3.metric("Mean similarity — mismatched pairs", f"{dl_model.mean_neg_similarity:.3f}")
    scored = dl_matching.score_companies(dl_model, companies)
else:
    st.caption(
        "name_kh is approximately transliterated to Latin script via a fixed "
        "phonetic character map, then compared to name_en with character "
        "n-gram TF-IDF cosine similarity — an unsupervised baseline, no "
        "training involved."
    )
    scored = ml_matching.score_companies(companies)

st.divider()
st.subheader("Similarity score distribution")
fig = px.histogram(scored, x="similarity", nbins=50)
st.plotly_chart(fig, use_container_width=True)

st.divider()
st.subheader("Flag low-similarity pairs for review")
sim_min, sim_max = float(scored["similarity"].min()), float(scored["similarity"].max())
default_threshold = float(scored["similarity"].quantile(0.1))
threshold = st.slider("Similarity threshold", sim_min, sim_max, default_threshold, (sim_max - sim_min) / 200)
flagged = scored[scored["similarity"] < threshold].sort_values("similarity")
st.caption(f"{len(flagged):,} / {len(scored):,} sampled companies fall below the threshold.")
display_cols = ["name_en", "name_kh", "name_kh_latinized", "similarity"] if not use_dl else ["name_en", "name_kh", "similarity"]
st.dataframe(flagged[display_cols].head(200), use_container_width=True, hide_index=True)

st.divider()
st.subheader("Try it")
c1, c2 = st.columns(2)
name_en = c1.text_input("name_en", value="SOKHA TRADING CO., LTD.")
name_kh = c2.text_input("name_kh", value="សុខា ត្រេឌីង")
if name_en.strip() and name_kh.strip():
    if use_dl:
        score = dl_matching.similarity_score(dl_model, name_en, name_kh)
        st.metric("Similarity", f"{score:.3f}")
    else:
        score = ml_matching.similarity_score(name_en, name_kh)
        st.metric("Similarity", f"{score:.3f}" if score == score else "n/a")
        st.caption(f"Latinized name_kh: `{ml_matching.khmer_to_latin(name_kh)}`")
