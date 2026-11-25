"""Contrastive LoRA Domain Adapter for Embedding Calibration.

Implements Low-Rank Adaptation (LoRA) projection in pure Python:
  h_adapted = h + (alpha / r) * (h @ B) @ A
where B in R^{d x r} (init 0), A in R^{r x d} (init Gaussian), rank r in {8, 16}.

Trained via MultipleNegativesRankingLoss / InfoNCE contrastive optimization
to calibrate local embeddings (nomic-embed-text) for software architecture & SOW domains.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass
class LoraAdapterConfig:
    dim: int = 768
    rank: int = 8
    alpha: float = 16.0
    temperature: float = 0.05
    learning_rate: float = 1e-3
    epochs: int = 20
    batch_size: int = 16


def _zeros_matrix(rows: int, cols: int) -> list[list[float]]:
    return [[0.0] * cols for _ in range(rows)]


def _matmul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    if not a or not b:
        return []
    cols_b = len(b[0])
    inner = len(b)
    b_t = [[b[k][j] for k in range(inner)] for j in range(cols_b)]
    return [
        [sum(row_a[k] * col_b[k] for k in range(inner)) for col_b in b_t]
        for row_a in a
    ]


def _transpose(m: list[list[float]]) -> list[list[float]]:
    if not m:
        return []
    rows, cols = len(m), len(m[0])
    return [[m[i][j] for i in range(rows)] for j in range(cols)]


def _normalize_rows(m: list[list[float]]) -> tuple[list[list[float]], list[float]]:
    normed: list[list[float]] = []
    norms: list[float] = []
    for row in m:
        norm = math.sqrt(sum(x * x for x in row))
        safe_norm = norm if norm > 1e-12 else 1.0
        norms.append(safe_norm)
        normed.append([x / safe_norm for x in row])
    return normed, norms


class LoraEmbeddingAdapter:
    """Low-Rank Embedding Adapter for Domain-Specific Space Calibration."""

    def __init__(
        self,
        dim: int = 768,
        rank: int = 8,
        alpha: float = 16.0,
        temperature: float = 0.05,
        weights: dict[str, Any] | None = None,
    ) -> None:
        self.dim = dim
        self.rank = rank
        self.alpha = alpha
        self.scaling = alpha / rank if rank > 0 else 1.0
        self.temperature = temperature

        if weights:
            self.load_state_dict(weights)
        else:
            # Gaussian init for A, Zero init for B (exact identity forward at start)
            rng = random.Random(42)
            std = 1.0 / math.sqrt(self.dim)
            self.matrix_a: list[list[float]] = [
                [rng.gauss(0.0, std) for _ in range(self.dim)] for _ in range(self.rank)
            ]
            self.matrix_b: list[list[float]] = _zeros_matrix(self.dim, self.rank)

    def adapt_vector(self, vector: Sequence[float]) -> list[float]:
        """Project a single embedding vector through the LoRA residual layer."""
        v = [float(x) for x in vector]
        if len(v) != self.dim:
            return v

        # h = v @ B  (length rank)
        h = [
            sum(v[i] * self.matrix_b[i][r] for i in range(self.dim))
            for r in range(self.rank)
        ]
        # adapted = v + scaling * (h @ A)
        adapted = [
            v[d] + self.scaling * sum(h[r] * self.matrix_a[r][d] for r in range(self.rank))
            for d in range(self.dim)
        ]

        norm = math.sqrt(sum(x * x for x in adapted))
        if norm > 1e-12:
            adapted = [x / norm for x in adapted]
        return adapted

    def adapt_batch(self, vectors: Sequence[Any]) -> list[list[float]] | list[float]:
        """Project a batch of embedding vectors (N x D) through the LoRA layer."""
        if not vectors:
            return []
        if isinstance(vectors[0], int | float):
            return self.adapt_vector(vectors)
        return [self.adapt_vector(row) for row in vectors]

    def state_dict(self) -> dict[str, Any]:
        """Serialize adapter weights to a JSON-compatible dictionary."""
        return {
            "dim": self.dim,
            "rank": self.rank,
            "alpha": self.alpha,
            "temperature": self.temperature,
            "matrix_a": [row[:] for row in self.matrix_a],
            "matrix_b": [row[:] for row in self.matrix_b],
        }

    def load_state_dict(self, state: dict[str, Any]) -> None:
        """Load adapter weights from a dictionary."""
        self.dim = int(state.get("dim", self.dim))
        self.rank = int(state.get("rank", self.rank))
        self.alpha = float(state.get("alpha", self.alpha))
        self.scaling = self.alpha / self.rank if self.rank > 0 else 1.0
        self.temperature = float(state.get("temperature", self.temperature))
        self.matrix_a = [[float(x) for x in row] for row in state["matrix_a"]]
        self.matrix_b = [[float(x) for x in row] for row in state["matrix_b"]]


class ContrastiveTrainer:
    """Trainer optimizing LoRA adapter weights using MultipleNegativesRankingLoss."""

    def __init__(self, config: LoraAdapterConfig | None = None) -> None:
        self.config = config or LoraAdapterConfig()

    def train(
        self,
        queries: list[list[float]],
        positives: list[list[float]],
        adapter: LoraEmbeddingAdapter,
        epochs: int = 15,
        lr: float = 1e-3,
    ) -> float:
        """Train LoRA adapter parameters using InfoNCE contrastive in-batch loss.

        Returns final loss score.
        """
        q_raw = [[float(x) for x in row] for row in queries]
        p_raw = [[float(x) for x in row] for row in positives]

        n_samples = len(q_raw)
        if n_samples < 2 or not q_raw[0] or len(q_raw[0]) != adapter.dim or epochs <= 0:
            return 0.0

        m_a = _zeros_matrix(adapter.rank, adapter.dim)
        v_a = _zeros_matrix(adapter.rank, adapter.dim)
        m_b = _zeros_matrix(adapter.dim, adapter.rank)
        v_b = _zeros_matrix(adapter.dim, adapter.rank)
        beta1, beta2, eps = 0.9, 0.999, 1e-8
        step = 0
        final_loss = 0.0

        tau = adapter.temperature
        scale = adapter.scaling

        q_raw_t = _transpose(q_raw)
        p_raw_t = _transpose(p_raw)

        for epoch in range(epochs):
            # 1. Forward pass: h_q = q_raw @ B, h_p = p_raw @ B
            h_q = _matmul(q_raw, adapter.matrix_b)
            h_p = _matmul(p_raw, adapter.matrix_b)

            q_delta = _matmul(h_q, adapter.matrix_a)
            p_delta = _matmul(h_p, adapter.matrix_a)

            q_hat = [
                [q_raw[i][d] + scale * q_delta[i][d] for d in range(adapter.dim)]
                for i in range(n_samples)
            ]
            p_hat = [
                [p_raw[i][d] + scale * p_delta[i][d] for d in range(adapter.dim)]
                for i in range(n_samples)
            ]

            q_normed, q_norms = _normalize_rows(q_hat)
            p_normed, p_norms = _normalize_rows(p_hat)

            # Similarity matrix (N x N) and stable row-wise softmax
            p_normed_t = _transpose(p_normed)
            raw_sims = _matmul(q_normed, p_normed_t)
            sim_mat = [[val / tau for val in row] for row in raw_sims]

            probs: list[list[float]] = []
            diag_losses: list[float] = []
            for i in range(n_samples):
                row_max = max(sim_mat[i])
                exps = [math.exp(val - row_max) for val in sim_mat[i]]
                denom = sum(exps) or 1.0
                row_probs = [e / denom for e in exps]
                probs.append(row_probs)
                diag_losses.append(-math.log(max(row_probs[i], 1e-12)))

            final_loss = sum(diag_losses) / n_samples

            # 2. Backward pass: dL/dS = (probs - I) / (N * tau)
            grad_sim = [
                [
                    (probs[i][j] - (1.0 if i == j else 0.0)) / (n_samples * tau)
                    for j in range(n_samples)
                ]
                for i in range(n_samples)
            ]

            grad_q_normed = _matmul(grad_sim, p_normed)
            grad_p_normed = _matmul(_transpose(grad_sim), q_normed)

            def _backprop_norm(
                grad_out: list[list[float]], x: list[list[float]], norms: list[float]
            ) -> list[list[float]]:
                result: list[list[float]] = []
                for i in range(n_samples):
                    nrm = norms[i]
                    dot = sum(grad_out[i][d] * x[i][d] for d in range(adapter.dim))
                    scale_x = dot / (nrm * nrm)
                    result.append(
                        [(grad_out[i][d] - x[i][d] * scale_x) / nrm for d in range(adapter.dim)]
                    )
                return result

            grad_q_hat = _backprop_norm(grad_q_normed, q_hat, q_norms)
            grad_p_hat = _backprop_norm(grad_p_normed, p_hat, p_norms)

            grad_a_q = _matmul(_transpose(h_q), grad_q_hat)
            grad_a_p = _matmul(_transpose(h_p), grad_p_hat)
            grad_a = [
                [
                    max(-1.0, min(1.0, scale * (grad_a_q[r][d] + grad_a_p[r][d])))
                    for d in range(adapter.dim)
                ]
                for r in range(adapter.rank)
            ]

            a_t = _transpose(adapter.matrix_a)
            grad_b_q = _matmul(q_raw_t, _matmul(grad_q_hat, a_t))
            grad_b_p = _matmul(p_raw_t, _matmul(grad_p_hat, a_t))
            grad_b = [
                [
                    max(-1.0, min(1.0, scale * (grad_b_q[d][r] + grad_b_p[d][r])))
                    for r in range(adapter.rank)
                ]
                for d in range(adapter.dim)
            ]

            # 3. Adam weight update + cosine decay schedule
            step += 1
            b1_corr = 1.0 - (beta1**step)
            b2_corr = 1.0 - (beta2**step)
            current_lr = lr * 0.5 * (1.0 + math.cos(math.pi * epoch / epochs))

            for r in range(adapter.rank):
                for d in range(adapter.dim):
                    g = grad_a[r][d]
                    m_a[r][d] = beta1 * m_a[r][d] + (1.0 - beta1) * g
                    v_a[r][d] = beta2 * v_a[r][d] + (1.0 - beta2) * (g * g)
                    m_hat = m_a[r][d] / b1_corr
                    v_hat = v_a[r][d] / b2_corr
                    adapter.matrix_a[r][d] -= current_lr * m_hat / (math.sqrt(v_hat) + eps)

            for d in range(adapter.dim):
                for r in range(adapter.rank):
                    g = grad_b[d][r]
                    m_b[d][r] = beta1 * m_b[d][r] + (1.0 - beta1) * g
                    v_b[d][r] = beta2 * v_b[d][r] + (1.0 - beta2) * (g * g)
                    m_hat = m_b[d][r] / b1_corr
                    v_hat = v_b[d][r] / b2_corr
                    adapter.matrix_b[d][r] -= current_lr * m_hat / (math.sqrt(v_hat) + eps)

        return final_loss
