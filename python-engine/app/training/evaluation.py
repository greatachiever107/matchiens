"""Metrics for probabilistic classification, plus a paired bootstrap for model-vs-baseline differences."""
from __future__ import annotations

import numpy as np
from sklearn.metrics import f1_score, precision_score, recall_score

EPS = 1e-12


def _clean(p: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), EPS, 1.0)
    return p / p.sum(axis=1, keepdims=True)


def per_match_log_loss(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    return -np.log(_clean(p)[np.arange(len(y)), y])


def brier(p: np.ndarray, y: np.ndarray) -> float:
    onehot = np.eye(p.shape[1])[y]
    return float(np.mean(np.sum((_clean(p) - onehot) ** 2, axis=1)))


def ece(p: np.ndarray, y: np.ndarray, bins: int = 10) -> float:
    """Expected calibration error on the predicted class's probability (top-label ECE)."""
    p = _clean(p)
    conf, pred = p.max(axis=1), p.argmax(axis=1)
    hit = (pred == y).astype(float)
    edges = np.linspace(0, 1, bins + 1)
    total = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (conf > lo) & (conf <= hi)
        if mask.any():
            total += mask.mean() * abs(hit[mask].mean() - conf[mask].mean())
    return float(total)


def classification_metrics(p: np.ndarray, y: np.ndarray) -> dict:
    p = _clean(p)
    pred = p.argmax(axis=1)
    return {
        "n": int(len(y)),
        "log_loss": float(per_match_log_loss(p, y).mean()),
        "brier": brier(p, y),
        "accuracy": float((pred == y).mean()),
        "precision_macro": float(precision_score(y, pred, average="macro", zero_division=0)),
        "recall_macro": float(recall_score(y, pred, average="macro", zero_division=0)),
        "f1_macro": float(f1_score(y, pred, average="macro", zero_division=0)),
        "ece": ece(p, y),
    }


def paired_bootstrap_diff(loss_a: np.ndarray, loss_b: np.ndarray, n_boot: int = 2000, seed: int = 0) -> dict:
    """Mean of (loss_a - loss_b) with a 95% interval. Negative = model A is better. Resamples matches, so it
    shows whether a gap is distinguishable from noise at this sample size."""
    d = np.asarray(loss_a) - np.asarray(loss_b)
    rng = np.random.default_rng(seed)
    means = np.array([d[rng.integers(0, len(d), len(d))].mean() for _ in range(n_boot)])
    lo, hi = np.percentile(means, [2.5, 97.5])
    return {"mean_diff": float(d.mean()), "ci95": [float(lo), float(hi)], "significant": bool(lo > 0 or hi < 0)}
