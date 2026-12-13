"""Leakage-safe feature table for football ML models.

Matches are processed in date order, one match-day at a time. Every feature for a match-day is computed
from state that contains ONLY earlier days; results are added to the state after the whole day is done.
Window features reuse app.features.football.team_form (the same code the live engine uses), so training and
serving see identical numbers. Elo is an extra experiment: it needs long history, so it cannot yet be
computed from a live request and is flagged separately (see ELO_FEATURES).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime

import numpy as np
import pandas as pd

from ..predictions.poisson import expected_goals, outcome_probabilities
from .football import h2h_goals, team_form

MIN_GAMES = 5            # both teams need this many earlier matches to get a prediction
ELO_START, ELO_K, ELO_HOME_ADV = 1500.0, 20.0, 60.0

WINDOW_FEATURES = [
    "h_gf10", "h_ga10", "a_gf10", "a_ga10", "h_gf5", "h_ga5", "a_gf5", "a_ga5",
    "h_ppg5", "a_ppg5", "h_ppg10", "a_ppg10", "h_venue_gf", "h_venue_ga", "a_venue_gf", "a_venue_ga",
    "h_rest", "a_rest", "xg_home", "xg_away", "xg_diff", "gd5_diff", "ppg5_diff",
]
ELO_FEATURES = ["elo_home", "elo_away", "elo_diff"]
BASELINE_COLUMNS = ["base_home", "base_draw", "base_away", "base_btts", "base_over_2_5"]


def _elo_expected(ra: float, rb: float) -> float:
    return 1.0 / (1.0 + 10 ** ((rb - ra) / 400.0))


def build_feature_table(matches: pd.DataFrame) -> pd.DataFrame:
    """`matches`: one row per finished match with columns id, season, kickoff (tz-aware), home_id, away_id,
    home_goals, away_goals. Returns one row per match with features, targets, and the Poisson baseline's
    pre-match probabilities. `eligible` marks rows where both teams had >= MIN_GAMES earlier matches."""
    m = matches.sort_values(["kickoff", "id"]).reset_index(drop=True)
    history: dict = defaultdict(list)       # team -> list of match dicts (only completed earlier days)
    elo: dict = defaultdict(lambda: ELO_START)
    out = []
    for _, day in m.groupby("kickoff", sort=True):
        pending = []
        for r in day.itertuples():
            ko: datetime = r.kickoff.to_pydatetime()
            h, a, mid = r.home_id, r.away_id, r.id
            hh, ah = history[h], history[a]
            f10h, f10a = team_form(h, hh, ko, mid), team_form(a, ah, ko, mid)
            f5h, f5a = team_form(h, hh, ko, mid, limit=5), team_form(a, ah, ko, mid, limit=5)
            n_h2h, h2h_h, h2h_a = h2h_goals([x for x in hh if a in (x["home_id"], x["away_id"])], h, a, ko, mid)
            xg = expected_goals(f10h, f10a, n_h2h, h2h_h, h2h_a)
            row = {
                "id": mid, "season": r.season, "kickoff": r.kickoff, "home_id": h, "away_id": a,
                "n_home": f10h.games, "n_away": f10a.games,
                "eligible": bool(f10h.games >= MIN_GAMES and f10a.games >= MIN_GAMES and xg is not None),
                "y_result": 0 if r.home_goals > r.away_goals else 1 if r.home_goals == r.away_goals else 2,
                "y_btts": int(r.home_goals > 0 and r.away_goals > 0),
                "y_over_2_5": int(r.home_goals + r.away_goals > 2),
                "home_goals": r.home_goals, "away_goals": r.away_goals,
            }
            if row["eligible"]:
                nz = lambda v, fb: fb if v is None or (isinstance(v, float) and np.isnan(v)) else v  # noqa: E731
                lh, la = xg
                row.update({
                    "h_gf10": f10h.overall.gf, "h_ga10": f10h.overall.ga, "a_gf10": f10a.overall.gf, "a_ga10": f10a.overall.ga,
                    "h_gf5": f5h.overall.gf, "h_ga5": f5h.overall.ga, "a_gf5": f5a.overall.gf, "a_ga5": f5a.overall.ga,
                    "h_ppg5": f5h.ppg, "a_ppg5": f5a.ppg, "h_ppg10": f10h.ppg, "a_ppg10": f10a.ppg,
                    "h_venue_gf": nz(f10h.home.gf, f10h.overall.gf), "h_venue_ga": nz(f10h.home.ga, f10h.overall.ga),
                    "a_venue_gf": nz(f10a.away.gf, f10a.overall.gf), "a_venue_ga": nz(f10a.away.ga, f10a.overall.ga),
                    "h_rest": min(f10h.days_since_last or 30.0, 30.0), "a_rest": min(f10a.days_since_last or 30.0, 30.0),
                    "xg_home": lh, "xg_away": la, "xg_diff": lh - la,
                    "gd5_diff": (f5h.overall.gf - f5h.overall.ga) - (f5a.overall.gf - f5a.overall.ga),
                    "ppg5_diff": f5h.ppg - f5a.ppg,
                    "elo_home": elo[h], "elo_away": elo[a], "elo_diff": elo[h] + ELO_HOME_ADV - elo[a],
                })
                p = outcome_probabilities(lh, la)
                row.update({"base_home": p["home_win"], "base_draw": p["draw"], "base_away": p["away_win"],
                            "base_btts": p["both_teams_to_score"], "base_over_2_5": p["over_2_5_goals"]})
            out.append(row)
            pending.append(r)
        # day finished: only now do results become history
        for r in pending:
            rec = {"id": r.id, "date": r.kickoff.to_pydatetime(), "home_id": r.home_id, "away_id": r.away_id,
                   "home_goals": r.home_goals, "away_goals": r.away_goals}
            history[r.home_id].append(rec)
            history[r.away_id].append(rec)
            exp_h = _elo_expected(elo[r.home_id] + ELO_HOME_ADV, elo[r.away_id])
            score = 1.0 if r.home_goals > r.away_goals else 0.5 if r.home_goals == r.away_goals else 0.0
            delta = ELO_K * (score - exp_h)
            elo[r.home_id] += delta
            elo[r.away_id] -= delta
    return pd.DataFrame(out)
