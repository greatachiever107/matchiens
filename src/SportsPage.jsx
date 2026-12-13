import { useEffect, useState } from 'react';
import { api } from './api.js';
import Icon from './Icon.jsx';

const STATUS = {
  active: { label: 'Live data', cls: 'ok' },
  demo: { label: 'Demo data only', cls: 'warn' },
  awaiting_provider: { label: 'Awaiting data provider', cls: 'idle' },
};
const MODEL = {
  baseline: 'Statistical baseline (not ML-trained)',
  trained: 'Trained model',
  none: 'No model',
};

export default function SportsPage() {
  const [sports, setSports] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.sports().then((r) => setSports(r.sports)).catch((e) => setError(e.message));
  }, []);

  return (
    <div className="page">
      <section className="intro">
        <h1>Sports</h1>
        <p className="lede">
          A sport only produces predictions once a verified data source and a model for that sport are in place.
          Sports still waiting on a provider show no predictions, and no numbers are made up in their place.
        </p>
      </section>
      {error && <div className="callout error"><strong>Couldn’t load sports.</strong> {error}</div>}
      {!sports && !error && <p className="loading">Loading sports…</p>}
      <div className="sport-grid">
        {sports?.map((s) => {
          const st = STATUS[s.dataStatus] ?? STATUS.awaiting_provider;
          return (
            <article key={s.id} className="panel sport-card">
              <div className="sport-head">
                <Icon name={s.icon} size={24} />
                <h2>{s.name}</h2>
              </div>
              <p><span className={`badge ${st.cls}`}>{st.label}</span></p>
              <p className="muted small">{s.provider ? `Provider: ${s.provider}. ` : ''}{MODEL[s.modelStatus]}</p>
              {s.note && <p className="muted small">{s.note}</p>}
              <ul className="chips" aria-label={`${s.name} formats`}>
                {s.formats.map((f) => (
                  <li key={f.id} className={f.dataStatus === 'active' ? 'chip on' : 'chip'}>{f.name}</li>
                ))}
              </ul>
            </article>
          );
        })}
      </div>
    </div>
  );
}
