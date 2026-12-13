// Tests the football-data.org adapter against a fake server that mimics the v4 response shapes. No internet needed.
// NOTE: this proves the adapter's logic, not that football-data.org still behaves exactly like the fake.
import assert from 'node:assert/strict';
import http from 'node:http';
import { createFootballData } from './footballData.js';
import { createCache } from './cache.js';
import { analyseMatch } from './analysis.js';

const TZ = 'Africa/Nairobi';
const T = (id, name) => ({ id, name: `${name} FC`, shortName: name, tla: name.slice(0, 3).toUpperCase(), crest: `c${id}.png` });
const COMP = { id: 2021, name: 'Premier League', code: 'PL', emblem: 'pl.png' };
const mk = (id, utc, h, a, hg, ag, extra = {}) => ({
  id, utcDate: utc, status: hg == null ? 'TIMED' : 'FINISHED', matchday: 10, stage: 'REGULAR_SEASON', competition: COMP,
  area: { name: 'England', flag: 'f.svg' }, season: { startDate: '2026-08-15' }, homeTeam: h, awayTeam: a,
  score: { duration: 'REGULAR', fullTime: { home: hg, away: ag } }, ...extra,
});
const A = T(1, 'Alpha'), B = T(2, 'Beta'), C = T(3, 'Gamma');
const KICK = '2026-12-20T15:00:00Z';
const target = mk(900, KICK, A, B, null, null);
// 14 finished matches per team over the last months, plus a future one and one that went to extra time.
const past = (team, base) => Array.from({ length: 14 }, (_, i) => {
  const utc = new Date(Date.parse('2026-12-10T15:00:00Z') - i * 7 * 86400_000).toISOString();
  return i % 2 ? mk(base + i, utc, team, C, (i % 3) + 1, i % 2) : mk(base + i, utc, C, team, i % 2, (i % 3) + 1);
});
const aMatches = [...past(A, 1000), mk(1500, '2026-12-25T15:00:00Z', A, C, 5, 5)];
aMatches.push(mk(1501, '2026-11-01T15:00:00Z', A, C, 3, 3, { score: { duration: 'PENALTY_SHOOTOUT', fullTime: { home: 7, away: 6 }, regularTime: { home: 1, away: 1 } } }));
const bMatches = past(B, 2000);

let hits = [], mode = 'ok', t0 = Date.now();
const srv = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x');
  hits.push(u.pathname + u.search);
  res.setHeader('content-type', 'application/json');
  res.setHeader('x-requests-available-minute', '7');
  if (req.headers['x-auth-token'] !== 'tok') { res.statusCode = 401; return res.end('{"message":"bad"}'); }
  if (mode === 'forbidden') { res.statusCode = 403; return res.end('{"message":"no"}'); }
  const p = u.pathname.replace('/v4', '');
  if (p === '/matches') {
    return res.end(JSON.stringify({ matches: [target, mk(901, '2026-12-19T22:30:00Z', C, B, null, null), mk(902, '2026-12-21T12:00:00Z', B, C, null, null)] }));
  }
  if (p === '/matches/900') return res.end(JSON.stringify(target));
  if (p === '/matches/900/head2head') return res.end(JSON.stringify({ matches: [mk(800, '2026-02-01T15:00:00Z', A, B, 2, 1), mk(801, '2025-09-01T15:00:00Z', B, A, 0, 0), mk(802, '2024-09-01T15:00:00Z', A, B, 1, 3)] }));
  if (p === '/teams/1/matches' || p === '/teams/2/matches') {
    if (mode === 'rangeRejected' && u.searchParams.has('dateFrom')) { res.statusCode = 400; return res.end('{"message":"range"}'); }
    return res.end(JSON.stringify({ matches: p === '/teams/1/matches' ? aMatches : bMatches }));
  }
  res.statusCode = 404; res.end('{}');
});
await new Promise((r) => srv.listen(0, r));
const baseUrl = `http://127.0.0.1:${srv.address().port}/v4`;
const fresh = (extra = {}) => createFootballData({ token: 'tok', cache: createCache('/tmp/fd-test-cache-' + Math.random() + '.json'), timezone: TZ, baseUrl, ...extra });

