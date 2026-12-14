"""Train, validate and export the football match-result model.

    python scripts/train_football_model.py

1. Runs the walk-forward backtest of the exact procedure used below and checks the deployment gates.
2. Fits the final model: train on seasons before the last two complete-or-current seasons; choose C and the calibration
   temperature on the last two; Elo ratings are replayed through the latest match.
3. Only if the gates pass, writes shared/models/football_result_v1.json (+ a golden test file) and registers the model.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.data.team_names import ALIASES, alias_map  # noqa: E402
from app.features.football_ml import ELO_HOME_ADV, ELO_K, ELO_START, MIN_GAMES, build_feature_table  # noqa: E402
from app.models.football.golden import build_golden  # noqa: E402
from app.models.football.result_model import FEATURES, ResultModel, export_artifact  # noqa: E402
from app.predictions.calibration import apply_temperature, fit_temperature  # noqa: E402
from app.training.backtest import run_backtest  # noqa: E402
from app.training.evaluation import classification_metrics  # noqa: E402
from app.training.model_registry import DeploymentPolicy, ModelRecord, ModelRegistry, evaluate_candidate  # noqa: E402

SHARED = ROOT.parent / "shared" / "models"
CANDIDATE = "logreg_window_elo+temperature"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data/processed/football_matches.csv.gz"))
    ap.add_argument("--registry", default=str(ROOT / "var/model_registry.json"))
    a = ap.parse_args()

    df = pd.read_csv(a.data)
    if (df["data_source"] == "demo").any():
        raise SystemExit("Refusing to train: demo data found.")
    df["kickoff"] = pd.to_datetime(df["kickoff"], utc=True)
    df["season"] = df["season"].astype(str).str.zfill(4)
    feats, elo, last_date = build_feature_table(df[["id", "season", "kickoff", "home_id", "away_id", "home_goals", "away_goals"]], return_state=True)

    # 1. Backtest of this procedure and the deployment gates
    rep = run_backtest(feats, "result")
    cand, base, prior = rep["candidates"][CANDIDATE], rep["candidates"]["poisson_baseline"], rep["candidates"]["class_frequency_prior"]
    pm = cand["pooled"]
    print(f"backtest ({rep['n_test']} unseen matches): {CANDIDATE} log loss {pm['log_loss']:.4f} | Poisson {base['pooled']['log_loss']:.4f} | prior {prior['pooled']['log_loss']:.4f}")
    policy = DeploymentPolicy()
    record = ModelRecord(sport="football", target="match_result", algorithm="logistic_regression+temperature", version="1.0.0",
                         training_dataset=Path(a.data).name, training_period=(str(df.kickoff.min().date()), str(last_date.date())),
                         data_source="csv_import", competition="England Premier League",
                         metrics={"log_loss": pm["log_loss"], "ece": pm["ece"], "n_test": pm["n"], "baseline_log_loss": base["pooled"]["log_loss"],
                                  "diff_ci95_hi": cand["vs_poisson_log_loss"]["ci95"][1], "prior_log_loss": prior["pooled"]["log_loss"],
                                  "brier": pm["brier"], "accuracy": pm["accuracy"]})
    ok, reasons = evaluate_candidate(record, None, policy)
    print("gates:", "PASS" if ok else "FAIL", reasons)
    if not ok:
        raise SystemExit(2)

    # 2. Final fit: train < last two seasons; C and temperature chosen on the last two
    order = list(dict.fromkeys(feats.sort_values("kickoff")["season"]))
    train_s, val_s = order[:-2], order[-2:]
    el = feats[feats.eligible]
    tr, va = el[el.season.isin(train_s)], el[el.season.isin(val_s)]
    best = None
    for C in (0.0005, 0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0):
        pipe = make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=3000)).fit(tr[FEATURES], tr["y_result"])
        ll = classification_metrics(pipe.predict_proba(va[FEATURES]), va["y_result"].to_numpy())["log_loss"]
        if best is None or ll < best[0]:
            best = (ll, C, pipe)
    _, C, pipe = best
    pv = pipe.predict_proba(va[FEATURES])
    T = fit_temperature(pv, va["y_result"].to_numpy())
    val_metrics = classification_metrics(apply_temperature(pv, T), va["y_result"].to_numpy())
    print(f"final fit: train {train_s[0]}-{train_s[-1]} ({len(tr)} rows), validation {val_s} ({len(va)} rows), C={C}, T={T:.3f}, validation log loss {val_metrics['log_loss']:.4f}")

    meta = {
        "name": "football_result_logreg", "version": "1.0.0", "kind": "trained", "algorithm": "multinomial logistic regression + temperature scaling",
        "target": "match_result", "competition": "England Premier League",
        "applies_to": {"league_names": ["Premier League"], "league_ids": [2021, 39], "country": "England"},
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "training": {"data_file": Path(a.data).name, "data_source": "Football-Data.co.uk season CSVs (free public results)",
                     "train_seasons": train_s, "validation_seasons": val_s, "n_train": int(len(tr)), "n_validation": int(len(va)),
                     "history_through": last_date.date().isoformat(), "min_games": MIN_GAMES},
        "evaluation": {"method": "walk-forward backtest of this procedure; each season scored on matches no model had seen",
                       "n_test": pm["n"], "log_loss": pm["log_loss"], "brier": pm["brier"], "accuracy": pm["accuracy"], "ece": pm["ece"],
                       "poisson_baseline_log_loss": base["pooled"]["log_loss"], "class_prior_log_loss": prior["pooled"]["log_loss"],
                       "vs_poisson_log_loss": cand["vs_poisson_log_loss"],
                       "caveat": "About 10 candidate models were compared on these same matches, so the margin is probably a little optimistic. Live predictions are tracked to confirm it."},
        "elo": {"start": ELO_START, "k": ELO_K, "home_advantage": ELO_HOME_ADV, "ratings": {k: round(v, 4) for k, v in sorted(elo.items())},
                "as_of": last_date.date().isoformat()},
        "team_aliases": alias_map(),
    }
    art = export_artifact(pipe, T, meta)

    # Python/sklearn parity check on the validation rows
    model = ResultModel(art)
    for i in range(0, len(va), 25):
        row = va.iloc[i]
        got = model.predict({f: float(row[f]) for f in FEATURES})
        want = apply_temperature(pipe.predict_proba(va[FEATURES].iloc[[i]]), T)[0]
        assert np.allclose(got, want, atol=1e-9), "artifact disagrees with the fitted model"

    reg = ModelRegistry(Path(a.registry), policy)
    rec = reg.register(record)
    deployed, why = reg.try_deploy(rec.id)
    if not deployed:
        print("registry: candidate rejected, previous model stays in service:", why)
        raise SystemExit(3)
    SHARED.mkdir(parents=True, exist_ok=True)
    out = SHARED / "football_result_v1.json"
    out.write_text(json.dumps(art, indent=1))
    (SHARED / "football_result_v1.golden.json").write_text(json.dumps(build_golden(art)))
    print(f"registry: deployed {rec.id}")
    print(f"wrote {out} ({out.stat().st_size/1024:.1f} KB); {len(elo)} teams rated, history through {last_date.date()}")


if __name__ == "__main__":
    main()
