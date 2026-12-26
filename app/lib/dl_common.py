"""Shared char-level BiLSTM building blocks for the DL models.

Used by both `app/models_dl/train_nationality.py` (classifier) and
`app/models_dl/train_matching.py` (Siamese encoder pair), and by their
inference-time counterparts `dl_nationality.py` / `dl_matching.py`.
"""

from __future__ import annotations

import torch
import torch.nn as nn
from torch.nn.utils.rnn import pack_padded_sequence, pad_sequence

PAD_IDX = 0
UNK_IDX = 1


def get_device() -> torch.device:
    """CUDA if available; otherwise CPU.

    MPS is deliberately not used even when available: benchmarked at ~12x
    slower than CPU for these small char-BiLSTM models (908ms/batch vs
    73ms/batch on a batch of 256 short strings) -- MPS's per-op dispatch
    overhead dominates when the actual compute per op is this tiny, which is
    a known characteristic of small RNN workloads on MPS.
    """
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def build_char_vocab(texts) -> dict[str, int]:
    chars = sorted({ch for t in texts for ch in t})
    vocab = {"<pad>": PAD_IDX, "<unk>": UNK_IDX}
    for ch in chars:
        vocab[ch] = len(vocab)
    return vocab


def encode(text: str, vocab: dict[str, int]) -> torch.Tensor:
    idx = [vocab.get(ch, UNK_IDX) for ch in text] or [UNK_IDX]
    return torch.tensor(idx, dtype=torch.long)


def collate_sequences(seqs: list[torch.Tensor]) -> tuple[torch.Tensor, torch.Tensor]:
    lengths = torch.tensor([len(s) for s in seqs], dtype=torch.long)
    padded = pad_sequence(seqs, batch_first=True, padding_value=PAD_IDX)
    return padded, lengths


class CharBiLSTMEncoder(nn.Module):
    """Embedding -> single-layer BiLSTM -> concatenated final hidden state."""

    def __init__(self, vocab_size: int, emb_dim: int = 32, hidden_dim: int = 64):
        super().__init__()
        self.embedding = nn.Embedding(vocab_size, emb_dim, padding_idx=PAD_IDX)
        self.lstm = nn.LSTM(emb_dim, hidden_dim, batch_first=True, bidirectional=True)
        self.output_dim = hidden_dim * 2

    def forward(self, padded: torch.Tensor, lengths: torch.Tensor) -> torch.Tensor:
        lengths_cpu = lengths.clamp(min=1).cpu()
        embedded = self.embedding(padded)
        packed = pack_padded_sequence(
            embedded, lengths_cpu, batch_first=True, enforce_sorted=False
        )
        _, (h_n, _) = self.lstm(packed)
        forward_h, backward_h = h_n[0], h_n[1]
        return torch.cat([forward_h, backward_h], dim=1)


def encode_batch(
    texts: list[str], vocab: dict[str, int], device: torch.device
) -> tuple[torch.Tensor, torch.Tensor]:
    seqs = [encode(t, vocab) for t in texts]
    padded, lengths = collate_sequences(seqs)
    return padded.to(device), lengths.to(device)
