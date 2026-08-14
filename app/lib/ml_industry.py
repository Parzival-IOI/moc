"""TF-IDF (char n-grams) + LinearSVC classifier: company name -> industry code."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import streamlit as st
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

TOP_N_CLASSES = 15
MAX_PER_CLASS = 4000


@dataclass
class IndustryModel:
    pipeline: Pipeline
    classes: list[str]
    desc_lookup: pd.Series
    report: str
    confusion: np.ndarray
    accuracy: float
    n_train: int
    n_test: int


def _build_training_frame(
    companies: pd.DataFrame, activities: pd.DataFrame, desc_lookup: pd.Series
) -> pd.DataFrame:
    acts = activities.dropna(subset=["business_objective_code"])
    acts = acts.drop_duplicates("single_id")  # one objective per company for this task
    df = companies[["single_id", "name_en"]].merge(acts, on="single_id", how="inner")
    df = df.dropna(subset=["name_en", "business_objective_code"])
    df = df[df["name_en"].str.strip() != ""]

    top_codes = (
        df["business_objective_code"].value_counts().head(TOP_N_CLASSES).index
    )
    df = df[df["business_objective_code"].isin(top_codes)]

    # Cap rows per class so training stays fast in an interactive app.
    parts = [
        g.sample(min(len(g), MAX_PER_CLASS), random_state=42)
        for _, g in df.groupby("business_objective_code")
    ]
    df = pd.concat(parts, ignore_index=True)
    return df


@st.cache_resource(show_spinner="Training industry classifier...")
def train_industry_model(
    companies: pd.DataFrame, activities: pd.DataFrame, desc_lookup: pd.Series
) -> IndustryModel:
    df = _build_training_frame(companies, activities, desc_lookup)

    X_train, X_test, y_train, y_test = train_test_split(
        df["name_en"],
        df["business_objective_code"],
        test_size=0.2,
        random_state=42,
        stratify=df["business_objective_code"],
    )

    base = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=2),
            ),
            ("clf", LinearSVC(class_weight="balanced")),
        ]
    )
    calibrated = CalibratedClassifierCV(base, method="sigmoid", cv=3)
    calibrated.fit(X_train, y_train)

    y_pred = calibrated.predict(X_test)
    classes = sorted(df["business_objective_code"].unique())
    report = classification_report(y_test, y_pred, zero_division=0)
    cm = confusion_matrix(y_test, y_pred, labels=classes)
    accuracy = float((y_pred == y_test).mean())

    return IndustryModel(
        pipeline=calibrated,
        classes=classes,
        desc_lookup=desc_lookup,
        report=report,
        confusion=cm,
        accuracy=accuracy,
        n_train=len(X_train),
        n_test=len(X_test),
    )


def predict(model: IndustryModel, name: str, top_k: int = 5) -> pd.DataFrame:
    proba = model.pipeline.predict_proba([name])[0]
    order = np.argsort(proba)[::-1][:top_k]
    classes = np.array(model.pipeline.classes_)
    rows = []
    for idx in order:
        code = classes[idx]
        rows.append(
            {
                "code": code,
                "description": model.desc_lookup.get(code, ""),
                "confidence": proba[idx],
            }
        )
    return pd.DataFrame(rows)
