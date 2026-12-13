"""Shared feature-engineering contract.

Rule for every sport: features for a match may only use matches with kickoff STRICTLY BEFORE
that match's kickoff (and never the match itself). `matches_before` is the single choke point.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Sequence


def matches_before(matches: Iterable[dict], kickoff: datetime, exclude_id=None) -> list[dict]:
    return [m for m in matches if m["date"] < kickoff and (exclude_id is None or str(m["id"]) != str(exclude_id))]


def mean(xs: Sequence[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None
