"""Golden test file: scenarios + the Python reference outputs. The JavaScript server must reproduce them.
Scenarios are SYNTHETIC (random scores, real team slugs so Elo ratings exist); they exist only to test code."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from .result_model import ResultModel
from .serving import serve

UTC = timezone.utc


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def build_golden(artifact: dict, n: int = 40, seed: int = 7) -> dict:
    rnd = random.Random(seed)
    model = ResultModel(artifact)
    teams = sorted(artifact["elo"]["ratings"])
    scenarios = []
    for k in range(n):
        h, a = rnd.sample(teams, 2)
        ko = datetime(2026, 12, 1, tzinfo=UTC) + timedelta(days=rnd.randint(0, 120), hours=rnd.randint(11, 21), minutes=rnd.choice([0, 15, 30, 45]))
        mid = f"g{k}"

        def hist(team, count):
            out = []
            for i in range(count):
                opp = f"opp{rnd.randint(1, 30)}"
                day = rnd.choice([-1] * 1 + list(range(-220, -1)) + [0, 0, 3, 9])        # includes same-day and future matches
                when = (ko + timedelta(days=day)).replace(hour=rnd.randint(11, 21), minute=rnd.choice([0, 30]))
                home = rnd.random() < 0.5
                played = rnd.random() > 0.04                                            # a few without a score
                gh, ga = (rnd.randint(0, 4), rnd.randint(0, 4)) if played else (None, None)
                out.append({"id": f"{team}-{k}-{i}", "date": when, "home_id": team if home else opp, "away_id": opp if home else team,
                            "home_goals": gh, "away_goals": ga})
            return out

        n_hist = rnd.choice([0, 3, 5, 8, 12, 15, 25])
        home_hist, away_hist = hist(h, n_hist), hist(a, rnd.choice([0, 4, 10, 14, 25]))
        h2h = []
        for i in range(rnd.choice([0, 1, 3, 5, 9])):
            when = ko + timedelta(days=-rnd.randint(2, 900), hours=rnd.randint(-3, 3))
            home = rnd.random() < 0.5
            h2h.append({"id": f"h2h-{k}-{i}", "date": when, "home_id": h if home else a, "away_id": a if home else h,
                        "home_goals": rnd.randint(0, 4), "away_goals": rnd.randint(0, 4)})
        if k % 7 == 0:                                                                   # the match itself must be ignored
            home_hist.append({"id": mid, "date": ko - timedelta(hours=2), "home_id": h, "away_id": a, "home_goals": 9, "away_goals": 0})
        out = serve(model, h, a, ko, mid, home_hist, away_hist, h2h)
        ser = lambda ms: [{"id": m["id"], "date": _iso(m["date"]), "homeId": m["home_id"], "awayId": m["away_id"],  # noqa: E731
                           "homeGoals": m["home_goals"], "awayGoals": m["away_goals"]} for m in ms]
        scenarios.append({"input": {"homeSlug": h, "awaySlug": a, "kickoff": _iso(ko), "matchId": mid,
                                    "homeHist": ser(home_hist), "awayHist": ser(away_hist), "h2h": ser(h2h)},
                          "expected": out})
    return {"model_version": artifact["version"], "scenarios": scenarios}
