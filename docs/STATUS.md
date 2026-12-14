# Matchiens build status

Last updated at the end of Stage 1 (foundation). Anything not listed as VERIFIED has been written but not run.

## Verified (tests run in the build sandbox)
- Node: `npm test` (model maths + 11 demo matches), `node server/engine.selftest.js` (engine client: auth header,
  error codes, timeout, request mapping, baseline fallback).
- Python: `cd python-engine && python3 -m unittest discover -s tests` (45 tests): probabilities valid and sum to 1,
  no future-match leakage, unsupported sports never produce predictions, demo data blocked from training,
  deployment gates (a failing candidate never replaces the deployed model), registry persistence,
  and numerical parity (9 decimal places) between the Python Poisson baseline and the original JavaScript model.

## Written but NOT run (no internet in the build sandbox, so these packages could not be installed)
- FastAPI app, Pydantic schemas, auth dependencies (`app/main.py`, `app/api/*`, `app/schemas.py`); 3 API tests skip until FastAPI is installed.
- SQLAlchemy models, Alembic migrations (0001 schema, 0002 Supabase RLS + immutable predictions), Dockerfile.
- Express routes `/api/sports`, `/api/model-performance`, `/api/matches/:id[/analysis|/prediction]` (syntax-checked only).
- The whole React frontend (no `node_modules`, so `vite build` was never run).
- Pinned versions in `requirements.txt` other than numpy/pandas/scipy/scikit-learn/joblib.

## Stage 2 (football) so far
- Free historical data: Football-Data.co.uk Premier League CSVs, 2018/19 to Dec 2026 (3,180 matches, 0 rejected, 0 duplicates).
  Odds columns are never read. Raw files stay in python-engine/data/ (git-ignored; third-party data).
- Leakage-safe feature table, walk-forward backtest (5 folds, 1,631 unseen matches), temperature calibration, metrics, paired bootstrap.
- Result (1X2): Elo-based models beat the Poisson baseline by about 2.5% log loss, interval excludes zero. The
  window-only models that the live engine can already compute do NOT beat it significantly. Elo needs a stored rating state
  (history database) before it can be served, so no trained model is deployed.
- BTTS and over/under 2.5: nothing beats the baseline or the base-rate prior. No model is offered for them.
- Caveat: about 10 candidates were compared on the same test matches, so the best margin is optimistic until confirmed on new matches.
- Refresh everything in one step: `python scripts/update_football_data.py` (downloads new results, validates, imports, re-runs the backtest; registers and deploys nothing).

## Trained model on the site (football, Premier League only)
- Model: multinomial logistic regression + temperature calibration on 26 features (recent form, goals, points, rest days,
  Poisson expected goals, Elo ratings). Exported as `shared/models/football_result_v1.json` (no pickles), evaluated by
  Express in `server/footballModel.js`. Training: `python scripts/train_football_model.py` (needs `data/processed`).
- Evidence (walk-forward backtest, 1,631 matches the models had not seen): log loss 0.998 vs 1.022 for the Poisson
  baseline, gap significant at 95% and in the same direction in every test season; accuracy about 51%. Roughly 10 candidates
  were compared on the same matches, so the margin is probably slightly optimistic. Confirmation needs live tracking
  (prediction storage is the next step and needs Supabase).
- Rules enforced in code and tests: JS equals the Python reference to 1e-9 on a golden file; no result from the kickoff day
  or later is used; only Premier League history counts; unknown team names, unrated teams or thin history give NO
  prediction and the page falls back to the labelled baseline.
- Known limits: Elo ratings are as of the last data import (`history_through` in the model file), so refresh data and
  retrain regularly; goal-line markets (BTTS, over/under) still use the baseline because nothing beat it; live
  football-data.org team names are matched through an alias table that has not been checked against the live API
  (unmatched names are logged and shown as "could not be matched").

## Not built yet
- Stage 2 remainder: serving a trained model (needs a stored team-rating history), XGBoost/LightGBM/CatBoost candidates
  (not installed on the dev machine), football-data.org adapter for upcoming fixtures, prediction storage in Postgres.
- Stage 3: basketball, tennis, esports, cricket, volleyball, rugby (each blocked on a data provider; see DATA_PROVIDERS.md).
- Stage 4: ensembles, calibration, scheduled retraining.
- Stage 5: user accounts UI (Supabase Auth), admin dashboard, prediction centre, statistics centre, charts.

## Honest state of the models
No machine-learning model has been trained. The only model is the Poisson baseline carried over from MatchLens.
It has no backtest record, so its output is labelled `calibration_status: unvalidated`, and `/api/model-performance`
reports no accuracy figures. Those appear only after a model is trained and evaluated on real historical data.
