# Matchiens build status

Last updated 14 December 2026. Anything not listed as verified has not been run.

## What the site does today
- Football only. Every other sport is shown as awaiting a data provider and gets no prediction.
- A trained model serves Premier League win/draw/loss estimates from Express (`server/footballModel.js`).
  When it cannot (other competitions, unknown team names, thin history), the labelled Poisson baseline is used.
- Over/under 2.5 and both-teams-to-score use the baseline, because no trained model beat it.
- The Python engine is not deployed. The site does not need it for the trained model.

## Trained model
- Multinomial logistic regression with temperature calibration on 26 features, exported to
  `shared/models/football_result_v1.json` (version 1.0.0). History runs to 6 December 2026.
- Walk-forward backtest on 1,631 unseen matches: accuracy about 51%, log loss 0.998 against 1.022 for the
  Poisson baseline (95% interval for the gap excludes zero).
- About 10 candidates were compared on the same matches, so the margin is probably a little optimistic.
  Live predictions are NOT yet stored, so nothing confirms it on new matches.
- Retrain regularly: `python scripts/update_football_data.py`, then `python scripts/train_football_model.py`.

## Verified on 14 December 2026
- `npm test` passes, including JavaScript matching the Python model on a golden file.
- `npm run build` succeeds.
- Python: 45 tests run and pass, 4 of them skipped.
- With demo data, the API starts and answers health, status, sports, fixtures, model-performance
  and a match prediction (baseline).

## Not verified
- Live football-data.org data, including whether its team names match the model's alias table.
- The website in a real browser, and the Render and Vercel deployments.
- The Python FastAPI service, database models, migrations and Dockerfile.

## Known gaps
- `/api/model-performance` still says no trained model exists. It needs to report the model above.
- The model file's caveat says live predictions are tracked. They are not.
- Prediction storage (needs Supabase), user accounts, admin dashboard, other sports, XGBoost-style candidates.
