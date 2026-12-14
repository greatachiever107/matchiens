"""Walk-forward (chronological) backtest.

For each test season S: train on seasons before S-1, tune hyperparameters and fit the calibration temperature
on season S-1 (validation), then predict season S, which the models have never seen. Nothing from S, or later,
is used anywhere in that fold. All candidates are scored on the identical set of test matches.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..features.football_ml import BASELINE_COLUMNS, ELO_FEATURES, WINDOW_FEATURES
from ..predictions.calibration import apply_temperature, fit_temperature
from .evaluation import classification_metrics, paired_bootstrap_diff, per_match_log_loss

TARGETS = {
    "result": {"y": "y_result", "k": 3, "classes": ["home", "draw", "away"]},
    "btts": {"y": "y_btts", "k": 2, "classes": ["no", "yes"]},
    "over_2_5": {"y": "y_over_2_5", "k": 2, "classes": ["under", "over"]},
}
BOTH = WINDOW_FEATURES + ELO_FEATURES


def baseline_probs(df: pd.DataFrame, target: str) -> np.ndarray:
    if target == "result":
        return df[["base_home", "base_draw", "base_away"]].to_numpy()
    p = df["base_btts" if target == "btts" else "base_over_2_5"].to_numpy()
    return np.column_stack([1 - p, p])


@dataclass
class Spec:
    name: str
    features: list[str]
    grid: list[dict]
    build: callable


def candidate_specs() -> list[Spec]:
    lr = lambda C: make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=3000))  # noqa: E731
    return [
        Spec("logreg_window", WINDOW_FEATURES, [{"C": c} for c in (0.0005, 0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0)], lambda C: lr(C)),
        Spec("logreg_window_elo", BOTH, [{"C": c} for c in (0.0005, 0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0)], lambda C: lr(C)),
        Spec("hgb_window_elo", BOTH, [{"max_depth": d, "learning_rate": r} for d in (2, 3) for r in (0.03, 0.08)],
             lambda max_depth, learning_rate: HistGradientBoostingClassifier(
                 max_depth=max_depth, learning_rate=learning_rate, max_iter=150, l2_regularization=1.0, random_state=0)),
        Spec("random_forest_window_elo", BOTH, [{"min_samples_leaf": n} for n in (10, 25)],
             lambda min_samples_leaf: RandomForestClassifier(
                 n_estimators=300, min_samples_leaf=min_samples_leaf, max_features="sqrt", random_state=0, n_jobs=-1)),
    ]


def _log_loss(p, y):
    return float(per_match_log_loss(p, y).mean())


def run_backtest(features: pd.DataFrame, target: str = "result", first_test_index: int = 4) -> dict:
    cfg = TARGETS[target]
    df = features[features["eligible"]].copy()
    order = list(dict.fromkeys(features.sort_values("kickoff")["season"]))
    folds = [(order[:i - 1], order[i - 1], order[i]) for i in range(first_test_index, len(order))]
    preds: dict[str, list] = {}
    y_all, fold_tag, chosen = [], [], []
    y_col = cfg["y"]

    def add(name, p):
        preds.setdefault(name, []).append(p)

    for train_seasons, val_season, test_season in folds:
        tr, va, te = (df[df.season.isin(train_seasons)], df[df.season == val_season], df[df.season == test_season])
        if len(tr) < 100 or len(va) < 50 or len(te) == 0:
            continue
        ytr, yva, yte = tr[y_col].to_numpy(), va[y_col].to_numpy(), te[y_col].to_numpy()
        y_all.append(yte)
        fold_tag += [test_season] * len(te)

        add("poisson_baseline", baseline_probs(te, target))
        prior = np.bincount(ytr, minlength=cfg["k"]) / len(ytr)
        add("class_frequency_prior", np.tile(prior, (len(te), 1)))

        fold_choice = {"test_season": test_season, "val_season": val_season, "train_rows": len(tr), "val_rows": len(va), "test_rows": len(te)}
        chosen_probs = {}
        for spec in candidate_specs():
            best = None
            for params in spec.grid:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    model = spec.build(**params).fit(tr[spec.features], ytr)
                pv = model.predict_proba(va[spec.features])
                score = _log_loss(pv, yva)
                if best is None or score < best[0]:
                    best = (score, params, model, pv)
            _, params, model, pv = best
            pt = model.predict_proba(te[spec.features])
            add(spec.name, pt)
            t = fit_temperature(pv, yva)          # temperature fitted on validation only
            add(spec.name + "+temperature", apply_temperature(pt, t))
            chosen_probs[spec.name] = pt
            fold_choice[spec.name] = {"params": params, "temperature": round(t, 3)}
        add("ensemble_mean_of_3", np.mean([chosen_probs[n] for n in ("logreg_window_elo", "hgb_window_elo", "random_forest_window_elo")], axis=0))
        chosen.append(fold_choice)

    y = np.concatenate(y_all)
    pooled = {n: np.vstack(v) for n, v in preds.items()}
    base_loss = per_match_log_loss(pooled["poisson_baseline"], y)
    report = {"target": target, "classes": cfg["classes"], "n_test": int(len(y)), "folds": chosen, "candidates": {}}
    tags = np.array(fold_tag)
    for name, p in pooled.items():
        loss = per_match_log_loss(p, y)
        entry = {"pooled": classification_metrics(p, y),
                 "log_loss_by_test_season": {s: float(loss[tags == s].mean()) for s in dict.fromkeys(fold_tag)}}
        if name != "poisson_baseline":
            entry["vs_poisson_log_loss"] = paired_bootstrap_diff(loss, base_loss)
        report["candidates"][name] = entry
    report["_probs"] = pooled
    report["_y"] = y
    return report
