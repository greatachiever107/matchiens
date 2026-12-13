"""Football features for the baseline model (mirrors server/analysis.js so both agree)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .base import matches_before, mean

HISTORY_LIMIT = 10


@dataclass(frozen=True)
class Split:
    played: int
    gf: float | None
    ga: float | None


@dataclass(frozen=True)
class TeamForm:
    games: int
    overall: Split
    home: Split
    away: Split
    days_since_last: float | None
    ppg: float | None = None          # points per game (3 win, 1 draw) over the window


def _split(rows: list[tuple[bool, int, int]]) -> Split:
    return Split(len(rows), mean([r[1] for r in rows]), mean([r[2] for r in rows]))


def team_form(team_id, history: list[dict], kickoff: datetime, match_id=None, limit: int = HISTORY_LIMIT) -> TeamForm:
    played = [
        m for m in matches_before(history, kickoff, match_id)
        if m.get("home_goals") is not None and m.get("away_goals") is not None
        and team_id in (m["home_id"], m["away_id"])
    ]
    played.sort(key=lambda m: m["date"], reverse=True)
    played = played[:limit]
    rows = []
    for m in played:
        is_home = m["home_id"] == team_id
        rows.append((is_home, m["home_goals"] if is_home else m["away_goals"], m["away_goals"] if is_home else m["home_goals"]))
    rest = (kickoff - played[0]["date"]).total_seconds() / 86400 if played else None
    pts = [3 if r[1] > r[2] else 1 if r[1] == r[2] else 0 for r in rows]
    return TeamForm(
        games=len(rows),
        overall=_split(rows),
        home=_split([r for r in rows if r[0]]),
        away=_split([r for r in rows if not r[0]]),
        days_since_last=rest,
        ppg=mean(pts),
    )


def h2h_goals(h2h: list[dict], home_id, away_id, kickoff: datetime, match_id=None, limit: int = HISTORY_LIMIT):
    games = [
        m for m in matches_before(h2h, kickoff, match_id)
        if m.get("home_goals") is not None and m.get("away_goals") is not None
        and {m["home_id"], m["away_id"]} == {home_id, away_id}
    ]
    games.sort(key=lambda m: m["date"], reverse=True)
    games = games[:limit]
    goals = lambda m, t: m["home_goals"] if m["home_id"] == t else m["away_goals"]  # noqa: E731
    return len(games), mean([goals(m, home_id) for m in games]), mean([goals(m, away_id) for m in games])
