"""TF-IDF (char n-grams on director names) + LogisticRegression -> country_code.

Framing note (see docs/thesis-project-ideas.md, Track B #15 con): this
predicts a statistical labor-market proxy learned from name spelling
patterns correlated with self-reported nationality in the registry. It is
not an identity claim about any individual and should be presented as such
in the app.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import streamlit as st
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from .nationality_data import TOP_N_COUNTRIES, build_training_frame


@dataclass
class NationalityModel:
    pipeline: Pipeline
    classes: list[str]
    report: str
    confusion: np.ndarray
    accuracy: float
    n_train: int
    n_test: int
    class_counts: pd.Series


@st.cache_resource(show_spinner="Training nationality inference model...")
def train_nationality_model(directors: pd.DataFrame) -> NationalityModel:
    df = build_training_frame(directors)

    X_train, X_test, y_train, y_test = train_test_split(
        df["full_name"],
        df["country_code"],
        test_size=0.2,
        random_state=42,
        stratify=df["country_code"],
    )

    pipeline = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 3), min_df=2),
            ),
            (
                "clf",
                LogisticRegression(max_iter=1000, class_weight="balanced"),
            ),
        ]
    )
    pipeline.fit(X_train, y_train)

    y_pred = pipeline.predict(X_test)
    classes = sorted(df["country_code"].unique())
    report = classification_report(y_test, y_pred, zero_division=0)
    cm = confusion_matrix(y_test, y_pred, labels=classes)
    accuracy = float((y_pred == y_test).mean())

    return NationalityModel(
        pipeline=pipeline,
        classes=classes,
        report=report,
        confusion=cm,
        accuracy=accuracy,
        n_train=len(X_train),
        n_test=len(X_test),
        class_counts=df["country_code"].value_counts(),
    )


def predict(model: NationalityModel, full_name: str, top_k: int = 5) -> pd.DataFrame:
    proba = model.pipeline.predict_proba([full_name])[0]
    order = np.argsort(proba)[::-1][:top_k]
    classes = np.array(model.pipeline.classes_)
    return pd.DataFrame(
        {"country_code": classes[order], "confidence": proba[order]}
    )
