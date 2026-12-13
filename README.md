# Matchiens

Multi-sport statistical analysis and machine-learning match estimates.
*Every sport. Every match. Every statistic. Intelligent predictions.*

Matchiens is an analytics and research platform. It has no betting, wagering, odds or bookmaker features.
Predictions are statistical estimates, never guarantees.

**Read first:** [docs/STATUS.md](docs/STATUS.md) says exactly what is tested, untested and not yet built.

## What exists today
- Football fixtures and match analysis from API-Football (or clearly-marked demo data without a key): form,
  head-to-head, goals, corners, cards, and Poisson baseline probabilities.
- A sport registry (`shared/sports.json`). Only football has a data source; every other sport is shown as
  "awaiting data provider" and produces no predictions.
- A Python FastAPI prediction engine (`python-engine/`) with a model registry whose deployment gates stop a worse or
  demo-trained model from replacing a good one.
- Express falls back to the built-in baseline if the engine is unavailable.

## Run it
```bash
npm install
cp .env.example .env     # add API_FOOTBALL_KEY for real data; empty = demo data
npm run dev              # http://localhost:5173
npm test                 # model maths + demo pipeline
node server/engine.selftest.js
cd python-engine && python3 -m unittest discover -s tests
```

## Layout
```
src/              React frontend (Matchiens dark dashboard, icons in public/icons)
server/           Express API, API-Football client, cache, Poisson baseline, engine client
shared/sports.json  sport registry used by both Express and Python
python-engine/    FastAPI service, features, models, training/registry, Postgres models + Alembic migrations
docs/             STATUS, DATA_PROVIDERS, DEPLOYMENT
```

Deployment, Supabase setup, migrations and cost notes: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
Data sources and licensing: [docs/DATA_PROVIDERS.md](docs/DATA_PROVIDERS.md).
