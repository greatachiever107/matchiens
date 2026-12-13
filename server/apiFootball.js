// API-Football (api-sports.io) client: throttling, caching, and normalising responses.
const BASE = 'https://v3.football.api-sports.io';
const FINISHED = new Set(['FT', 'AET', 'PEN']);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export class ApiError extends Error {
  constructor(message, status = 502) {
    super(message);
    this.status = status;
  }
}

export function createApiFootball({ key, cache, timezone, minGapMs = 1200 }) {
  const quota = { remaining: null, limit: null, updated: null };
  let chain = Promise.resolve();
  let lastCall = 0;

  // Serialise calls and keep a minimum gap between them.
  function throttled(fn) {
    const run = chain.then(async () => {
      const wait = lastCall + minGapMs - Date.now();
      if (wait > 0) await sleep(wait);
      lastCall = Date.now();
      return fn();
    });
    chain = run.catch(() => {});
    return run;
  }

  async function rawGet(path, params, retry = true) {
    const qs = new URLSearchParams(params).toString();
    const res = await fetch(`${BASE}/${path}?${qs}`, { headers: { 'x-apisports-key': key } });
    const rem = res.headers.get('x-ratelimit-requests-remaining');
    const lim = res.headers.get('x-ratelimit-requests-limit');
    if (rem != null) {
      quota.remaining = Number(rem);
      quota.limit = Number(lim);
      quota.updated = new Date().toISOString();
    }
    let body;
    try {
      body = await res.json();
    } catch {
      throw new ApiError(`API-Football returned an unreadable response (HTTP ${res.status}).`);
    }
    const errs = body.errors && !Array.isArray(body.errors) ? body.errors : {};
    if (errs.rateLimit && retry) {
      await sleep(7000);
      return rawGet(path, params, false);
    }
    const msgs = Object.values(errs).filter(Boolean);
    if (msgs.length) throw new ApiError(msgs.join(' '), errs.token ? 401 : 502);
    if (!res.ok) throw new ApiError(`API-Football request failed (HTTP ${res.status}).`);
    return body.response ?? [];
  }

  async function get(path, params, ttlSec) {
    const ck = `${path}?${new URLSearchParams(params).toString()}`;
    const hit = cache.get(ck);
    if (hit) return hit.v;
    const data = await throttled(() => rawGet(path, params));
    if (ttlSec) cache.set(ck, data, ttlSec);
    return data;
  }

  // ---------- normalisers ----------
  const normFixture = (f) => ({
    id: f.fixture.id,
    kickoff: f.fixture.date,
    status: { short: f.fixture.status.short, long: f.fixture.status.long, elapsed: f.fixture.status.elapsed },
    referee: f.fixture.referee,
    venue: f.fixture.venue?.name ?? null,
    league: {
      id: f.league.id,
      name: f.league.name,
      country: f.league.country,
      logo: f.league.logo,
      flag: f.league.flag,
      season: f.league.season,
      round: f.league.round,
    },
    home: { id: f.teams.home.id, name: f.teams.home.name, logo: f.teams.home.logo },
    away: { id: f.teams.away.id, name: f.teams.away.name, logo: f.teams.away.logo },
    goals: { home: f.goals.home, away: f.goals.away },
  });

  const normMatch = (f, statsMap) => ({
    id: f.fixture.id,
    date: f.fixture.date,
    league: f.league.name,
    homeId: f.teams.home.id,
    awayId: f.teams.away.id,
    homeName: f.teams.home.name,
    awayName: f.teams.away.name,
    homeGoals: f.goals.home,
    awayGoals: f.goals.away,
    stats: statsMap.get(f.fixture.id) ?? null,
  });

  function extractStats(f) {
    if (!Array.isArray(f.statistics) || f.statistics.length < 2) return null;
    const out = {};
    for (const t of f.statistics) {
      const find = (type) => {
        const s = t.statistics?.find((x) => x.type === type);
        if (!s) return null;
        return s.value == null ? 0 : Number(s.value) || 0; // API uses null for zero
      };
      const corners = find('Corner Kicks');
      const yellow = find('Yellow Cards');
      if (corners == null && yellow == null) return null;
      out[t.team.id] = { corners, yellow, red: find('Red Cards') };
    }
    return out;
  }

  const isFinished = (f) => FINISHED.has(f.fixture.status.short);

  // Last 10 finished matches for a team. Falls back to a season query if `last` is refused.
  async function teamLast(teamId, season, warnings) {
    try {
      const r = await get('fixtures', { team: teamId, last: 10 }, 6 * 3600);
      return r.filter(isFinished);
    } catch (e) {
      if (!(e instanceof ApiError) || /request|limit/i.test(e.message)) throw e;
      try {
        const r = await get('fixtures', { team: teamId, season }, 6 * 3600);
        return r
          .filter(isFinished)
          .sort((a, b) => new Date(b.fixture.date) - new Date(a.fixture.date))
          .slice(0, 10);
      } catch (e2) {
        warnings.push(`Recent matches unavailable for one team: ${e2.message}`);
        return [];
      }
    }
  }

  // Corner/card stats per finished fixture, fetched 20 at a time and cached forever.
  async function statsFor(ids) {
    const map = new Map();
    const missing = [];
    for (const id of ids) {
      const hit = cache.get(`stat:${id}`);
      if (hit) map.set(id, hit.v);
      else missing.push(id);
    }
    for (let i = 0; i < missing.length; i += 20) {
      const chunk = missing.slice(i, i + 20);
      const resp = await get('fixtures', { ids: chunk.join('-') }, 0);
      for (const f of resp) {
        const s = extractStats(f);
        map.set(f.fixture.id, s);
        cache.set(`stat:${f.fixture.id}`, s, isFinished(f) ? Infinity : 3600);
      }
    }
    return map;
  }

  return {
    quota,

    async fixturesByDate(date, today) {
      const ttl = date === today ? 600 : date > today ? 3600 : 6 * 3600;
      const r = await get('fixtures', { date, timezone }, ttl);
      return r.map(normFixture).sort((a, b) => new Date(a.kickoff) - new Date(b.kickoff));
    },

    async matchData(id) {
      const warnings = [];
      const [fx] = await get('fixtures', { id, timezone }, 600);
      if (!fx) throw new ApiError('Match not found.', 404);
      const fixture = normFixture(fx);
      const h = fixture.home.id;
      const a = fixture.away.id;

      const homeRaw = await teamLast(h, fixture.league.season, warnings);
      const awayRaw = await teamLast(a, fixture.league.season, warnings);
      let h2hRaw = [];
      try {
        h2hRaw = (await get('fixtures/headtohead', { h2h: `${h}-${a}`, last: 10 }, 12 * 3600)).filter(isFinished);
      } catch (e) {
        warnings.push(`Head-to-head unavailable: ${e.message}`);
      }

      const ids = [...new Set([...homeRaw, ...awayRaw, ...h2hRaw].map((f) => f.fixture.id))].filter(
        (x) => x !== fixture.id
      );
      let statsMap = new Map();
      try {
        statsMap = await statsFor(ids);
      } catch (e) {
        warnings.push(`Corner and card stats unavailable: ${e.message}`);
      }

      return {
        fixture,
        homeHistory: homeRaw.map((f) => normMatch(f, statsMap)),
        awayHistory: awayRaw.map((f) => normMatch(f, statsMap)),
        h2h: h2hRaw.map((f) => normMatch(f, statsMap)),
        warnings,
      };
    },
  };
}
