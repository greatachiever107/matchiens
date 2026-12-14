import 'dotenv/config';
import express from 'express';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createCache } from './cache.js';
import { createApiFootball } from './apiFootball.js';
import { createFootballData } from './footballData.js';
import { loadModel, trainedPrediction } from './footballModel.js';
import { demo } from './demo.js';
import { analyseMatch } from './analysis.js';
import { SPORTS, canPredict } from './sports.js';
import { createEngineClient, toEngineRequest, baselineFallback } from './engine.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const KEY = (process.env.API_FOOTBALL_KEY || '').trim();
const FD_TOKEN = (process.env.FOOTBALL_DATA_TOKEN || '').trim();
// DATA_PROVIDER: 'football-data' | 'api-football' | 'auto' (default: football-data if its token is set, else API-Football, else demo)
const WANT = (process.env.DATA_PROVIDER || 'auto').toLowerCase();
const TIMEZONE = process.env.TIMEZONE || 'Africa/Nairobi';
const PORT = Number(process.env.PORT) || 3001;
const PROVIDER =
  WANT === 'football-data' && FD_TOKEN ? 'football-data'
  : WANT === 'api-football' && KEY ? 'api-football'
  : WANT === 'auto' ? (FD_TOKEN ? 'football-data' : KEY ? 'api-football' : 'demo')
  : 'demo';
const MODE = PROVIDER === 'demo' ? 'demo' : 'live';

// Trained football model (JSON artifact). If the file is missing, everything silently falls back to the baseline.
const footballModel = loadModel();

const engine = createEngineClient({
  url: process.env.ENGINE_URL,
  key: process.env.ENGINE_SERVICE_KEY,
  timeoutMs: Number(process.env.ENGINE_TIMEOUT_MS) || 8000,
});

const cache = createCache(path.join(ROOT, '.cache', 'api-cache.json'));
const live =
  PROVIDER === 'football-data'
    ? createFootballData({ token: FD_TOKEN, cache, timezone: TIMEZONE })
    : PROVIDER === 'api-football'
      ? createApiFootball({ key: KEY, cache, timezone: TIMEZONE, minGapMs: Number(process.env.MIN_REQUEST_GAP_MS) || 1200 })
      : null;
const source = live ?? demo;

// Recent analyses, reused for 10 minutes so repeat views don't spend API quota.
const analysed = new Map();

const today = () => new Date().toLocaleDateString('en-CA', { timeZone: TIMEZONE });
const isDate = (s) => /^\d{4}-\d{2}-\d{2}$/.test(s || '');

async function analyse(id) {
  const data = await source.matchData(id);
  const result = analyseMatch(data);
  const date = new Date(result.fixture.kickoff).toLocaleDateString('en-CA', { timeZone: TIMEZONE });
  analysed.set(String(result.fixture.id), { date, result, raw: data, at: Date.now() });
  return analysed.get(String(result.fixture.id));
}

const app = express();
app.set('trust proxy', 1); // Render sits behind a proxy; needed for real client IPs

// CORS: allow the Vercel site (and local dev) to call this API.
// ALLOWED_ORIGINS is a comma-separated list, e.g. https://matchlens.vercel.app
const allowed = (process.env.ALLOWED_ORIGINS || '')
  .split(',')
  .map((s) => s.trim().replace(/\/+$/, ''))
  .filter(Boolean);
app.use((req, res, next) => {
  const origin = req.headers.origin;
  const ok =
    origin &&
    (allowed.includes(origin) ||
      /^http:\/\/localhost:\d+$/.test(origin) ||
      (process.env.ALLOW_VERCEL_PREVIEWS === 'true' && /^https:\/\/[a-z0-9-]+\.vercel\.app$/.test(origin)));
  if (ok) {
    res.setHeader('Access-Control-Allow-Origin', origin);
    res.setHeader('Vary', 'Origin');
    res.setHeader('Access-Control-Allow-Methods', 'GET, OPTIONS');
  }
  if (req.method === 'OPTIONS') return res.sendStatus(204);
  next();
});

// Per-visitor limit on fresh match analyses, so strangers can't drain your daily API quota.
const ANALYSES_PER_HOUR = Number(process.env.ANALYSES_PER_HOUR) || 20;
const hits = new Map();
function withinLimit(req, res) {
  const now = Date.now();
  const list = (hits.get(req.ip) || []).filter((t) => now - t < 3600_000);
  if (list.length >= ANALYSES_PER_HOUR) {
    res.status(429).json({ error: `You’ve opened ${ANALYSES_PER_HOUR} matches in the last hour. Try again later.` });
    return false;
  }
  list.push(now);
  hits.set(req.ip, list);
  return true;
}

// Analysis for one match: reuse anything from the last 10 minutes (free), else count it against the visitor.
async function getAnalysis(req, res) {
  if (!/^\d+$/.test(req.params.id)) {
    res.status(400).json({ error: 'Invalid match id.' });
    return null;
  }
  const recent = analysed.get(req.params.id);
  if (recent && Date.now() - recent.at < 600_000) return recent;
  if (!withinLimit(req, res)) return null;
  return analyse(req.params.id);
}

// Basic hardening headers for every response.
app.use((req, res, next) => {
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Referrer-Policy', 'no-referrer');
  next();
});

app.get('/api/health', (req, res) => res.json({ ok: true }));

