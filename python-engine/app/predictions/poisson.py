"""Poisson baseline: port of the original MatchLens goals model (server/analysis.js buildModel).

This is a statistical baseline, NOT a trained machine-learning model. It is the benchmark that
trained models must beat before deployment.
"""
from __future__ import annotations

import numpy as np
from scipy.stats import poisson

from ..features.football import TeamForm

MAX_GOALS = 10
MIN_GAMES = 3


def _blend(venue_val, venue_n, overall_val):
    if overall_val is None:
        return None
    if venue_val is None or not venue_n:
        return overall_val
    w = venue_n / (venue_n + 3)
    return w * venue_val + (1 - w) * overall_val


def expected_goals(home: TeamForm, away: TeamForm, h2h_n: int, h2h_home_goals, h2h_away_goals):
    """Returns (lambda_home, lambda_away) or None when either side has too little history."""
    if home.overall.played < MIN_GAMES or away.overall.played < MIN_GAMES:
        return None
    h_att = _blend(home.home.gf, home.home.played, home.overall.gf)
    h_def = _blend(home.home.ga, home.home.played, home.overall.ga)
    a_att = _blend(away.away.gf, away.away.played, away.overall.gf)
    a_def = _blend(away.away.ga, away.away.played, away.overall.ga)
    lh = (h_att + a_def) / 2
    la = (a_att + h_def) / 2
    if h2h_n >= 3:
        lh = 0.85 * lh + 0.15 * h2h_home_goals
        la = 0.85 * la + 0.15 * h2h_away_goals
    return float(np.clip(lh, 0.15, 5)), float(np.clip(la, 0.15, 5))


def score_grid(lh: float, la: float) -> np.ndarray:
    k = np.arange(MAX_GOALS + 1)
    return np.outer(poisson.pmf(k, lh), poisson.pmf(k, la))


def outcome_probabilities(lh: float, la: float) -> dict:
    g = score_grid(lh, la)
    i, j = np.indices(g.shape)
    p_home, p_draw, p_away = g[i > j].sum(), g[i == j].sum(), g[i < j].sum()
    norm = p_home + p_draw + p_away  # tiny mass beyond MAX_GOALS is renormalised away
    totals = np.array([g[(i + j) == t].sum() for t in range(2 * MAX_GOALS + 1)]) / norm
    out = {
        "home_win": float(p_home / norm),
        "draw": float(p_draw / norm),
        "away_win": float(p_away / norm),
        "both_teams_to_score": float(g[(i > 0) & (j > 0)].sum() / norm),
    }
    for line in (0.5, 1.5, 2.5, 3.5, 4.5):
        out[f"over_{str(line).replace('.', '_')}_goals"] = float(1 - totals[: int(line) + 1].sum())
    flat = sorted(((float(g[a, b] / norm), f"{a}-{b}") for a in range(MAX_GOALS + 1) for b in range(MAX_GOALS + 1)), reverse=True)
    out["top_scorelines"] = [{"score": s, "probability": p} for p, s in flat[:5]]
    return out
