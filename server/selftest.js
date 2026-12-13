// Quick checks of the model and the demo pipeline: `npm test`
import assert from 'node:assert/strict';
import { analyseMatch, poissonOver, scoreMatrix } from './analysis.js';
import { demo } from './demo.js';

// Poisson sanity
assert.ok(Math.abs(poissonOver(2.5, 2.5) - 0.4562) < 0.001, 'P(X>2.5 | 2.5) ≈ 0.456');
const m = scoreMatrix(1.4, 1.1, 10);
const total = m.flat().reduce((a, b) => a + b, 0);
assert.ok(total > 0.999, 'score matrix sums to ~1');

// Full demo pipeline
const date = new Date().toISOString().slice(0, 10);
const fixtures = demo.fixturesByDate(date);
assert.ok(fixtures.length > 0, 'demo fixtures exist');
for (const f of fixtures) {
  const r = analyseMatch(demo.matchData(f.id));
  assert.ok(r.model, 'model built');
  const { home, draw, away } = r.model.result;
  assert.ok(Math.abs(home + draw + away - 1) < 1e-9, '1X2 sums to 1');
  assert.ok(Math.abs(r.model.probs['G_O2.5'] + r.model.probs['G_U2.5'] - 1) < 1e-9, 'O/U complement');
  assert.ok(r.model.corners && r.model.cards, 'corners and cards modelled');
  assert.equal(r.home.games.length, 10);
}
console.log(`OK: ${fixtures.length} demo matches analysed.`);
