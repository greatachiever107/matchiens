"""Historical match validation: schema, timestamps, duplicates, and the demo-data training guard."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable

ALLOWED_SOURCES = {"provider", "csv_import", "demo"}
REQUIRED = ("provider", "provider_match_id", "kickoff", "home_id", "away_id", "home_goals", "away_goals", "data_source")


class DemoDataError(ValueError):
    """Raised when demo/invented data is offered to a training or evaluation step."""


@dataclass
class ValidationReport:
    valid: list[dict] = field(default_factory=list)
    errors: list[tuple[int, str]] = field(default_factory=list)       # (row index, message)
    duplicates: list[tuple[int, str]] = field(default_factory=list)


def parse_ts(value) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp has no timezone")
    return dt.astimezone(timezone.utc)


def validate_finished_matches(rows: Iterable[dict], now: datetime | None = None) -> ValidationReport:
    now = now or datetime.now(timezone.utc)
    report = ValidationReport()
    seen_provider: set[tuple] = set()
    seen_fixture: set[tuple] = set()
    for i, r in enumerate(rows):
        missing = [k for k in REQUIRED if r.get(k) is None]
        if missing:
            report.errors.append((i, f"missing fields: {', '.join(missing)}"))
            continue
        if r["data_source"] not in ALLOWED_SOURCES:
            report.errors.append((i, f"unknown data_source '{r['data_source']}'"))
            continue
        try:
            ko = parse_ts(r["kickoff"])
        except (ValueError, TypeError) as e:
            report.errors.append((i, f"bad kickoff timestamp: {e}"))
            continue
        if ko > now:
            report.errors.append((i, "kickoff is in the future but a result is recorded"))
            continue
        if r["home_id"] == r["away_id"]:
            report.errors.append((i, "home and away team are the same"))
            continue
        hg, ag = r["home_goals"], r["away_goals"]
        if not all(isinstance(g, int) and not isinstance(g, bool) and 0 <= g <= 99 for g in (hg, ag)):
            report.errors.append((i, f"implausible score {hg!r}-{ag!r}"))
            continue
        pk = (r["provider"], str(r["provider_match_id"]))
        fk = (r["home_id"], r["away_id"], ko)
        if pk in seen_provider or fk in seen_fixture:
            report.duplicates.append((i, f"duplicate of an earlier row ({pk[0]}:{pk[1]})"))
            continue
        seen_provider.add(pk)
        seen_fixture.add(fk)
        report.valid.append({**r, "kickoff": ko})
    return report


def assert_trainable(rows: Iterable[dict]) -> None:
    """Hard guard: invented demo data must never reach training or evaluation."""
    for r in rows:
        if r.get("data_source") == "demo":
            raise DemoDataError("Demo data cannot be used for training or evaluation.")
