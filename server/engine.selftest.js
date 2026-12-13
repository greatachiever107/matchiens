// Tests the engine client against a throwaway local HTTP server: `node server/engine.selftest.js`
import assert from 'node:assert/strict';
import http from 'node:http';
import { createEngineClient, EngineError, toEngineRequest, baselineFallback } from './engine.js';
import { analyseMatch } from './analysis.js';
import { demo } from './demo.js';

const seen = [];
let delayHealth = false;
const srv = http.createServer((req, res) => {
  let b = '';
  req.on('data', (c) => (b += c));
  req.on('end', () => {
    seen.push({ url: req.url, key: req.headers['x-engine-key'], body: b });
    if (req.url === '/health' && delayHealth) return setTimeout(() => res.end('{}'), 600);
    if (req.url === '/predict' && req.headers['x-engine-key'] !== 'secret') { res.statusCode = 401; return res.end('{"detail":"no"}'); }
    res.setHeader('content-type', 'application/json');
    res.end(JSON.stringify({ status: 'ok' }));
  });
});
await new Promise((r) => srv.listen(0, r));
const url = `http://127.0.0.1:${srv.address().port}`;

assert.equal((await createEngineClient({ url, key: 'secret' }).predict({ a: 1 })).status, 'ok');
assert.equal(seen[0].key, 'secret');

await assert.rejects(createEngineClient({ url, key: 'wrong' }).predict({}), (e) => e instanceof EngineError && e.code === 'rejected');
await assert.rejects(createEngineClient({}).health(), (e) => e.code === 'disabled');
await assert.rejects(createEngineClient({ url: 'http://127.0.0.1:1', timeoutMs: 500 }).health(), (e) => ['unreachable', 'timeout'].includes(e.code));
delayHealth = true;
await assert.rejects(createEngineClient({ url, timeoutMs: 100 }).health(), (e) => e.code === 'timeout');
delayHealth = false;

// Request mapping + fallback shape on a demo match
const fx = demo.fixturesByDate(new Date().toISOString().slice(0, 10))[0];
const raw = demo.matchData(fx.id);
const req = toEngineRequest(raw);
assert.equal(req.data_source, 'demo');
assert.ok(req.home_history.length === 10 && req.home_history[0].home_goals != null);
const fb = baselineFallback(analyseMatch(raw), raw, 'timeout');
assert.equal(fb.status, 'ok');
assert.ok(Math.abs(fb.prediction.home_win + fb.prediction.draw + fb.prediction.away_win - 1) < 1e-9);
assert.equal(fb.model.trained, false);
srv.close();
srv.closeAllConnections?.();
console.log('OK: engine client (auth header, errors, timeout, request mapping, fallback).');
