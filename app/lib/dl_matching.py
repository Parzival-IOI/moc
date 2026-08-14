"""Inference-time loader for the trained Siamese matching model (see
app/models_dl/train_matching.py). Mirrors ml_matching.py's interface so the
page can switch between the classical similarity scorer and the DL model.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
import torch
import torch.nn as nn

from .dl_common import CharBiLSTMEncoder, encode_batch, get_device

CHECKPOINT_PATH = Path(__file__).resolve().parent.parent / "models_dl" / "matching_siamese.pt"


class SiameseMatcher(nn.Module):
    def __init__(self, en_vocab_size: int, kh_vocab_size: int, emb_dim: int, hidden_dim: int, proj_dim: int):
        super().__init__()
        self.en_encoder = CharBiLSTMEncoder(en_vocab_size, emb_dim, hidden_dim)
        self.kh_encoder = CharBiLSTMEncoder(kh_vocab_size, emb_dim, hidden_dim)
        self.en_proj = nn.Linear(self.en_encoder.output_dim, proj_dim)
        self.kh_proj = nn.Linear(self.kh_encoder.output_dim, proj_dim)

    def encode_en(self, padded, lengths):
        return self.en_proj(self.en_encoder(padded, lengths))

    def encode_kh(self, padded, lengths):
        return self.kh_proj(self.kh_encoder(padded, lengths))


@dataclass
class MatchingDLModel:
    model: SiameseMatcher
    en_vocab: dict[str, int]
    kh_vocab: dict[str, int]
    device: torch.device
    test_auc: float
    mean_pos_similarity: float
    mean_neg_similarity: float
    n_train_pairs: int
    n_test_pairs: int


def is_available() -> bool:
    return CHECKPOINT_PATH.exists()


@st.cache_resource(show_spinner="Loading Siamese matching checkpoint...")
def load_model() -> MatchingDLModel:
    device = get_device()
    ckpt = torch.load(CHECKPOINT_PATH, map_location=device, weights_only=False)

    model = SiameseMatcher(
        len(ckpt["en_vocab"]),
        len(ckpt["kh_vocab"]),
        ckpt["emb_dim"],
        ckpt["hidden_dim"],
        ckpt["proj_dim"],
    ).to(device)
    model.load_state_dict(ckpt["model_state"])
    model.eval()

    return MatchingDLModel(
        model=model,
        en_vocab=ckpt["en_vocab"],
        kh_vocab=ckpt["kh_vocab"],
        device=device,
        test_auc=ckpt["test_auc"],
        mean_pos_similarity=ckpt["mean_pos_similarity"],
        mean_neg_similarity=ckpt["mean_neg_similarity"],
        n_train_pairs=ckpt["n_train_pairs"],
        n_test_pairs=ckpt["n_test_pairs"],
    )


def similarity_score(dl_model: MatchingDLModel, name_en: str, name_kh: str) -> float:
    en_p, en_l = encode_batch([name_en], dl_model.en_vocab, dl_model.device)
    kh_p, kh_l = encode_batch([name_kh], dl_model.kh_vocab, dl_model.device)
    with torch.no_grad():
        en_emb = dl_model.model.encode_en(en_p, en_l)
        kh_emb = dl_model.model.encode_kh(kh_p, kh_l)
        sim = nn.functional.cosine_similarity(en_emb, kh_emb)[0]
    return float(sim.cpu())


@st.cache_data(show_spinner="Scoring name_en / name_kh similarity (DL model)...")
def score_companies(_dl_model: MatchingDLModel, companies: pd.DataFrame, sample_size: int = 20000) -> pd.DataFrame:
    """Leading underscore on _dl_model tells st.cache_data not to hash it
    (a loaded torch model isn't hashable/picklable in a meaningful way)."""
    df = companies[["single_id", "name_en", "name_kh"]].dropna()
    df = df[(df["name_en"].str.strip() != "") & (df["name_kh"].str.strip() != "")]
    if len(df) > sample_size:
        df = df.sample(sample_size, random_state=42)
    df = df.reset_index(drop=True)

    batch_size = 512
    similarities = np.empty(len(df), dtype=np.float32)
    with torch.no_grad():
        for start in range(0, len(df), batch_size):
            chunk = df.iloc[start : start + batch_size]
            en_p, en_l = encode_batch(chunk["name_en"].tolist(), _dl_model.en_vocab, _dl_model.device)
            kh_p, kh_l = encode_batch(chunk["name_kh"].tolist(), _dl_model.kh_vocab, _dl_model.device)
            en_emb = _dl_model.model.encode_en(en_p, en_l)
            kh_emb = _dl_model.model.encode_kh(kh_p, kh_l)
            sim = nn.functional.cosine_similarity(en_emb, kh_emb)
            similarities[start : start + len(chunk)] = sim.cpu().numpy()

    df["similarity"] = similarities
    return df
