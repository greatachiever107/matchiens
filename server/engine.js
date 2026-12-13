// Client for the Python prediction engine (FastAPI). Server-to-server only: the key never reaches the browser.
// Every call has a timeout; callers fall back to the local baseline when the engine is unavailable.

export class EngineError extends Error {
  constructor(message, code, status) {
    super(message);
    this.code = code; // 'disabled' | 'timeout' | 'unreachable' | 'rejected' | 'bad_response'
    this.status = status;
  }
}

export function createEngineClient({ url, key, timeoutMs = 8000, fetchImpl = fetch } = {}) {
  const base = (url || '').replace(/\/+$/, '');
  const enabled = !!base;

  async function call(path, { method = 'GET', body } = {}) {
    if (!enabled) throw new EngineError('Prediction engine is not configured.', 'disabled');
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), timeoutMs);
    let res;
    try {
      res = await fetchImpl(`${base}${path}`, {
        method,
        signal: ctl.signal,
        headers: { 'content-type': 'application/json', ...(key ? { 'x-engine-key': key } : {}) },
        body: body ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      throw new EngineError(e.name === 'AbortError' ? 'Prediction engine timed out.' : 'Prediction engine is unreachable.', e.name === 'AbortError' ? 'timeout' : 'unreachable');
    } finally {
      clearTimeout(timer);
    }
    const json = await res.json().catch(() => null);
    if (!res.ok) throw new EngineError(`Prediction engine rejected the request (HTTP ${res.status}).`, 'rejected', res.status);
    if (json == null) throw new EngineError('Prediction engine returned an unreadable response.', 'bad_response');
    return json;
  }

  return {
    enabled,
    health: () => call('/health'),
    predict: (payload) => call('/predict', { method: 'POST', body: payload }),
    performance: () => call('/models/performance'),
  };
}

// Convert Express's normalised match data into the engine's request schema.
export function toEngineRequest(raw, sport = 'football') {
  const hist = (list) =>
    list.map((m) => ({ id: m.id, date: m.date, home_id: m.homeId, away_id: m.awayId, home_goals: m.homeGoals, away_goals: m.awayGoals }));
  const f = raw.fixture;
  return {
    sport,
    competition: f.league?.name ?? null,
    match_id: String(f.id),
    kickoff: f.kickoff,
    home_team: { id: f.home.id, name: f.home.name },
    away_team: { id: f.away.id, name: f.away.name },
    data_source: raw.dataSource === 'demo' ? 'demo' : 'provider',
    home_history: hist(raw.homeHistory),
    away_history: hist(raw.awayHistory),
    h2h: hist(raw.h2h),
  };
}

// Same response shape as the engine, built from the in-process Poisson baseline.
export function baselineFallback(result, raw, reason) {
  const f = result.fixture;
  const base = {
    sport: 'football',
    competition: f.league?.name ?? null,
    match_id: String(f.id),
    home_team: f.home.name,
    away_team: f.away.name,
    data_source: raw.dataSource === 'demo' ? 'demo' : 'provider',
    generated_at: new Date().toISOString(),
    served_by: 'express_baseline',
  };
  if (!result.model) {
    return { ...base, status: 'unavailable', reason: 'Not enough recent matches for one of the teams (need at least 3 before kickoff).' };
  }
  const p = result.model.probs;
  return {
    ...base,
    status: 'ok',
    prediction: {
      home_win: p['1'], draw: p.X, away_win: p['2'], both_teams_to_score: p.BTTS_Y,
      over_1_5_goals: p['G_O1.5'], over_2_5_goals: p['G_O2.5'], over_3_5_goals: p['G_O3.5'],
      expected_home_goals: result.model.xg.home, expected_away_goals: result.model.xg.away,
      top_scorelines: result.model.topScores.slice(0, 5).map((s) => ({ score: s.score, probability: s.prob })),
    },
    confidence: {
      calibration_status: 'unvalidated',
      data_quality: { high: 'good', medium: 'fair', low: 'limited' }[result.confidence],
      sample_matches: { home: result.home.overall.played, away: result.away.overall.played, head_to_head: result.h2h.played },
    },
    model: { name: 'football_poisson_baseline', version: '0.1.0', kind: 'baseline', trained: false },
    explanation: [`Served by the built-in baseline because the prediction engine was unavailable (${reason}).`],
  };
}
