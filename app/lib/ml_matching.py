"""Unsupervised bilingual (name_en <-> name_kh) matching / mismatch scorer.

There is no labeled ground truth for "correct transliteration" in this
dataset, so this is deliberately an unsupervised similarity scorer rather
than a trained classifier: normalize name_kh with an approximate Khmer ->
Latin phonetic map, then score it against name_en with character n-gram
cosine similarity (TF-IDF). Flags low-similarity pairs for manual review.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
import streamlit as st
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Coarse, approximate Khmer -> Latin phonetic map (consonants + independent
# vowels + dependent vowel signs). Not linguistically exhaustive -- good
# enough to turn Khmer script into a Latin-ish string for n-gram comparison
# against name_en, which is the point of this baseline.
_KHMER_MAP = {
    "ក": "k", "ខ": "kh", "គ": "k", "ឃ": "kh", "ង": "ng",
    "ច": "c", "ឆ": "ch", "ជ": "j", "ឈ": "ch", "ញ": "nh",
    "ដ": "d", "ឋ": "t", "ឌ": "d", "ឍ": "t", "ណ": "n",
    "ត": "t", "ថ": "th", "ទ": "t", "ធ": "th", "ន": "n",
    "ប": "b", "ផ": "ph", "ព": "p", "ភ": "ph", "ម": "m",
    "យ": "y", "រ": "r", "ល": "l", "វ": "v", "ឝ": "s",
    "ឞ": "sh", "ស": "s", "ហ": "h", "ឡ": "l", "អ": "a",
    "ឣ": "a", "ឤ": "a", "ឥ": "i", "ឦ": "ei", "ឧ": "u",
    "ឨ": "u", "ឩ": "u", "ឪ": "u", "ឫ": "u", "ឬ": "ae",
    "ឭ": "ai", "ឮ": "o", "ឯ": "au",
    "ា": "a", "ិ": "i", "ី": "ei", "ឹ": "y", "ឺ": "ei",
    "ុ": "u", "ូ": "u", "ួ": "ua", "ើ": "oe", "ឿ": "oy",
    "ៀ": "ie", "េ": "e", "ែ": "ae", "ៃ": "ai", "ោ": "o",
    "ៅ": "au", "ំ": "am", "ះ": "ah", "ៈ": "a",
    "៉": "", "៊": "", "់": "", "៌": "", "៍": "",
    "៎": "", "៏": "", "័": "", "៑": "", "្": "",
}

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def khmer_to_latin(text: str) -> str:
    if not isinstance(text, str):
        return ""
    return "".join(_KHMER_MAP.get(ch, ch) for ch in text)


def normalize(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = _NON_ALNUM_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def similarity_score(name_en: str, name_kh: str) -> float:
    a = normalize(name_en)
    b = normalize(khmer_to_latin(name_kh))
    if not a or not b:
        return np.nan
    vec = TfidfVectorizer(analyzer="char", ngram_range=(2, 3))
    try:
        tfidf = vec.fit_transform([a, b])
    except ValueError:
        return np.nan
    return float(cosine_similarity(tfidf[0], tfidf[1])[0, 0])


@st.cache_data(show_spinner="Scoring name_en / name_kh similarity...")
def score_companies(companies: pd.DataFrame, sample_size: int = 20000) -> pd.DataFrame:
    df = companies[["single_id", "name_en", "name_kh"]].dropna()
    df = df[(df["name_en"].str.strip() != "") & (df["name_kh"].str.strip() != "")]
    if len(df) > sample_size:
        df = df.sample(sample_size, random_state=42)

    df = df.copy()
    df["name_en_norm"] = df["name_en"].map(normalize)
    df["name_kh_latinized"] = df["name_kh"].map(khmer_to_latin)
    df["name_kh_norm"] = df["name_kh_latinized"].map(normalize)
    df = df[(df["name_en_norm"] != "") & (df["name_kh_norm"] != "")]

    # Fit one shared char n-gram vectorizer over both sides, then compare
    # each row's two vectors -- avoids refitting a vectorizer per pair.
    vec = TfidfVectorizer(analyzer="char", ngram_range=(2, 3))
    corpus = pd.concat([df["name_en_norm"], df["name_kh_norm"]], ignore_index=True)
    tfidf = vec.fit_transform(corpus)
    n = len(df)
    en_vecs, kh_vecs = tfidf[:n], tfidf[n:]

    row_norms_en = np.sqrt(en_vecs.multiply(en_vecs).sum(axis=1)).A1
    row_norms_kh = np.sqrt(kh_vecs.multiply(kh_vecs).sum(axis=1)).A1
    dot = np.asarray(en_vecs.multiply(kh_vecs).sum(axis=1)).ravel()
    denom = row_norms_en * row_norms_kh
    similarity = np.divide(dot, denom, out=np.zeros_like(dot), where=denom != 0)

    df["similarity"] = similarity
    return df
