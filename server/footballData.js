// football-data.org (v4) client: free-tier friendly. Same interface as server/apiFootball.js
// (fixturesByDate, matchData, quota) so the rest of the app doesn't care which provider is active.
//
// Free plan facts this is built around (see docs/DATA_PROVIDERS.md): 10 requests per minute, a fixed set of major
// competitions, and NO corner/card statistics. Everything is cached and a sliding-window limiter keeps us under the cap.
import { ApiError } from './apiFootball.js';

const BASE = 'https://api.football-data.org/v4';
const DAY = 86400_000;
const STATUS = {
  SCHEDULED: ['NS', 'Not started'], TIMED: ['NS', 'Not started'], IN_PLAY: ['LIVE', 'In play'], PAUSED: ['HT', 'Half time'],
  EXTRA_TIME: ['ET', 'Extra time'], PENALTY_SHOOTOUT: ['P', 'Penalty shoot-out'], FINISHED: ['FT', 'Finished'],
  AWARDED: ['AWD', 'Awarded'], SUSPENDED: ['SUSP', 'Suspended'], POSTPONED: ['PST', 'Postponed'], CANCELLED: ['CANC', 'Cancelled'],
};
const defaultSleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ymd = (ms) => new Date(ms).toISOString().slice(0, 10);

export function createFootballData({
  token, cache, timezone, baseUrl = BASE, fetchImpl = fetch, requestsPerMinute = 9, now = Date.now, sleep = defaultSleep,
}) {
  const quota = { remaining: null, limit: 10, unit: 'minute', updated: null };
  const calls = [];
  let chain = Promise.resolve();

  // Sliding window: never more than `requestsPerMinute` calls in any 60 s, calls serialised.
  function throttled(fn) {
    const run = chain.then(async () => {
      for (;;) {
        const t = now();
        while (calls.length && t - calls[0] >= 60_000) calls.shift();
        if (calls.length < requestsPerMinute) break;
        await sleep(calls[0] + 60_000 - t + 50);
      }
      calls.push(now());
      return fn();
    });
    chain = run.catch(() => {});
    return run;
  }

  async function rawGet(path, params, retry = true) {
    const qs = new URLSearchParams(params).toString();
    let res;
    try {
      res = await fetchImpl(`${baseUrl}/${path}${qs ? `?${qs}` : ''}`, { headers: { 'X-Auth-Token': token } });
    } catch {
      throw new ApiError('Could not reach football-data.org.');
    }
    const rem = res.headers.get('x-requests-available-minute');
    if (rem != null) {
      quota.remaining = Number(rem);
      quota.updated = new Date().toISOString();
    }
    if (res.status === 429 && retry) {
      await sleep(Math.min(Number(res.headers.get('x-requestcounter-reset')) || 30, 60) * 1000);
      return rawGet(path, params, false);
    }
    let body = null;
    try {
      body = await res.json();
    } catch {
      /* handled below */
    }
    if (res.status === 401 || res.status === 403) {
      throw new ApiError(
        res.status === 401
          ? 'football-data.org rejected the token. Check FOOTBALL_DATA_TOKEN.'
          : 'football-data.org says this competition or feature is not included in the free plan.',
        res.status === 401 ? 401 : 502
      );
    }
    if (res.status === 404) throw new ApiError('Match not found.', 404);
    if (res.status === 429) throw new ApiError('football-data.org rate limit reached. Try again in a minute.', 429);
    if (!res.ok || body == null) throw new ApiError(body?.message || `football-data.org request failed (HTTP ${res.status}).`, res.status === 400 ? 400 : 502);
    return body;
  }

  async function get(path, params, ttlSec) {
    const ck = `fd:${path}?${new URLSearchParams(params).toString()}`;
    const hit = cache.get(ck);
    if (hit) return hit.v;
    const data = await throttled(() => rawGet(path, params));
    if (ttlSec) cache.set(ck, data, ttlSec);
    return data;
  }

  // ---------- normalisers (same shapes as apiFootball.js) ----------
  const normFixture = (m) => {
    const [short, long] = STATUS[m.status] ?? [m.status, m.status];
    return {
      id: m.id,
      kickoff: m.utcDate,
      status: { short, long, elapsed: null },
      referee: m.referees?.[0]?.name ?? null,
      venue: m.venue ?? null,
      league: {
        id: m.competition?.id, name: m.competition?.name, country: m.area?.name ?? null, logo: m.competition?.emblem ?? null,
        flag: m.area?.flag ?? null, season: m.season?.startDate ? Number(m.season.startDate.slice(0, 4)) : null,
        round: m.matchday ? `Matchday ${m.matchday}` : m.stage ?? null,
      },
      home: { id: m.homeTeam.id, name: m.homeTeam.shortName || m.homeTeam.name, fullName: m.homeTeam.name, logo: m.homeTeam.crest ?? null },
      away: { id: m.awayTeam.id, name: m.awayTeam.shortName || m.awayTeam.name, fullName: m.awayTeam.name, logo: m.awayTeam.crest ?? null },
      goals: { home: m.score?.fullTime?.home ?? null, away: m.score?.fullTime?.away ?? null },
    };
  };

  // For history we want 90-minute goals: if a match went to extra time or penalties, use the regular-time score.
  const regularGoals = (m) => {
    const s = m.score ?? {};
    const g = s.duration && s.duration !== 'REGULAR' && s.regularTime ? s.regularTime : s.fullTime;
    return { home: g?.home ?? null, away: g?.away ?? null };
  };
  const normMatch = (m) => {
    const g = regularGoals(m);
    return {
      id: m.id, date: m.utcDate, league: m.competition?.name ?? '', homeId: m.homeTeam.id, awayId: m.awayTeam.id,
      homeName: m.homeTeam.shortName || m.homeTeam.name, awayName: m.awayTeam.shortName || m.awayTeam.name,
      homeGoals: g.home, awayGoals: g.away, stats: null,
    };
  };
  const usable = (m, beforeMs, selfId) =>
    m.status === 'FINISHED' && m.id !== selfId && new Date(m.utcDate).getTime() < beforeMs && regularGoals(m).home != null && regularGoals(m).away != null;

  const localDate = (iso) => new Date(iso).toLocaleDateString('en-CA', { timeZone: timezone });

  async function teamLast(team, fixture, warnings) {
    const kick = new Date(fixture.kickoff).getTime();
    let list;
    try {
      list = (await get(`teams/${team.id}/matches`, { status: 'FINISHED', dateFrom: ymd(kick - 400 * DAY), dateTo: ymd(kick) }, 6 * 3600)).matches;
    } catch (e) {
      if (e.status !== 400) throw e;
      warnings.push(`Date-range history rejected for ${team.name}; used the season instead.`);
      list = (await get(`teams/${team.id}/matches`, { status: 'FINISHED', season: fixture.league.season }, 6 * 3600)).matches;
    }
    return (list ?? []).filter((m) => usable(m, kick, fixture.id)).sort((a, b) => new Date(b.utcDate) - new Date(a.utcDate)).slice(0, 10);
  }

  return {
    provider: 'football-data.org',
    quota,

    async fixturesByDate(date, today) {
      const ttl = date === today ? 300 : date > today ? 3600 : 6 * 3600;
      const base = new Date(`${date}T12:00:00Z`).getTime();
      // Ask for a day either side, then keep matches whose kick-off falls on `date` in the configured time zone.
      const body = await get('matches', { dateFrom: ymd(base - DAY), dateTo: ymd(base + DAY) }, ttl);
      const out = (body.matches ?? []).filter((m) => localDate(m.utcDate) === date).map(normFixture);
      for (const f of out) cache.set(`fd:fixture:${f.id}`, f, ttl);
      return out.sort((a, b) => new Date(a.kickoff) - new Date(b.kickoff));
    },

    async matchData(id) {
      const warnings = ['Corner and card statistics are not available from football-data.org, so those sections are skipped.'];
      let fixture = cache.get(`fd:fixture:${id}`)?.v;
      if (!fixture) {
        const body = await get(`matches/${id}`, {}, 600);
        fixture = normFixture(body.match ?? body);
      }
      const homeRaw = await teamLast(fixture.home, fixture, warnings);
      const awayRaw = await teamLast(fixture.away, fixture, warnings);
      let h2hRaw = [];
      try {
        const kick = new Date(fixture.kickoff).getTime();
        const body = await get(`matches/${id}/head2head`, { limit: 10 }, 12 * 3600);
        h2hRaw = (body.matches ?? []).filter((m) => usable(m, kick, fixture.id));
      } catch (e) {
        warnings.push(`Head-to-head unavailable: ${e.message}`);
      }
      return {
        fixture, homeHistory: homeRaw.map(normMatch), awayHistory: awayRaw.map(normMatch), h2h: h2hRaw.map(normMatch),
        warnings, dataSource: 'provider', provider: 'football-data.org',
      };
    },
  };
}
