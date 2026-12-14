// Checks the JavaScript model against the Python reference (golden file) and the "never guess" rules.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { loadModel, predictFromHistories, trainedPrediction, normaliseName, resolveTeam, DEFAULT_ARTIFACT } from './footballModel.js';

const model = loadModel();
assert.ok(model, 'artifact must load');
const golden = JSON.parse(fs.readFileSync(DEFAULT_ARTIFACT.replace('.json', '.golden.json'), 'utf8'));
assert.equal(golden.model_version, model.version, 'golden file belongs to a different model version: regenerate it');

// 1. Parity with Python on every scenario
let ok = 0, refused = 0;
const close = (a, b, what) => assert.ok(Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(b)), `${what}: ${a} vs ${b}`);
for (const [i, s] of golden.scenarios.entries()) {
  const got = predictFromHistories(model, s.input);
  const want = s.expected;
  assert.equal(got.status, want.status, `scenario ${i} status`);
  if (want.status !== 'ok') { assert.equal(got.code, want.code, `scenario ${i} code`); refused++; continue; }
  want.probs.forEach((p, k) => close(got.probs[k], p, `scenario ${i} prob ${k}`));
  for (const [k, v] of Object.entries(want.features)) close(got.features[k], v, `scenario ${i} feature ${k}`);
  assert.deepEqual(got.factors.map((f) => f.feature), want.factors.map((f) => f.feature), `scenario ${i} factors`);
  assert.equal(got.nHome, want.n_home);
  assert.equal(got.nAway, want.n_away);
  ok++;
}
assert.ok(ok >= 20 && refused >= 5, `golden coverage too thin (${ok} ok, ${refused} refused)`);

// 2. Probabilities are valid
const first = golden.scenarios.find((s) => s.expected.status === 'ok');
const p = predictFromHistories(model, first.input).probs;
assert.ok(Math.abs(p.reduce((a, b) => a + b, 0) - 1) < 1e-12 && p.every((x) => x > 0 && x < 1));

// 3. Names: provider spellings resolve, unknown or ambiguous names refuse
assert.equal(normaliseName("Nott'm Forest"), 'nott m forest');
for (const [name, slug] of [['Manchester United FC', 'man-united'], ['Man United', 'man-united'], ['Nottingham', 'nott-m-forest'], ['Brighton & Hove Albion FC', 'brighton'],
  ['Brighton Hove', 'brighton'], ['AFC Bournemouth', 'bournemouth'], ['Tottenham Hotspur FC', 'tottenham'], ['Wolverhampton Wanderers FC', 'wolves']]) {
  assert.equal(resolveTeam(model, { name }), slug, name);
}
assert.equal(resolveTeam(model, { name: 'Real Madrid CF' }), null);
assert.equal(resolveTeam(model, { name: 'Arsenal', fullName: 'Chelsea FC' }), null, 'conflicting names must refuse');

// 4. End-to-end on provider-shaped data: PL fixture works; other competitions, unknown teams and thin history do not
const ko = '2026-12-20T15:00:00Z';
const mk = (id, daysAgo, h, a, hg, ag, league = 'Premier League') => ({ id, date: new Date(Date.parse(ko) - daysAgo * 86400_000).toISOString(), league, homeId: h, awayId: a, homeGoals: hg, awayGoals: ag });
const hist = (team, base, league = 'Premier League') => Array.from({ length: 12 }, (_, i) => (i % 2 ? mk(base + i, 7 * (i + 1), team, 900 + i, (i % 3) + 1, i % 2, league) : mk(base + i, 7 * (i + 1), 900 + i, team, i % 2, (i % 3) + 1, league)));
const fixture = (leagueId = 2021, home = { id: 57, name: 'Arsenal', fullName: 'Arsenal FC' }, away = { id: 61, name: 'Chelsea', fullName: 'Chelsea FC' }) =>
  ({ id: 777, kickoff: ko, status: { short: 'NS' }, league: { id: leagueId, name: 'Premier League' }, home, away });
const raw = { fixture: fixture(), homeHistory: hist(57, 100), awayHistory: hist(61, 200), h2h: [] };
const ok1 = trainedPrediction(raw, model);
assert.equal(ok1.status, 'ok');
assert.equal(ok1.model.kind, 'trained');
assert.ok(Math.abs(ok1.probs.home + ok1.probs.draw + ok1.probs.away - 1) < 1e-12);
assert.equal(trainedPrediction({ ...raw, fixture: fixture(2014) }, model).code, 'wrong_competition');
assert.equal(trainedPrediction({ ...raw, fixture: fixture(2021, { id: 1, name: 'Real Madrid' }) }, model).code, 'unknown_team');
assert.equal(trainedPrediction({ ...raw, homeHistory: hist(57, 100, 'Champions League') }, model).code, 'not_enough_history'); // other competitions are ignored
assert.equal(trainedPrediction({ ...raw, homeHistory: [] }, model).code, 'not_enough_history');
assert.equal(trainedPrediction(raw, null).code, 'no_model');
// a future result (after kickoff) must not change the answer
const leaky = { ...raw, homeHistory: [...raw.homeHistory, mk(5000, -3, 57, 61, 9, 0)] };
assert.deepEqual(trainedPrediction(leaky, model).probs, ok1.probs);

// 5. A missing artifact means "no model", not a crash
assert.equal(loadModel('/nonexistent/model.json'), null);

console.log(`OK: football model (${ok} golden scenarios match Python to 1e-9, ${refused} correctly refused; names, competitions, leakage, missing model).`);
