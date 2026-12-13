"""Model registry + deployment policy.

A candidate is deployed only if it passes absolute quality gates AND beats both the deployed
model and the Poisson baseline on the same unseen, chronologically later matches. A failed
candidate never touches the deployed model, so the old model stays available.
Storage here is a JSON file (single-node, atomic writes); app/database/models.py has the Postgres table
for the multi-instance setup.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

STATUSES = ("candidate", "deployed", "retired", "rejected")


@dataclass(frozen=True)
class DeploymentPolicy:
    min_test_matches: int = 300
    min_relative_logloss_improvement: float = 0.005   # candidate must cut log loss by >= 0.5%
    max_calibration_error: float = 0.05               # expected calibration error ceiling
    require_chronological_split: bool = True
    require_significant_improvement: bool = True      # paired-bootstrap 95% interval of the log-loss gap must exclude zero
    must_beat_class_prior: bool = True                # must also beat 'always predict the base rates'


@dataclass
class ModelRecord:
    sport: str
    target: str
    algorithm: str
    version: str
    training_dataset: str
    training_period: tuple[str, str]
    data_source: str                       # 'provider' | 'csv_import' | 'demo'
    competition: str | None = None
    metrics: dict = field(default_factory=dict)  # log_loss, brier, ece, accuracy, n_test, baseline_log_loss
    chronological_split: bool = True
    status: str = "candidate"
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    decision_reasons: list[str] = field(default_factory=list)

    def scope(self) -> tuple:
        return (self.sport, self.competition, self.target)


def evaluate_candidate(c: ModelRecord, current: ModelRecord | None, p: DeploymentPolicy) -> tuple[bool, list[str]]:
    fails: list[str] = []
    m = c.metrics
    if c.data_source == "demo":
        fails.append("trained on demo data")
    if p.require_chronological_split and not c.chronological_split:
        fails.append("evaluation was not a chronological split")
    for key in ("log_loss", "ece", "n_test", "baseline_log_loss"):
        if m.get(key) is None:
            fails.append(f"missing metric '{key}'")
    if p.require_significant_improvement and m.get("diff_ci95_hi") is None:
        fails.append("missing metric 'diff_ci95_hi' (bootstrap interval vs baseline)")
    if p.must_beat_class_prior and m.get("prior_log_loss") is None:
        fails.append("missing metric 'prior_log_loss'")
    if fails:
        return False, fails
    if p.require_significant_improvement and m["diff_ci95_hi"] >= 0:
        fails.append("improvement over the baseline is not statistically distinguishable from noise")
    if p.must_beat_class_prior and m["log_loss"] >= m["prior_log_loss"]:
        fails.append("does not beat the class-frequency prior")
    if m["n_test"] < p.min_test_matches:
        fails.append(f"only {m['n_test']} unseen test matches (need {p.min_test_matches})")
    if m["ece"] > p.max_calibration_error:
        fails.append(f"calibration error {m['ece']:.3f} above {p.max_calibration_error}")
    need = lambda ref: ref * (1 - p.min_relative_logloss_improvement)  # noqa: E731
    if m["log_loss"] >= need(m["baseline_log_loss"]):
        fails.append("does not beat the Poisson baseline by the required margin")
    if current is not None:
        cur_ll = current.metrics.get("log_loss")
        if cur_ll is not None and m["log_loss"] >= need(cur_ll):
            fails.append("does not beat the currently deployed model by the required margin")
    return (not fails), (fails or ["passed all deployment gates"])


class ModelRegistry:
    def __init__(self, path: Path, policy: DeploymentPolicy | None = None):
        self.path = Path(path)
        self.policy = policy or DeploymentPolicy()
        self._lock = threading.Lock()
        self._records: dict[str, ModelRecord] = {}
        self._load()

    def _load(self) -> None:
        if self.path.exists():
            for d in json.loads(self.path.read_text()):
                d["training_period"] = tuple(d["training_period"])
                r = ModelRecord(**d)
                self._records[r.id] = r

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent)
        with os.fdopen(fd, "w") as f:
            json.dump([asdict(r) for r in self._records.values()], f, indent=2)
        os.replace(tmp, self.path)  # atomic: a crash never leaves a half-written registry

    def register(self, record: ModelRecord) -> ModelRecord:
        with self._lock:
            record.status = "candidate"
            self._records[record.id] = record
            self._save()
            return record

    def deployed(self, sport: str, target: str, competition: str | None = None) -> ModelRecord | None:
        return next((r for r in self._records.values() if r.status == "deployed" and r.scope() == (sport, competition, target)), None)

    def try_deploy(self, model_id: str) -> tuple[bool, list[str]]:
        with self._lock:
            cand = self._records[model_id]
            current = self.deployed(cand.sport, cand.target, cand.competition)
            ok, reasons = evaluate_candidate(cand, current, self.policy)
            cand.decision_reasons = reasons
            if ok:
                if current is not None:
                    current.status = "retired"
                cand.status = "deployed"
            else:
                cand.status = "rejected"   # the previously deployed model is untouched
            self._save()
            return ok, reasons

    def list(self, sport: str | None = None) -> list[ModelRecord]:
        return [r for r in self._records.values() if sport is None or r.sport == sport]