app.get('/api/status', (req, res) => {
  res.json({ mode: MODE, provider: PROVIDER, timezone: TIMEZONE, today: today(), quota: live?.quota ?? null });
});

// Sport registry: which sports exist and which have a verified data source.
app.get('/api/sports', (req, res) => {
  res.json({ sports: SPORTS.map((s) => ({ ...s, dataStatus: s.id === 'football' && MODE === 'demo' ? 'demo' : s.dataStatus })) });
});

// Model performance. The trained football model runs inside Express, so its backtest record comes from
// its own artifact. Models from the Python engine are added when that service is connected.
function localModels() {
  if (footballModel?.evaluation) {
    const { name, version, competition, evaluation, training } = footballModel;
    return [{ sport: 'football', name, version, competition, kind: 'trained', trained: true, evaluation, historyThrough: training?.history_through ?? null }];
  }
  return SPORTS.filter((s) => s.modelStatus !== 'none').map((s) => ({ sport: s.id, name: s.baselineModel, kind: 'baseline', trained: false, evaluation: null }));
}

app.get('/api/model-performance', async (req, res) => {
  const note = footballModel?.evaluation
    ? 'These figures come from a backtest on past matches. Live predictions are not stored yet, so they have not been confirmed on new matches.'
    : 'No trained model has an evaluation record yet.';
  const base = { generatedAt: new Date().toISOString(), note };
  try {
    const perf = await engine.performance();
    return res.json({ ...perf, ...base, engine: { connected: true }, models: [...localModels(), ...(perf.models ?? [])] });
  } catch (e) {
    res.json({ ...base, engine: { connected: false, reason: e.code === 'disabled' ? 'Python prediction engine not configured (ENGINE_URL).' : e.message }, models: localModels() });
  }
});

app.get('/api/fixtures', async (req, res, next) => {
  try {
    const date = isDate(req.query.date) ? req.query.date : today();
    const fixtures = await source.fixturesByDate(date, today());
    res.json({ date, fixtures });
  } catch (e) {
    next(e);
  }
});

// Match analysis. /api/match/:id is the original route; /api/matches/:id[/analysis] are aliases.
app.get(['/api/match/:id', '/api/matches/:id', '/api/matches/:id/analysis'], async (req, res, next) => {
  try {
    const entry = await getAnalysis(req, res);
    if (entry) res.json({ ...entry.result, trained: trainedPrediction(entry.raw, footballModel) });
  } catch (e) {
    next(e);
  }
});

// Prediction: ask the Python engine; if it is down or slow, fall back to the built-in baseline.
// Sports without a verified data source never reach the engine and never get a number.
app.get('/api/matches/:id/prediction', async (req, res, next) => {
  try {
    const sport = String(req.query.sport || 'football');
    if (!canPredict(sport)) {
      return res.json({ status: 'unavailable', sport, reason: `${sport} has no verified data provider or model yet, so no prediction is generated.` });
    }
    const entry = await getAnalysis(req, res);
    if (!entry) return;
    const trained = sport === 'football' ? trainedPrediction(entry.raw, footballModel) : null;
    if (trained?.status === 'ok') {
      const base = baselineFallback(entry.result, entry.raw, 'trained model used');
      return res.json({
        status: 'ok', sport, competition: base.competition, match_id: base.match_id, home_team: base.home_team, away_team: base.away_team,
        data_source: base.data_source, generated_at: new Date().toISOString(), served_by: 'express_model',
        prediction: { home_win: trained.probs.home, draw: trained.probs.draw, away_win: trained.probs.away },
        // Goal markets still come from the Poisson baseline; no trained model beat it for these in backtesting.
        baseline_markets: base.prediction ?? null,
        confidence: { calibration_status: 'validated', data_quality: trained.sample.home >= 8 && trained.sample.away >= 8 ? 'good' : 'fair', sample_matches: trained.sample },
        model: { name: trained.model.name, version: trained.model.version, kind: 'trained', trained: true },
        explanation: trained.factors.map((f) => `${f.label} favours the ${f.favours} side.`),
      });
    }
    try {
      const out = await engine.predict(toEngineRequest(entry.raw, sport));
      return res.json({ ...out, served_by: 'engine' });
    } catch (e) {
      if (e.code !== 'disabled') console.warn(JSON.stringify({ level: 'warn', msg: 'engine unavailable, using baseline', code: e.code, status: e.status }));
      return res.json(baselineFallback(entry.result, entry.raw, e.code ?? 'error'));
    }
  } catch (e) {
    next(e);
  }
});

// Serve the built React app in production (npm run build && npm start).
const dist = path.join(ROOT, 'dist');
if (fs.existsSync(dist)) {
  app.use(express.static(dist));
  app.get(/^(?!\/api).*/, (req, res) => res.sendFile(path.join(dist, 'index.html')));
}

// eslint-disable-next-line no-unused-vars
app.use((err, req, res, next) => {
  console.error(err);
  res.status(err.status || 500).json({ error: err.message || 'Something went wrong.' });
});

app.listen(PORT, () => {
  console.log(`Matchiens API on http://localhost:${PORT} (${PROVIDER}, ${TIMEZONE}, engine ${engine.enabled ? 'configured' : 'off: using built-in baseline'})`);
  if (MODE === 'demo') console.log('No API_FOOTBALL_KEY set: serving invented demo data.');
});
