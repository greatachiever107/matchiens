# Deployment

## Applying a new zip and deploying it in one command (Windows)
```powershell
powershell -ExecutionPolicy Bypass -File .\deploy.ps1 -NoPush   # merge + build + test, nothing committed
powershell -ExecutionPolicy Bypass -File .\deploy.ps1           # merge + test + commit + push (triggers Render and Vercel)
```
It refuses to run on uncommitted changes, never touches `.env`, `.venv`, `node_modules` or data, and refuses to commit
secrets, packages, data files or zips. Undo a bad update with `git restore . ; git clean -fd` before it is pushed, or
`git revert HEAD` after.

## Quick path: website on Vercel, API on Render (free plans, no engine or Supabase yet)
1. Put the project on GitHub (private repo is fine). `.env`, `node_modules`, `.venv`, data files and zips are git-ignored.
2. Render: New > Blueprint > pick the repo. Set `FOOTBALL_DATA_TOKEN`; leave `ALLOWED_ORIGINS` for step 4. Wait for the
   deploy and note the URL (https://matchiens-api.onrender.com or similar). Check `<url>/api/health` returns `{"ok":true}`.
3. Vercel: Add New > Project > pick the repo. Framework Vite is detected. Add the environment variable
   `VITE_API_URL` = the Render URL (no trailing slash) and deploy. Vite bakes this in at build time, so changing it later needs a redeploy.
4. Back in Render, set `ALLOWED_ORIGINS` to your Vercel URL (no trailing slash). Render redeploys. Without this the browser blocks the API.
Free-plan behaviour: Render sleeps after about 15 minutes idle, so the first visit afterwards can take up to a minute, and its
disk (the API cache) is wiped on sleep and redeploys. Vercel preview URLs are not in ALLOWED_ORIGINS, so only the production URL works.


```
Browser (Vercel) -> Express API (Render) -> Python engine (Render, Docker) -> Supabase Postgres
                         |                        ^
                         +-- API-Football         +-- Supabase Auth tokens verified here and in Express
```

## 1. Supabase (database + login)
1. Create a project at supabase.com. Save the database password.
2. Project Settings > Database: copy the **pooled** connection string (port 6543) into `DATABASE_URL` and the
   **direct** string (port 5432) into `MIGRATION_DATABASE_URL`.
3. Project Settings > API: copy the JWT secret into `SUPABASE_JWT_SECRET` (or the JWKS URL into `SUPABASE_JWKS_URL`
   if your project uses asymmetric signing keys). The service-role key stays on servers only, never in the browser.
4. Make someone an admin: Authentication > Users > edit the user's **app_metadata** to `{"role": "admin"}`.
   (Users cannot edit app_metadata, unlike user_metadata, so they cannot promote themselves.)
5. Run migrations:
   ```bash
   cd python-engine
   pip install -r requirements.txt
   export MIGRATION_DATABASE_URL='postgresql://...:5432/postgres'
   alembic upgrade head
   ```
   Migration 0002 enables Row Level Security on every table and makes the `predictions` table immutable.
6. Backups: Supabase Pro includes daily backups; the free plan does not. For the free plan, schedule `pg_dump` yourself.

## 2. Python engine (Render, Docker)
- New Web Service, runtime Docker, Dockerfile path `python-engine/Dockerfile`, build context = repo root.
- Environment: `ENVIRONMENT=production`, `ENGINE_SERVICE_KEY` (generate with `openssl rand -hex 32`), `DATABASE_URL`,
  `SUPABASE_JWT_SECRET`, `ALLOW_DEMO_PREDICTIONS=false`.
- Health check path: `/health`.

## 3. Express API (Render, as before)
Add `ENGINE_URL` (the engine's Render URL) and the same `ENGINE_SERVICE_KEY`. If `ENGINE_URL` is empty or the
engine is down, predictions fall back to the built-in Poisson baseline and say so in the response.

## 4. Website (Vercel, as before)
`VITE_API_URL` = the Express API URL.

## Running locally
```bash
npm install && cp .env.example .env && npm run dev             # site + API on :5173 / :3001
cd python-engine && pip install -r requirements.txt
uvicorn app.main:app --port 8000                                 # then set ENGINE_URL=http://localhost:8000
```

## Costs and compute (approximate; check each provider's current pricing)
- Supabase: free tier pauses inactive projects and has no backups; plan on Pro (about $25/month) for a live site.
- Render: the free tier sleeps after inactivity and has little memory. Expect roughly $7/month per always-on service
  (API and engine), more for extra memory.
- **Training does not belong on a web instance.** Football models on tabular data train in minutes on a laptop;
  run training locally or as a scheduled job, then register the model. Serving predictions from small models is cheap.
- Neural networks are not planned until there is enough data to justify them, and would need a bigger machine.
- API-Football: the free 100 requests/day cannot backfill several seasons of history; a paid plan is needed for Stage 2.
