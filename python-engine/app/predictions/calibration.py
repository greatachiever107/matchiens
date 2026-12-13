"""Probability calibration. Temperature scaling: one parameter, fitted on a held-out validation season
(never on test data), so it cannot overfit the way per-bin methods do on a few hundred matches."""
from __future__ import annotations

import numpy as np

EPS = 1e-12


def apply_temperature(p: np.ndarray, t: float) -> np.ndarray:
    q = np.power(np.clip(p, EPS, 1.0), 1.0 / t)
    return q / q.sum(axis=1, keepdims=True)


def fit_temperature(p_val: np.ndarray, y_val: np.ndarray, grid=np.linspace(0.6, 2.0, 57)) -> float:
    def ll(t):
        q = apply_temperature(p_val, t)
        return -np.mean(np.log(np.clip(q[np.arange(len(y_val)), y_val], EPS, 1.0)))
    return float(min(grid, key=ll))
