"""Football match-result model (home / draw / away): multinomial logistic regression + temperature calibration.

The trained model is exported as a plain JSON artifact (scaler, coefficients, temperature, Elo ratings, evaluation
facts). No pickles: it is human-readable, safe to load, and the same file is evaluated by Python (here) and by the
Express server (server/footballModel.js). Parity between the two is tested against a golden file."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ...features.football_ml import ELO_FEATURES, WINDOW_FEATURES

FEATURES = WINDOW_FEATURES + ELO_FEATURES
CLASSES = ["home", "draw", "away"]

FACTOR_LABELS = {
    "elo_diff": "Team ratings (Elo, with home advantage)",
    "elo_home": "Home team rating (Elo)", "elo_away": "Away team rating (Elo)",
    "xg_diff": "Gap in expected goals from recent matches",
    "xg_home": "Home expected goals", "xg_away": "Away expected goals",
    "ppg5_diff": "Points per game, last 5 matches",
    "gd5_diff": "Goal difference, last 5 matches",
    "h_ppg5": "Home team points per game, last 5", "a_ppg5": "Away team points per game, last 5",
    "h_ppg10": "Home team points per game, last 10", "a_ppg10": "Away team points per game, last 10",
    "h_gf10": "Home team goals scored, last 10", "h_ga10": "Home team goals conceded, last 10",
    "a_gf10": "Away team goals scored, last 10", "a_ga10": "Away team goals conceded, last 10",
    "h_gf5": "Home team goals scored, last 5", "h_ga5": "Home team goals conceded, last 5",
    "a_gf5": "Away team goals scored, last 5", "a_ga5": "Away team goals conceded, last 5",
    "h_venue_gf": "Home team goals scored at home", "h_venue_ga": "Home team goals conceded at home",
    "a_venue_gf": "Away team goals scored away", "a_venue_ga": "Away team goals conceded away",
    "h_rest": "Home team rest days", "a_rest": "Away team rest days",
}


def export_artifact(pipeline, temperature: float, meta: dict) -> dict:
    scaler, lr = pipeline.named_steps["standardscaler"], pipeline.named_steps["logisticregression"]
    assert list(lr.classes_) == [0, 1, 2], "class order must be home, draw, away"
    return {
        **meta,
        "features": FEATURES,
        "classes": CLASSES,
        "scaler": {"mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist()},
        "coef": lr.coef_.tolist(),
        "intercept": lr.intercept_.tolist(),
        "temperature": float(temperature),
        "hyperparameters": {"C": float(lr.C)},
    }


@dataclass
class ResultModel:
    a: dict

    @classmethod
    def from_file(cls, path: Path) -> "ResultModel":
        return cls(json.loads(Path(path).read_text()))

    def _z(self, feats: dict) -> np.ndarray:
        x = np.array([feats[f] for f in self.a["features"]], dtype=float)
        return (x - np.array(self.a["scaler"]["mean"])) / np.array(self.a["scaler"]["scale"])

    def predict(self, feats: dict) -> np.ndarray:
        z = self._z(feats)
        logits = np.array(self.a["coef"]) @ z + np.array(self.a["intercept"])
        e = np.exp(logits - logits.max())
        p = e / e.sum()
        q = np.power(np.clip(p, 1e-12, 1.0), 1.0 / self.a["temperature"])
        return q / q.sum()

    def factors(self, feats: dict, top: int = 3) -> list[dict]:
        """Largest contributions to 'home vs away' in the model's log-odds (a linear model makes this exact)."""
        z = self._z(feats)
        gap = (np.array(self.a["coef"])[0] - np.array(self.a["coef"])[2]) * z
        order = np.argsort(-np.abs(gap))[:top]
        return [{"feature": self.a["features"][i], "label": FACTOR_LABELS[self.a["features"][i]],
                 "favours": "home" if gap[i] > 0 else "away", "strength": float(abs(gap[i]))} for i in order]
