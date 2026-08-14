"""Train a char-level BiLSTM classifier: director name -> country_code.

Standalone script (not run inside the Streamlit process) so training output
is visible and the UI never blocks on it:

    uv run python app/models_dl/train_nationality.py

Writes app/models_dl/nationality_bilstm.pt, checked into the repo so the
app doesn't need to retrain on every fresh clone.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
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
from lib.nationality_data import build_training_frame  # noqa: E402

CHECKPOINT_PATH = Path(__file__).resolve().parent / "nationality_bilstm.pt"
EMB_DIM = 32
HIDDEN_DIM = 64
BATCH_SIZE = 128
MAX_EPOCHS = 30
PATIENCE = 4
LR = 1e-3


class NationalityClassifier(nn.Module):
    def __init__(self, vocab_size: int, num_classes: int):
        super().__init__()
        self.encoder = CharBiLSTMEncoder(vocab_size, EMB_DIM, HIDDEN_DIM)
        self.classifier = nn.Linear(self.encoder.output_dim, num_classes)

    def forward(self, padded, lengths):
        return self.classifier(self.encoder(padded, lengths))


class NameDataset(Dataset):
    def __init__(self, names: list[str], labels: list[int], vocab: dict[str, int]):
        self.names = names
        self.labels = labels
        self.vocab = vocab

    def __len__(self) -> int:
        return len(self.names)

    def __getitem__(self, idx):
        return encode(self.names[idx], self.vocab), self.labels[idx]


def collate_batch(batch):
    seqs, labels = zip(*batch)
    padded, lengths = collate_sequences(list(seqs))
    return padded, lengths, torch.tensor(labels, dtype=torch.long)


def run_epoch(model, loader, device, optimizer=None):
    is_train = optimizer is not None
    model.train(is_train)
    total_loss, n_correct, n_total = 0.0, 0, 0
    loss_fn = nn.CrossEntropyLoss()
    for padded, lengths, labels in loader:
        padded, labels = padded.to(device), labels.to(device)
        with torch.set_grad_enabled(is_train):
            logits = model(padded, lengths)
            loss = loss_fn(logits, labels)
            if is_train:
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
        total_loss += loss.item() * len(labels)
        n_correct += (logits.argmax(1) == labels).sum().item()
        n_total += len(labels)
    return total_loss / n_total, n_correct / n_total


def main():
    device = get_device()
    print(f"Device: {device}")

    directors = db.load_directors_slim()
    df = build_training_frame(directors)
    classes = sorted(df["country_code"].unique())
    label_to_idx = {c: i for i, c in enumerate(classes)}
    df["label"] = df["country_code"].map(label_to_idx)

    train_df, test_df = train_test_split(
        df, test_size=0.2, random_state=42, stratify=df["country_code"]
    )
    train_df, val_df = train_test_split(
        train_df, test_size=0.1, random_state=42, stratify=train_df["country_code"]
    )
    print(f"train={len(train_df)} val={len(val_df)} test={len(test_df)} classes={len(classes)}")

    vocab = build_char_vocab(train_df["full_name"])
    print(f"vocab size: {len(vocab)}")

    train_ds = NameDataset(train_df["full_name"].tolist(), train_df["label"].tolist(), vocab)
    val_ds = NameDataset(val_df["full_name"].tolist(), val_df["label"].tolist(), vocab)
    test_ds = NameDataset(test_df["full_name"].tolist(), test_df["label"].tolist(), vocab)

    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True, collate_fn=collate_batch)
    val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE, collate_fn=collate_batch)
    test_loader = DataLoader(test_ds, batch_size=BATCH_SIZE, collate_fn=collate_batch)

    model = NationalityClassifier(len(vocab), len(classes)).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=LR)

    best_val_acc = -1.0
    best_state = None
    patience_left = PATIENCE
    for epoch in range(1, MAX_EPOCHS + 1):
        train_loss, train_acc = run_epoch(model, train_loader, device, optimizer)
        val_loss, val_acc = run_epoch(model, val_loader, device, optimizer=None)
        print(
            f"epoch {epoch:2d}  train_loss={train_loss:.4f} train_acc={train_acc:.3f}  "
            f"val_loss={val_loss:.4f} val_acc={val_acc:.3f}"
        )
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            patience_left = PATIENCE
        else:
            patience_left -= 1
            if patience_left == 0:
                print(f"Early stopping at epoch {epoch} (best val_acc={best_val_acc:.3f})")
                break

    model.load_state_dict(best_state)
    model.eval()

    all_preds, all_labels = [], []
    with torch.no_grad():
        for padded, lengths, labels in test_loader:
            logits = model(padded.to(device), lengths)
            all_preds.append(logits.argmax(1).cpu().numpy())
            all_labels.append(labels.numpy())
    y_pred = np.concatenate(all_preds)
    y_true = np.concatenate(all_labels)

    test_acc = float((y_pred == y_true).mean())
    report = classification_report(
        y_true, y_pred, target_names=classes, zero_division=0
    )
    cm = confusion_matrix(y_true, y_pred, labels=list(range(len(classes))))

    print(f"\nTest accuracy: {test_acc:.4f}\n")
    print(report)

    torch.save(
        {
            "model_state": best_state,
            "vocab": vocab,
            "classes": classes,
            "emb_dim": EMB_DIM,
            "hidden_dim": HIDDEN_DIM,
            "test_accuracy": test_acc,
            "classification_report": report,
            "confusion_matrix": cm,
            "n_train": len(train_df),
            "n_val": len(val_df),
            "n_test": len(test_df),
            "class_counts": df["country_code"].value_counts(),
        },
        CHECKPOINT_PATH,
    )
    print(f"Saved checkpoint to {CHECKPOINT_PATH}")


if __name__ == "__main__":
    main()
