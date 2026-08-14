"""Train a Siamese char-BiLSTM to score name_en <-> name_kh pair correctness.

No labeled ground truth exists for "correct transliteration" (see
docs/thesis-project-ideas.md, Track B #4 con) -- there's no dataset of
human-verified matches to train on. Instead this trains on **pair
correctness**, which is free: a company's own (name_en, name_kh) is a
positive pair by construction (the overwhelming majority are genuinely the
same company's bilingual name), and name_en paired with a different,
randomly chosen company's name_kh is a negative pair. Two separate
char-BiLSTM encoders (Latin-script vocab for name_en, Khmer-script vocab for
name_kh) are trained with a cosine-embedding contrastive loss to pull
positive pairs together and push negative pairs apart in embedding space.

Standalone script:

    uv run python app/models_dl/train_matching.py

Writes app/models_dl/matching_siamese.pt.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import roc_auc_score
from torch.utils.data import DataLoader, Dataset

APP_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_ROOT))

from lib import db  # noqa: E402
from lib.dl_common import (  # noqa: E402
    CharBiLSTMEncoder,
    build_char_vocab,
    collate_sequences,
    encode,
    get_device,
)

CHECKPOINT_PATH = Path(__file__).resolve().parent / "matching_siamese.pt"
EMB_DIM = 32
HIDDEN_DIM = 64
PROJ_DIM = 64
BATCH_SIZE = 256
MAX_EPOCHS = 20
PATIENCE = 3
LR = 1e-3
MARGIN = 0.3
MAX_COMPANIES = 60000


class SiameseMatcher(nn.Module):
    def __init__(self, en_vocab_size: int, kh_vocab_size: int):
        super().__init__()
        self.en_encoder = CharBiLSTMEncoder(en_vocab_size, EMB_DIM, HIDDEN_DIM)
        self.kh_encoder = CharBiLSTMEncoder(kh_vocab_size, EMB_DIM, HIDDEN_DIM)
        self.en_proj = nn.Linear(self.en_encoder.output_dim, PROJ_DIM)
        self.kh_proj = nn.Linear(self.kh_encoder.output_dim, PROJ_DIM)

    def encode_en(self, padded, lengths):
        return self.en_proj(self.en_encoder(padded, lengths))

    def encode_kh(self, padded, lengths):
        return self.kh_proj(self.kh_encoder(padded, lengths))


class PairDataset(Dataset):
    """label=1 for a company's real (name_en, name_kh); label=-1 for a
    name_en paired with a different company's name_kh."""

    def __init__(self, en_texts, kh_texts, labels, en_vocab, kh_vocab):
        self.en_texts = en_texts
        self.kh_texts = kh_texts
        self.labels = labels
        self.en_vocab = en_vocab
        self.kh_vocab = kh_vocab

    def __len__(self):
        return len(self.en_texts)

    def __getitem__(self, idx):
        return (
            encode(self.en_texts[idx], self.en_vocab),
            encode(self.kh_texts[idx], self.kh_vocab),
            self.labels[idx],
        )


def collate_batch(batch):
    en_seqs, kh_seqs, labels = zip(*batch)
    en_padded, en_lengths = collate_sequences(list(en_seqs))
    kh_padded, kh_lengths = collate_sequences(list(kh_seqs))
    return en_padded, en_lengths, kh_padded, kh_lengths, torch.tensor(labels, dtype=torch.float32)


def build_pairs(df):
    """1 positive + 1 negative (shuffled name_kh) row per company."""
    pos = df[["name_en", "name_kh"]].copy()
    pos["label"] = 1.0

    shuffled_kh = df["name_kh"].sample(frac=1, random_state=42).reset_index(drop=True)
    # Guard against accidental self-pairing surviving the shuffle: rotate by
    # one position (cyclic shift can't collide unless every value is equal).
    same = shuffled_kh.values == df["name_kh"].values
    if same.any():
        shuffled_kh.loc[same] = np.roll(shuffled_kh.values, 1)[same]

    neg = df[["name_en"]].copy()
    neg["name_kh"] = shuffled_kh.values
    neg["label"] = -1.0

    combined = pd.concat([pos, neg], ignore_index=True)
    return combined.sample(frac=1, random_state=42).reset_index(drop=True)


