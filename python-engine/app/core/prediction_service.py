"""Orchestrates a prediction: availability check -> features -> model -> validated output."""
from __future__ import annotations

from datetime import datetime, timezone

from ..config import Settings
from ..features.football import h2h_goals, team_form
from ..predictions.poisson import expected_goals, outcome_probabilities
from .registry import SportRegistry
from .validation import validate_distribution, validate_probability

BASELINE_NAME = "football_poisson_baseline"
BASELINE_VERSION = "0.1.0"


def _data_quality(n_home: int, n_away: int) -> str:
    n = min(n_home, n_away)
    return "good" if n >= 8 else "fair" if n >= 5 else "limited"


class PredictionService:
    def __init__(self, registry: SportRegistry, settings: Settings):
        self.registry = registry
        self.settings = settings

    def predict(self, req: dict) -> dict:
        """`req` is a plain dict (already validated by the API layer's Pydantic schema)."""
        now = datetime.now(timezone.utc).isoformat()
        base = {
            "sport": req["sport"],
            "competition": req.get("competition"),
            "match_id": str(req["match_id"]),
            "home_team": req["home_team"]["name"],
            "away_team": req["away_team"]["name"],
            "data_source": req["data_source"],
            "generated_at": now,
        }
        avail = self.registry.availability(req["sport"], req.get("format"))
        if not avail.available:
            return {**base, "status": "unavailable", "reason": avail.reason}
        if req["data_source"] == "demo" and not self.settings.allow_demo_predictions:
            return {**base, "status": "unavailable", "reason": "Demo data is disabled in this environment."}

        if req["sport"] != "football":  # registry says available, but only football has a model today
            return {**base, "status": "unavailable", "reason": f"No model implemented for {req['sport']}."}

        ko, mid = req["kickoff"], req["match_id"]
        h, a = req["home_team"]["id"], req["away_team"]["id"]
        hf = team_form(h, req["home_history"], ko, mid)
        af = team_form(a, req["away_history"], ko, mid)
        n_h2h, h2h_h, h2h_a = h2h_goals(req["h2h"], h, a, ko, mid)
        xg = expected_goals(hf, af, n_h2h, h2h_h, h2h_a)
        if xg is None:
            return {**base, "status": "unavailable",
                    "reason": "Not enough recent matches for one of the teams (need at least 3 before kickoff)."}

        probs = outcome_probabilities(*xg)
        validate_distribution({k: probs[k] for k in ("home_win", "draw", "away_win")})
        for k, v in probs.items():
            if k != "top_scorelines":
                validate_probability(k, v)

        notes = [
            f"Expected goals from recent attack/defence averages: {xg[0]:.2f} (home) and {xg[1]:.2f} (away).",
            f"Based on the last {hf.games} matches for the home side and {af.games} for the away side.",
        ]
        if n_h2h >= 3:
            notes.append(f"Head-to-head ({n_h2h} meetings) carries 15% weight.")
        if req["data_source"] == "demo":
            notes.append("DEMO DATA: invented matches, shown for interface testing only.")
        return {
            **base,
            "status": "ok",
            "prediction": {
                **{k: v for k, v in probs.items() if k != "top_scorelines"},
                "expected_home_goals": xg[0],
                "expected_away_goals": xg[1],
                "top_scorelines": probs["top_scorelines"],
            },
            "confidence": {
                "calibration_status": "unvalidated",   # baseline has no backtest or calibration record yet
                "data_quality": _data_quality(hf.games, af.games),
                "sample_matches": {"home": hf.games, "away": af.games, "head_to_head": n_h2h},
            },
            "model": {"name": BASELINE_NAME, "version": BASELINE_VERSION, "kind": "baseline", "trained": False},
            "explanation": notes,
        }
