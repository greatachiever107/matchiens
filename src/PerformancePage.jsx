import { useEffect, useState } from 'react';
import { api } from './api.js';
import Icon from './Icon.jsx';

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
          calibration, measured on chronological backtests and on live predictions stored before kickoff.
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
              <article key={m.sport} className="panel">
                <h2 className="cap">{m.sport}</h2>
                <p className="muted small">{m.name}</p>
                <p><span className="badge idle">{m.trained ? 'Trained' : 'Not trained'}</span></p>
                <p className="muted small">{m.evaluation ? '' : 'No evaluation record yet.'}</p>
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
