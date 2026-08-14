"""Inference-time loader for the trained nationality BiLSTM (see
app/models_dl/train_nationality.py). Mirrors ml_nationality.py's interface
so the page can switch between the classical and DL model interchangeably.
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

CHECKPOINT_PATH = Path(__file__).resolve().parent.parent / "models_dl" / "nationality_bilstm.pt"


class NationalityClassifier(nn.Module):
    def __init__(self, vocab_size: int, num_classes: int, emb_dim: int, hidden_dim: int):
        super().__init__()
        self.encoder = CharBiLSTMEncoder(vocab_size, emb_dim, hidden_dim)
        self.classifier = nn.Linear(self.encoder.output_dim, num_classes)

    def forward(self, padded, lengths):
        return self.classifier(self.encoder(padded, lengths))


@dataclass
class NationalityDLModel:
    model: NationalityClassifier
    vocab: dict[str, int]
    classes: list[str]
    device: torch.device
    accuracy: float
    report: str
    confusion: np.ndarray
    n_train: int
    n_test: int
    class_counts: pd.Series


def is_available() -> bool:
    return CHECKPOINT_PATH.exists()


@st.cache_resource(show_spinner="Loading nationality BiLSTM checkpoint...")
def load_model() -> NationalityDLModel:
    device = get_device()
    ckpt = torch.load(CHECKPOINT_PATH, map_location=device, weights_only=False)

    model = NationalityClassifier(
        len(ckpt["vocab"]), len(ckpt["classes"]), ckpt["emb_dim"], ckpt["hidden_dim"]
    ).to(device)
    model.load_state_dict(ckpt["model_state"])
    model.eval()

    return NationalityDLModel(
        model=model,
        vocab=ckpt["vocab"],
        classes=ckpt["classes"],
        device=device,
        accuracy=ckpt["test_accuracy"],
        report=ckpt["classification_report"],
        confusion=ckpt["confusion_matrix"],
        n_train=ckpt["n_train"],
        n_test=ckpt["n_test"],
        class_counts=ckpt["class_counts"],
    )


def predict(dl_model: NationalityDLModel, full_name: str, top_k: int = 5) -> pd.DataFrame:
    padded, lengths = encode_batch([full_name], dl_model.vocab, dl_model.device)
    with torch.no_grad():
        logits = dl_model.model(padded, lengths)
        proba = torch.softmax(logits, dim=1)[0].cpu().numpy()

    order = np.argsort(proba)[::-1][:top_k]
    classes = np.array(dl_model.classes)
    return pd.DataFrame({"country_code": classes[order], "confidence": proba[order]})
