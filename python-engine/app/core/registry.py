"""Sport registry, shared with Express via shared/sports.json.

A sport may only produce predictions when a data provider is connected (dataStatus == 'active')
AND a model exists for it. Everything else returns 'unavailable' with a reason: never a guess.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Availability:
    available: bool
    reason: str | None = None


class SportRegistry:
    def __init__(self, sports: list[dict]):
        self._sports = {s["id"]: s for s in sports}

    @classmethod
    def from_file(cls, path: Path) -> "SportRegistry":
        return cls(json.loads(Path(path).read_text())["sports"])

    def ids(self) -> list[str]:
        return list(self._sports)

    def get(self, sport_id: str) -> dict | None:
        return self._sports.get(sport_id)

    def availability(self, sport_id: str, fmt: str | None = None) -> Availability:
        s = self.get(sport_id)
        if s is None:
            return Availability(False, f"Unknown sport '{sport_id}'.")
        if s["dataStatus"] != "active":
            return Availability(False, f"{s['name']} is awaiting a data provider; no verified data, so no predictions.")
        if s["modelStatus"] == "none":
            return Availability(False, f"No model exists for {s['name']} yet.")
        if fmt is not None:
            f = next((x for x in s["formats"] if x["id"] == fmt), None)
            if f is None:
                return Availability(False, f"Unknown {s['name']} format '{fmt}'.")
            if f["dataStatus"] != "active":
                return Availability(False, f"{s['name']} {f['name']} is awaiting a data provider.")
        return Availability(True)
