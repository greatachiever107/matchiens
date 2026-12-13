"""Chronological backtest of football models against the Poisson baseline.

    python scripts/run_backtest.py --data data/processed/football_matches.csv.gz

Writes reports/football_backtest.json and prints a summary. Deployment gates are checked as a DRY RUN:
nothing is registered or deployed by this script.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.features.football_ml import build_feature_table  # noqa: E402
from app.training.backtest import TARGETS, run_backtest  # noqa: E402
from app.training.model_registry import DeploymentPolicy, ModelRecord, evaluate_candidate  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/processed/football_matches.csv.gz")
    ap.add_argument("--out", default="reports/football_backtest.json")
    a = ap.parse_args()

    df = pd.read_csv(a.data)
    if (df["data_source"] == "demo").any():
        raise SystemExit("Refusing to run: demo data found in the training file.")
    df["kickoff"] = pd.to_datetime(df["kickoff"], utc=True)
    df["season"] = df["season"].astype(str).str.zfill(4)
    t0 = time.time()
    feats = build_feature_table(df[["id", "season", "kickoff", "home_id", "away_id", "home_goals", "away_goals"]])
    print(f"features: {len(feats)} matches, {int(feats.eligible.sum())} eligible ({feats.eligible.mean():.0%} coverage), {time.time()-t0:.1f}s")

    policy = DeploymentPolicy()
    out = {"data_file": a.data, "n_matches": int(len(df)), "targets": {}}
    for target in TARGETS:
        rep = run_backtest(feats, target)
        rep.pop("_probs"); rep.pop("_y")
        base = rep["candidates"]["poisson_baseline"]["pooled"]
        print(f"\n=== {target}: {rep['n_test']} unseen test matches (walk-forward, {len(rep['folds'])} folds) ===")
        print(f"{'candidate':34}{'logloss':>9}{'brier':>8}{'acc':>7}{'ece':>7}  vs Poisson (95% CI)        gates")
        for name, c in rep["candidates"].items():
            p = c["pooled"]
            diff = c.get("vs_poisson_log_loss")
            d = f"{diff['mean_diff']:+.4f} [{diff['ci95'][0]:+.4f},{diff['ci95'][1]:+.4f}]" if diff else "(reference)"
            gate = ""
            if diff and name not in ("class_frequency_prior",):
                rec = ModelRecord(sport="football", target=target, algorithm=name, version="dry-run", training_dataset=a.data,
                                  training_period=("2018-08-10", "2026-12-06"), data_source="csv_import",
                                  metrics={"log_loss": p["log_loss"], "ece": p["ece"], "n_test": p["n"], "baseline_log_loss": base["log_loss"],
                                           "diff_ci95_hi": diff["ci95"][1], "prior_log_loss": rep["candidates"]["class_frequency_prior"]["pooled"]["log_loss"]})
                ok, why = evaluate_candidate(rec, None, policy)
                c["gate"] = {"passes": ok, "reasons": why}
                gate = "PASS" if ok else "fail"
            print(f"{name:34}{p['log_loss']:9.4f}{p['brier']:8.4f}{p['accuracy']:7.3f}{p['ece']:7.3f}  {d:28}{gate}")
        out["targets"][target] = rep
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=2, default=str))
    print(f"\nwrote {a.out}")


if __name__ == "__main__":
    main()
