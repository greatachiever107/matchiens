import { useEffect, useState } from 'react';
import { api } from './api.js';
import Icon from './Icon.jsx';

const pct = (x) => `${(x * 100).toFixed(1)}%`;
const num = (x) => x.toFixed(3);

function Evaluation({ e }) {
  return (
    <dl className="metrics">
      <dt>Matches tested</dt><dd>{e.n_test.toLocaleString()}</dd>
      <dt>Accuracy</dt><dd>{pct(e.accuracy)}</dd>
      <dt>Log loss (lower is better)</dt><dd>{num(e.log_loss)}</dd>
      <dt>Poisson baseline log loss</dt><dd>{num(e.poisson_baseline_log_loss)}</dd>
      <dt>Brier score (lower is better)</dt><dd>{num(e.brier)}</dd>
      <dt>Calibration error</dt><dd>{pct(e.ece)}</dd>
    </dl>
  );
}

export default function PerformancePage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.modelPerformance().then(setData).catch((e) => setError(e.message));
  }, []);

  return (
    <div className="page">
      <section className="intro">
        <h1>Model performance</h1>
        <p className="lede">
          How well each model has predicted matches it had not seen: accuracy, log loss, Brier score and
          calibration, measured on chronological backtests.
        </p>
      </section>
      {error && <div className="callout error"><strong>Couldn’t load model performance.</strong> {error}</div>}
      {!data && !error && <p className="loading">Loading model performance…</p>}
      {data && (
        <>
          <div className="callout info">
            <Icon name="info" size={18} />
            <span>{data.note}</span>
          </div>
          <div className="sport-grid">
            {data.models.map((m) => (
              <article key={m.name} className="panel">
                <h2 className="cap">{m.sport}</h2>
                <p className="muted small">{m.competition ? `${m.competition}: match result` : m.name}</p>
                <p><span className={m.trained ? 'badge ok' : 'badge idle'}>{m.trained ? 'Trained' : 'Not trained'}</span></p>
                {m.evaluation?.n_test ? <Evaluation e={m.evaluation} /> : <p className="muted small">No evaluation record yet.</p>}
                {m.historyThrough && <p className="muted small">Match history up to {m.historyThrough}.</p>}
              </article>
            ))}
          </div>
          <p className="muted small">
            Prediction engine: {data.engine.connected ? 'connected' : `not connected. ${data.engine.reason}`}
          </p>
        </>
      )}
    </div>
  );
}
