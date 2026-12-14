"""Loader for Football-Data.co.uk season CSV files (free public historical results).

Only match identity, final/half-time scores and basic match statistics are kept. Bookmaker odds
columns are deliberately never read: Matchiens has no betting features and odds are not model inputs.
Kickoff is stored at date granularity (00:00 UTC of the match day) because older files have no kick-off time;
the feature builder only uses matches from strictly earlier days, so same-day matches never see each other.
"""
from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

PROVIDER = "football-data.co.uk"
COMPETITIONS = {"E0": "England Premier League"}
STAT_COLUMNS = ("HTHG", "HTAG", "HS", "AS", "HST", "AST", "HC", "AC", "HY", "AY", "HR", "AR", "HF", "AF")
REQUIRED_COLUMNS = ("Div", "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG")


def team_slug(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _date(text: str) -> datetime:
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(text.strip(), fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise ValueError(f"unrecognised date '{text}'")


@dataclass
class LoadReport:
    path: str
    rows_read: int = 0
    unplayed: int = 0
    rejected: list[tuple[int, str]] = field(default_factory=list)


def load_football_data_csv(path: Path, season: str) -> tuple[list[dict], LoadReport]:
    """Returns (rows ready for validate_finished_matches, report). `season` e.g. '2324'."""
    path = Path(path)
    report = LoadReport(str(path))
    rows: list[dict] = []
    with path.open(encoding="utf-8-sig", newline="") as f:   # utf-8-sig strips the BOM these files carry
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path.name}: missing columns {missing}")
        for i, r in enumerate(reader):
            report.rows_read += 1
            if not (r["HomeTeam"] or "").strip():
                continue                                    # blank trailing line
            if (r["FTHG"] or "").strip() == "" or (r["FTAG"] or "").strip() == "":
                report.unplayed += 1                        # fixture without a result: not an error, not training data
                continue
            try:
                hg, ag = int(r["FTHG"]), int(r["FTAG"])
                ko = _date(r["Date"])
            except ValueError as e:
                report.rejected.append((i, str(e)))
                continue
            ftr = (r.get("FTR") or "").strip()
            if ftr and ftr != ("H" if hg > ag else "A" if hg < ag else "D"):
                report.rejected.append((i, f"FTR '{ftr}' disagrees with score {hg}-{ag}"))
                continue
            home, away = r["HomeTeam"].strip(), r["AwayTeam"].strip()
            stats = {}
            for c in STAT_COLUMNS:
                try:
                    stats[c] = float(r[c]) if r.get(c) not in (None, "") else None
                except ValueError:
                    stats[c] = None
            rows.append({
                "provider": PROVIDER,
                "provider_match_id": f"{r['Div']}:{ko.date().isoformat()}:{team_slug(home)}:{team_slug(away)}",
                "competition": COMPETITIONS.get(r["Div"], r["Div"]),
                "season": season,
                "kickoff": ko,
                "home_id": team_slug(home), "away_id": team_slug(away),
                "home_name": home, "away_name": away,
                "home_goals": hg, "away_goals": ag,
                "data_source": "csv_import",
                "stats": stats,
            })
    return rows, report
