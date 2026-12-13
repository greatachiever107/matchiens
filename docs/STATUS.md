# Matchiens build status

Last updated at the end of Stage 1 (foundation). Anything not listed as VERIFIED has been written but not run.

## Verified (tests run in the build sandbox)
- Node: `npm test` (model maths + 11 demo matches), `node server/engine.selftest.js` (engine client: auth header,
  error codes, timeout, request mapping, baseline fallback).
- Python: `cd python-engine && python3 -m unittest discover -s tests` (14 tests): probabilities valid and sum to 1,
  no future-match leakage, unsupported sports never produce predictions, demo data blocked from training,
  deployment gates (a failing candidate never replaces the deployed model), registry persistence,
  and numerical parity (9 decimal places) between the Python Poisson baseline and the original JavaScript model.

## Written but NOT run (no internet in the build sandbox, so these packages could not be installed)
- FastAPI app, Pydantic schemas, auth dependencies (`app/main.py`, `app/api/*`, `app/schemas.py`); 3 API tests skip until FastAPI is installed.
- SQLAlchemy models, Alembic migrations (0001 schema, 0002 Supabase RLS + immutable predictions), Dockerfile.
- Express routes `/api/sports`, `/api/model-performance`, `/api/matches/:id[/analysis|/prediction]` (syntax-checked only).
- The whole React frontend (no `node_modules`, so `vite build` was never run).
- Pinned versions in `requirements.txt` other than numpy/pandas/scipy/scikit-learn/joblib.

## Not built yet
- Stage 2: verified historical football data import, ML training (logistic regression, random forest, XGBoost,
  LightGBM, CatBoost), chronological backtesting, prediction storage in Postgres.
- Stage 3: basketball, tennis, esports, cricket, volleyball, rugby (each blocked on a data provider; see DATA_PROVIDERS.md).
- Stage 4: ensembles, calibration, scheduled retraining.
- Stage 5: user accounts UI (Supabase Auth), admin dashboard, prediction centre, statistics centre, charts.

## Honest state of the models
No machine-learning model has been trained. The only model is the Poisson baseline carried over from MatchLens.
It has no backtest record, so its output is labelled `calibration_status: unvalidated`, and `/api/model-performance`
reports no accuracy figures. Those appear only after a model is trained and evaluated on real historical data.