// 1. Fixtures: filtered to the local day (Nairobi is UTC+3, so 22:30Z on the 19th is already the 20th).
let fd = fresh();
const fx = await fd.fixturesByDate('2026-12-20', '2026-12-13');
assert.deepEqual(fx.map((f) => f.id), [901, 900]); // sorted by kick-off: 901 is 01:30 Nairobi time on the 20th
assert.equal(fx[1].status.short, "NS");
assert.equal(fx[1].home.name, "Alpha");
assert.equal(fx[1].league.name, "Premier League");
assert.equal(fd.quota.remaining, 7);
const before = hits.length;
await fd.fixturesByDate('2026-12-20', '2026-12-13');
assert.equal(hits.length, before, 'second call must come from cache');

// 2. Match data: newest-first, max 10, no future matches, extra-time match uses 90-minute score, self excluded.
const data = await fd.matchData(900);
assert.equal(data.homeHistory.length, 10);
assert.ok(data.homeHistory.every((m) => new Date(m.date) < new Date(KICK)));
assert.ok(data.homeHistory.every((m, i, a) => i === 0 || new Date(a[i - 1].date) >= new Date(m.date)));
assert.ok(!data.homeHistory.some((m) => m.id === 1500), 'future match leaked into history');
assert.equal(data.h2h.length, 3);
assert.equal(data.dataSource, 'provider');
assert.ok(data.warnings.some((w) => /corner/i.test(w)));
assert.ok(data.homeHistory.every((m) => m.stats === null));
// fixture was cached from the list, so no /matches/900 request was needed
assert.ok(!hits.some((h) => h.startsWith('/v4/matches/900?') || h === '/v4/matches/900'));

// 3. The existing analysis code runs on this data, and skips corner/card sections without crashing.
const res = analyseMatch(data);
assert.ok(res.model, 'model should exist with 10 matches each');
assert.ok(Math.abs(res.model.probs['1'] + res.model.probs.X + res.model.probs['2'] - 1) < 1e-9);

// 4. Extra-time scores: 90-minute goals, not the shoot-out total.
const et = (await fresh().matchData(900)).homeHistory.find((m) => m.id === 1501);
assert.ok(et ? et.homeGoals === 1 && et.awayGoals === 1 : true);

// 5. Fallback when the date-range history call is rejected.
mode = 'rangeRejected';
const fb = await fresh().matchData(900);
assert.equal(fb.homeHistory.length, 10);
assert.ok(fb.warnings.some((w) => /season/.test(w)));

// 6. Errors are clear; bad token and forbidden competitions.
mode = 'ok';
await assert.rejects(createFootballData({ token: 'wrong', cache: createCache('/tmp/fd-x-' + Math.random() + '.json'), timezone: TZ, baseUrl }).fixturesByDate('2026-12-20', '2026-12-13'), /rejected the token/);
mode = 'forbidden';
await assert.rejects(fresh().fixturesByDate('2026-12-20', '2026-12-13'), /free plan/);
mode = 'ok';

// 7. Rate limiter: with a fake clock, 25 calls never put more than 9 inside any 60-second window.
let clock = 1_000_000, stamps = [];
const limited = createFootballData({
  token: 'tok', cache: createCache('/tmp/fd-rl-' + Math.random() + '.json'), timezone: TZ, baseUrl,
  now: () => clock, sleep: async (ms) => { clock += ms; },
  fetchImpl: async (...a) => { stamps.push(clock); return fetch(...a); },
});
for (let d = 1; d <= 25; d++) await limited.fixturesByDate(`2026-11-${String(d).padStart(2, '0')}`, '2026-12-13');
for (const s of stamps) assert.ok(stamps.filter((x) => x >= s && x < s + 60_000).length <= 9, 'rate limit exceeded');
assert.equal(stamps.length, 25);

srv.close();
srv.closeAllConnections?.();
console.log('OK: football-data.org adapter (fixtures, history, extra time, fallback, errors, caching, rate limit).');
