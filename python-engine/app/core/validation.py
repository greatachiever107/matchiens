"""Probability and output validation shared by every sport."""
from __future__ import annotations

import math
from typing import Mapping


def validate_distribution(probs: Mapping[str, float], tol: float = 1e-6) -> None:
    """Mutually exclusive outcomes (e.g. home/draw/away): each in [0,1], summing to ~1."""
    for k, v in probs.items():
        if not isinstance(v, (int, float)) or math.isnan(v) or not 0.0 <= v <= 1.0:
            raise ValueError(f"Probability '{k}' is invalid: {v!r}")
    total = sum(probs.values())
    if abs(total - 1.0) > tol:
        raise ValueError(f"Probabilities sum to {total:.8f}, expected 1")


def validate_probability(name: str, p: float) -> None:
    if not isinstance(p, (int, float)) or math.isnan(p) or not 0.0 <= p <= 1.0:
        raise ValueError(f"Probability '{name}' is invalid: {p!r}")
