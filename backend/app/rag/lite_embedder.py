"""Exact multilingual-E5 passage embeddings for rebuilding the index in little memory.

PyTorch needs well over 1 GB to rebuild. Most of the model is a table with one
row per word for 250,000 words, and the project's text uses a few thousand of
them. This runs the same full-precision weights with NumPy and reads them
straight from the file on disk, so only the rows in use are loaded. Vectors
match the PyTorch ones to rounding, unlike the int8 ONNX export.

Slower than PyTorch for questions; used only by ``ingest --low-memory``.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from ..config import settings

_MAX_TOKENS = 512


def _model_dir(model_name: str) -> Path:
    if Path(model_name).is_dir():
        return Path(model_name)
    from huggingface_hub import snapshot_download

    # Never downloads: the normal embedder has already fetched the model.
    return Path(snapshot_download(model_name, local_files_only=True))


def _open_weights(path: Path) -> dict[str, np.ndarray]:
    """Map a safetensors file without reading it into memory."""
    with path.open("rb") as handle:
        header_size = int.from_bytes(handle.read(8), "little")
        header = json.loads(handle.read(header_size))
    weights = {}
    for name, entry in header.items():
        if name == "__metadata__" or entry["dtype"] != "F32":
            continue
        weights[name] = np.memmap(
            path, dtype="<f4", mode="r", offset=8 + header_size + entry["data_offsets"][0],
            shape=tuple(entry["shape"]),
        )
    return weights


def _gelu(x: np.ndarray) -> np.ndarray:
    """GELU with the error function (Numerical Recipes, error below 1.2e-7)."""
    z = np.abs(x) / math.sqrt(2.0)
    t = 1.0 / (1.0 + 0.5 * z)
    poly = np.zeros_like(t)
    for c in (0.17087277, -0.82215223, 1.48851587, -1.13520398, 0.27886807,
              -0.18628806, 0.09678418, 0.37409196, 1.00002368, -1.26551223):
        poly = poly * t + c
    upper = 0.5 * t * np.exp(poly - z * z)
    return x * np.where(x >= 0, 1.0 - upper, upper)


class LiteEmbedder:
    def __init__(self, model_name: str | None = None):
        folder = _model_dir(model_name or settings.embedding_model)
        config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        if config["model_type"] != "bert" or config["hidden_act"] != "gelu":
            raise ValueError("The low-memory rebuild supports only BERT-type E5 models")
        self._layers = config["num_hidden_layers"]
        self._heads = config["num_attention_heads"]
        self._eps = config["layer_norm_eps"]
        self._weights = _open_weights(folder / "model.safetensors")
        self._tokenizer_file = folder / "tokenizer.json"

    def _token_ids(self, texts: list[str]) -> list[list[int]]:
        """Split every text at once; the tokenizer (270 MB) is freed on return."""
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(self._tokenizer_file))
        tokenizer.enable_truncation(max_length=_MAX_TOKENS)
        tokenizer.no_padding()
        return [
            tokenizer.encode(text if text.startswith("passage: ") else f"passage: {text}").ids
            for text in texts
        ]

    def _dense(self, name: str, x: np.ndarray) -> np.ndarray:
        return x @ self._weights[f"{name}.weight"].T + self._weights[f"{name}.bias"]

    def _norm(self, name: str, x: np.ndarray) -> np.ndarray:
        centred = x - x.mean(-1, keepdims=True)
        scale = np.sqrt((centred * centred).mean(-1, keepdims=True) + self._eps)
        return centred / scale * self._weights[f"{name}.weight"] + self._weights[f"{name}.bias"]

    def _embed_one(self, ids: list[int]) -> np.ndarray:
        size = len(ids)
        x = (
            self._weights["embeddings.word_embeddings.weight"][ids]
            + self._weights["embeddings.position_embeddings.weight"][:size]
            + self._weights["embeddings.token_type_embeddings.weight"][0]
        )
        x = self._norm("embeddings.LayerNorm", x)
        width = x.shape[1] // self._heads
        for index in range(self._layers):
            layer = f"encoder.layer.{index}"
            query, key, value = (
                self._dense(f"{layer}.attention.self.{part}", x)
                .reshape(size, self._heads, width).transpose(1, 0, 2)
                for part in ("query", "key", "value")
            )
            scores = query @ key.transpose(0, 2, 1) / math.sqrt(width)
            scores = np.exp(scores - scores.max(-1, keepdims=True))
            scores /= scores.sum(-1, keepdims=True)
            mixed = (scores @ value).transpose(1, 0, 2).reshape(size, -1)
            x = self._norm(f"{layer}.attention.output.LayerNorm",
                           x + self._dense(f"{layer}.attention.output.dense", mixed))
            inner = _gelu(self._dense(f"{layer}.intermediate.dense", x))
            x = self._norm(f"{layer}.output.LayerNorm",
                           x + self._dense(f"{layer}.output.dense", inner))
        mean = x.mean(0)
        return (mean / np.linalg.norm(mean)).astype(np.float32)

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        """Call once with every text: each call loads the tokenizer again."""
        # One text at a time: no padding, and memory stays at one text's worth.
        return np.stack([self._embed_one(ids) for ids in self._token_ids(texts)])
