"""Reference implementation of live serving for the football result model.

Rules (mirrored exactly in server/footballModel.js and checked against a golden file):
  * kickoff and every match date are floored to the UTC day, as in training (older data has no kick-off times)
  * only matches strictly before the kickoff day count; the match itself is excluded
  * each team's history is its own matches plus the shared head-to-head matches, de-duplicated by id
  * both teams must have an Elo rating, and enough history, or there is NO prediction
"""
from __future__ import annotations

from datetime import datetime, timezone

from ...features.football_ml import match_features
from .result_model import ResultModel


def floor_day(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def _prep(matches: list[dict]) -> list[dict]:
    return [{"id": m["id"], "date": floor_day(m["date"]), "home_id": m["home_id"], "away_id": m["away_id"],
             "home_goals": m.get("home_goals"), "away_goals": m.get("away_goals")} for m in matches]


def _dedupe(matches: list[dict]) -> list[dict]:
    seen, out = set(), []
    for m in matches:
        if str(m["id"]) not in seen:
            seen.add(str(m["id"]))
            out.append(m)
    return out


def serve(model: ResultModel, home_slug: str, away_slug: str, kickoff: datetime, match_id,
          home_hist: list[dict], away_hist: list[dict], h2h: list[dict]) -> dict:
    ratings = model.a["elo"]["ratings"]
    if home_slug not in ratings or away_slug not in ratings:
        return {"status": "unavailable", "code": "unrated", "reason": "A team has no rating in the model."}
    ko = floor_day(kickoff)
    hh = _dedupe(_prep(home_hist) + _prep(h2h))
    ah = _dedupe(_prep(away_hist) + _prep(h2h))
    mf = match_features(home_slug, away_slug, hh, ah, ko, match_id, ratings[home_slug], ratings[away_slug])
    if not mf["eligible"]:
        return {"status": "unavailable", "code": "not_enough_history",
                "reason": "Not enough recent Premier League matches for one of the teams."}
    feats = mf["features"]
    probs = model.predict(feats)
    return {"status": "ok", "probs": probs.tolist(), "features": {k: feats[k] for k in model.a["features"]},
            "factors": model.factors(feats), "n_home": mf["n_home"], "n_away": mf["n_away"], "n_h2h": mf["n_h2h"]}