def run_epoch(model, loader, device, optimizer=None):
    is_train = optimizer is not None
    model.train(is_train)
    loss_fn = nn.CosineEmbeddingLoss(margin=MARGIN)
    total_loss, n_total = 0.0, 0
    all_scores, all_labels = [], []
    for en_p, en_l, kh_p, kh_l, labels in loader:
        en_p, kh_p, labels = en_p.to(device), kh_p.to(device), labels.to(device)
        with torch.set_grad_enabled(is_train):
            en_emb = model.encode_en(en_p, en_l)
            kh_emb = model.encode_kh(kh_p, kh_l)
            loss = loss_fn(en_emb, kh_emb, labels)
            if is_train:
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
        total_loss += loss.item() * len(labels)
        n_total += len(labels)
        sim = nn.functional.cosine_similarity(en_emb, kh_emb)
        all_scores.append(sim.detach().cpu().numpy())
        all_labels.append(labels.detach().cpu().numpy())
    scores = np.concatenate(all_scores)
    labels_np = np.concatenate(all_labels)
    auc = roc_auc_score((labels_np > 0).astype(int), scores)
    return total_loss / n_total, auc, scores, labels_np


def main():
    device = get_device()
    print(f"Device: {device}")

    companies = db.load_companies_slim()
    df = companies[["name_en", "name_kh"]].dropna()
    df = df[(df["name_en"].str.strip() != "") & (df["name_kh"].str.strip() != "")]
    if len(df) > MAX_COMPANIES:
        df = df.sample(MAX_COMPANIES, random_state=42).reset_index(drop=True)
    else:
        df = df.reset_index(drop=True)
    print(f"companies used: {len(df)}")

    n = len(df)
    train_df = df.iloc[: int(n * 0.8)]
    val_df = df.iloc[int(n * 0.8) : int(n * 0.9)]
    test_df = df.iloc[int(n * 0.9) :]

    train_pairs = build_pairs(train_df)
    val_pairs = build_pairs(val_df)
    test_pairs = build_pairs(test_df)
    print(f"train_pairs={len(train_pairs)} val_pairs={len(val_pairs)} test_pairs={len(test_pairs)}")

    en_vocab = build_char_vocab(train_pairs["name_en"])
    kh_vocab = build_char_vocab(train_pairs["name_kh"])
    print(f"en_vocab={len(en_vocab)} kh_vocab={len(kh_vocab)}")

    def make_loader(pairs, shuffle):
        ds = PairDataset(
            pairs["name_en"].tolist(),
            pairs["name_kh"].tolist(),
            pairs["label"].tolist(),
            en_vocab,
            kh_vocab,
        )
        return DataLoader(ds, batch_size=BATCH_SIZE, shuffle=shuffle, collate_fn=collate_batch)

    train_loader = make_loader(train_pairs, shuffle=True)
    val_loader = make_loader(val_pairs, shuffle=False)
    test_loader = make_loader(test_pairs, shuffle=False)

    model = SiameseMatcher(len(en_vocab), len(kh_vocab)).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=LR)

    best_val_auc = -1.0
    best_state = None
    patience_left = PATIENCE
    for epoch in range(1, MAX_EPOCHS + 1):
        train_loss, train_auc, _, _ = run_epoch(model, train_loader, device, optimizer)
        val_loss, val_auc, _, _ = run_epoch(model, val_loader, device, optimizer=None)
        print(
            f"epoch {epoch:2d}  train_loss={train_loss:.4f} train_auc={train_auc:.3f}  "
            f"val_loss={val_loss:.4f} val_auc={val_auc:.3f}"
        )
        if val_auc > best_val_auc:
            best_val_auc = val_auc
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            patience_left = PATIENCE
        else:
            patience_left -= 1
            if patience_left == 0:
                print(f"Early stopping at epoch {epoch} (best val_auc={best_val_auc:.3f})")
                break

    model.load_state_dict(best_state)
    model.eval()
    test_loss, test_auc, test_scores, test_labels = run_epoch(model, test_loader, device, optimizer=None)

    mean_pos = float(test_scores[test_labels > 0].mean())
    mean_neg = float(test_scores[test_labels < 0].mean())
    print(f"\nTest AUC: {test_auc:.4f}")
    print(f"Mean cosine similarity -- positive pairs: {mean_pos:.4f}  negative pairs: {mean_neg:.4f}")

    torch.save(
        {
            "model_state": best_state,
            "en_vocab": en_vocab,
            "kh_vocab": kh_vocab,
            "emb_dim": EMB_DIM,
            "hidden_dim": HIDDEN_DIM,
            "proj_dim": PROJ_DIM,
            "test_auc": test_auc,
            "mean_pos_similarity": mean_pos,
            "mean_neg_similarity": mean_neg,
            "n_train_pairs": len(train_pairs),
            "n_test_pairs": len(test_pairs),
        },
        CHECKPOINT_PATH,
    )
    print(f"Saved checkpoint to {CHECKPOINT_PATH}")


if __name__ == "__main__":
    main()
