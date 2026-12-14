import { useEffect, useMemo, useState } from 'react';
import { api } from './api.js';
import { pct, num, shortDate, longDate, time, LIVE, FINISHED } from './format.js';

const TABS = [
  ['overview', 'Overview'],
  ['markets', 'Probabilities'],
  ['h2h', 'Head to head'],
  ['form', 'Form'],
  ['cc', 'Corners and cards'],
];

export default function MatchView({ id }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [tab, setTab] = useState('overview');

  useEffect(() => {
    let alive = true;
    setData(null);
    setError(null);
    setTab('overview');
    api
      .match(id)
      .then((d) => alive && setData(d))
      .catch((e) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, [id]);

  if (error)
    return (
      <div className="page">
        <a href="#/" className="back">Back to fixtures</a>
        <div className="callout error">
          <strong>Couldn’t analyse this match.</strong> {error}
        </div>
      </div>
    );

  if (!data)
    return (
      <div className="page">
        <a href="#/" className="back">Back to fixtures</a>
        <p className="loading">Pulling form, head-to-head and match stats. The first look at a match can take up to 20 seconds.</p>
      </div>
    );

  const { fixture: f, model } = data;

  return (
    <div className="page">
      <a href={`#/?date=${f.kickoff.slice(0, 10)}`} className="back">Back to fixtures</a>
      <Scoreboard data={data} />

      <div className="tabs" role="tablist" aria-label="Match analysis">
        {TABS.map(([k, label]) => (
          <button
            key={k}
            role="tab"
            type="button"
            aria-selected={tab === k}
            className={tab === k ? 'tab active' : 'tab'}
            onClick={() => setTab(k)}
          >
            {label}
          </button>
        ))}
      </div>

      {data.warnings.length > 0 && (
        <ul className="warnings">
          {data.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}

      <div role="tabpanel">
        {tab === 'overview' && <Overview data={data} />}
        {tab === 'markets' && (model ? <Markets data={data} /> : <NoModel />)}
        {tab === 'h2h' && <H2H data={data} />}
        {tab === 'form' && <Form data={data} />}
        {tab === 'cc' && <CornersCards data={data} />}
      </div>
    </div>
  );
}

function NoModel() {
  return <p className="note">There isn’t enough recent match data for both teams to price markets.</p>;
}

function Crest({ team }) {
  if (team.logo) return <img className="crest" src={team.logo} alt="" />;
  const initials = team.name.split(/\s+/).map((w) => w[0]).join('').slice(0, 3);
  return <span className="crest crest-fallback" aria-hidden="true">{initials}</span>;
}

function Scoreboard({ data }) {
  const { fixture: f, model, confidence } = data;
  const s = f.status.short;
  const showScore = f.goals.home != null;
  return (
    <section className="board">
      <p className="board-league">
        {f.league.name}
        <span className="muted"> {f.league.country}{f.league.round ? `, ${f.league.round}` : ''}</span>
      </p>
      <div className="board-teams">
        <div className="board-team">
          <Crest team={f.home} />
          <span className="board-name">{f.home.name}</span>
          <FormStrip form={data.home.form} />
        </div>
        <div className="board-mid">
          {showScore ? (
            <span className="board-score">{f.goals.home}–{f.goals.away}</span>
          ) : (
            <span className="board-time">{time(f.kickoff)}</span>
          )}
          <span className="board-status">
            {LIVE.has(s) ? (f.status.elapsed != null ? `Live ${f.status.elapsed}'` : 'Live') : FINISHED.has(s) ? 'Full time' : longDate(f.kickoff)}
          </span>
        </div>
        <div className="board-team">
          <Crest team={f.away} />
          <span className="board-name">{f.away.name}</span>
          <FormStrip form={data.away.form} />
        </div>
      </div>
      {(model || data.trained?.status === 'ok') && <ResultBar model={model} trained={data.trained} f={f} />}
      <p className="board-foot">
        {f.venue && <span>{f.venue}</span>}
        {f.referee && <span>Referee {f.referee}</span>}
        <span className={`conf conf-${confidence}`}>
          {confidence === 'high' ? 'Solid sample' : confidence === 'medium' ? 'Moderate sample' : 'Thin sample'}
        </span>
      </p>
    </section>
  );
}

function FormStrip({ form }) {
  if (!form?.length) return <span className="muted small">No recent games</span>;
  return (
    <span className="form" aria-label={`Last ${form.length}, most recent first: ${form.join(' ')}`}>
      {form.map((r, i) => (
        <span key={i} className={`fr fr-${r}`}>{r}</span>
      ))}
    </span>
  );
}

function ResultBar({ model, trained, f }) {
  const useTrained = trained?.status === 'ok';
  const { home, draw, away } = useTrained ? trained.probs : model.result;
  return (
    <div className="result">
      <div className="result-bar" role="img" aria-label={`${f.home.name} ${pct(home)}, draw ${pct(draw)}, ${f.away.name} ${pct(away)}`}>
        <span className="seg-h" style={{ flexGrow: home }} />
        <span className="seg-d" style={{ flexGrow: draw }} />
        <span className="seg-a" style={{ flexGrow: away }} />
      </div>
      <div className="result-labels">
        <span><b>{pct(home)}</b> home win</span>
        <span><b>{pct(draw)}</b> draw</span>
        <span><b>{pct(away)}</b> away win</span>
      </div>
      <ModelNote trained={trained} />
    </div>
  );
}

// Says plainly which model produced the headline numbers, and what is known about how good it is.
function ModelNote({ trained }) {
  if (trained?.status === 'ok') {
    const m = trained.model;
    return (
      <p className="model-note">
        <b>Trained model v{m.version}</b> (logistic regression on past Premier League matches). On {m.evaluation.nTest.toLocaleString()} past
        matches it had not seen, its log loss was {m.evaluation.logLoss.toFixed(3)} against {m.evaluation.baselineLogLoss.toFixed(3)} for the simple
        goals model (lower is better). Team ratings as of {m.ratingsAsOf}. A statistical estimate, not a guarantee. The goal-based figures below (expected goals, both teams to score, over/under) still come from the simple goals model.
        {trained.factors?.length > 0 && (
          <span className="model-factors"> Main drivers: {trained.factors.map((x) => `${x.label.toLowerCase()} (${x.favours})`).join('; ')}.</span>
        )}
      </p>
    );
  }
  return (
    <p className="model-note muted">
      Simple goals model (Poisson baseline), not a trained model and not yet validated.
      {trained?.reason ? ` ${trained.reason}` : ''} The headline numbers are a statistical estimate, not a guarantee.
    </p>
  );
}

function Tile({ label, value, sub }) {
  return (
    <div className="tile">
      <span className="tile-value">{value}</span>
      <span className="tile-label">{label}</span>
      {sub && <span className="tile-sub">{sub}</span>}
    </div>
  );
}

function Overview({ data }) {
  const { model, h2h, fixture: f } = data;
  if (!model) return <NoModel />;
  const p = model.probs;
  return (
    <div className="stack">
      <div className="tiles">
        <Tile label="Expected goals" value={`${num(model.xg.home, 1)} – ${num(model.xg.away, 1)}`} sub={`${f.home.name} v ${f.away.name}`} />
        <Tile label="Both teams score" value={pct(p.BTTS_Y)} sub={`H2H ${pct(h2h.btts)}`} />
        <Tile label="Over 2.5 goals" value={pct(p['G_O2.5'])} sub={`Over 1.5: ${pct(p['G_O1.5'])}`} />
        <Tile label="Corners expected" value={model.corners ? num(model.corners.total, 1) : '–'} sub={model.corners ? `Over 9.5: ${pct(p['C_O9.5'])}` : 'No corner stats'} />
        <Tile label="Yellow cards expected" value={model.cards ? num(model.cards.total, 1) : '–'} sub={model.cards ? `Over 3.5: ${pct(p['Y_O3.5'])}` : 'No card stats'} />
      </div>

      <section className="panel">
        <h3>Most likely scores</h3>
        <ol className="scores">
          {model.topScores.map((s) => (
            <li key={s.score}>
              <span className="sc">{s.score.replace('-', '–')}</span>
              <span className="muted">{pct(s.prob)}</span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

function Markets({ data }) {
  const { model } = data;
  const [showAll, setShowAll] = useState(false);
  const keys = showAll ? Object.keys(model.probs) : model.display;

  const groups = new Map();
  for (const k of keys) {
    const c = model.catalog[k];
    if (!c) continue;
    if (!groups.has(c.group)) groups.set(c.group, []);
    groups.get(c.group).push(k);
  }

  return (
    <div className="stack">
      <p className="muted">
        Probabilities come from the Poisson baseline model: expected goals for each side, turned into a score grid.
        They are statistical estimates from recent matches and do not account for team news.
      </p>
      {[...groups.entries()].map(([group, ks]) => (
        <section key={group} className="panel">
          <h3>{group}</h3>
          <div className="table-wrap">
            <table className="mkt">
              <thead>
                <tr>
                  <th scope="col">Outcome</th>
                  <th scope="col">Probability</th>
                </tr>
              </thead>
              <tbody>
                {ks.map((k) => (
                  <tr key={k}>
                    <th scope="row">{model.catalog[k].label}</th>
                    <td>{pct(model.probs[k])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
      <button type="button" className="btn" onClick={() => setShowAll((s) => !s)}>
        {showAll ? 'Show main lines only' : 'Show every line'}
      </button>
    </div>
  );
}

function H2H({ data }) {
  const { h2h, fixture: f } = data;
  if (!h2h.played) return <p className="note">These teams haven’t met in the data available.</p>;
  return (
    <div className="stack">
      <div className="tiles">
        <Tile label={`${f.home.name} wins`} value={h2h.homeWins} />
        <Tile label="Draws" value={h2h.draws} />
        <Tile label={`${f.away.name} wins`} value={h2h.awayWins} />
        <Tile label="Goals per game" value={num(h2h.avgGoals, 1)} sub={`Over 2.5 in ${pct(h2h.over25)}`} />
        <Tile label="Both scored" value={pct(h2h.btts)} />
        <Tile label="Corners per game" value={num(h2h.avgCorners, 1)} />
        <Tile label="Yellow cards per game" value={num(h2h.avgYellow, 1)} />
      </div>
      <section className="panel">
        <h3>Last {h2h.played} meetings</h3>
        <ul className="games">
          {h2h.games.map((g) => (
            <li key={g.id} className="game">
              <span className="g-date">{shortDate(g.date)}</span>
              <span className="g-teams">
                <span className={g.homeGoals > g.awayGoals ? 'win' : ''}>{g.homeName}</span>
                <b className="g-score">{g.homeGoals}–{g.awayGoals}</b>
                <span className={g.awayGoals > g.homeGoals ? 'win' : ''}>{g.awayName}</span>
              </span>
              <span className="g-extra muted">
                {g.corners != null ? `${g.corners} corners` : ''}
                {g.yellow != null ? `, ${g.yellow} yellows` : ''}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function SplitTable({ team }) {
  const rows = [
    ['All', team.overall],
    ['Home', team.home],
    ['Away', team.away],
  ];
  return (
    <div className="table-wrap">
      <table className="mkt split">
        <thead>
          <tr>
            <th scope="col" />
            <th scope="col">P</th>
            <th scope="col">W-D-L</th>
            <th scope="col">Scored</th>
            <th scope="col">Conceded</th>
            <th scope="col">BTTS</th>
            <th scope="col">O2.5</th>
            <th scope="col">Clean sheet</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, s]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{s.played}</td>
              <td>{s.played ? `${s.won}-${s.drawn}-${s.lost}` : '–'}</td>
              <td>{num(s.gf, 1)}</td>
              <td>{num(s.ga, 1)}</td>
              <td>{pct(s.btts)}</td>
              <td>{pct(s.over25)}</td>
              <td>{pct(s.cleanSheet)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TeamForm({ name, team }) {
  return (
    <section className="panel">
      <h3>{name}</h3>
      <FormStrip form={team.form} />
      <SplitTable team={team} />
      <ul className="games">
        {team.games.map((g) => (
          <li key={g.id} className="game">
            <span className="g-date">{shortDate(g.date)}</span>
            <span className="g-teams">
              <span className={`fr fr-${g.result}`}>{g.result}</span>
              <span>{g.isHome ? 'vs' : 'at'} {g.opponent}</span>
              <b className="g-score">{g.gf}–{g.ga}</b>
            </span>
            <span className="g-extra muted">
              {g.cornersFor != null ? `${g.cornersFor}–${g.cornersAgainst} corners` : ''}
              {g.yellowFor != null ? `, ${g.yellowFor} yellows` : ''}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Form({ data }) {
  return (
    <div className="two-col">
      <TeamForm name={data.fixture.home.name} team={data.home} />
      <TeamForm name={data.fixture.away.name} team={data.away} />
    </div>
  );
}

function Compare({ label, a, b, digits = 1 }) {
  const max = Math.max(a ?? 0, b ?? 0, 0.01);
  return (
    <div className="cmp">
      <span className="cmp-val">{num(a, digits)}</span>
      <div className="cmp-bars">
        <span className="cmp-bar left"><span style={{ width: `${((a ?? 0) / max) * 100}%` }} /></span>
        <span className="cmp-label">{label}</span>
        <span className="cmp-bar right"><span style={{ width: `${((b ?? 0) / max) * 100}%` }} /></span>
      </div>
      <span className="cmp-val">{num(b, digits)}</span>
    </div>
  );
}

function LineRow({ title, lines, prefix, probs }) {
  const shown = lines.filter((l) => probs[`${prefix}_O${l}`] != null);
  if (!shown.length) return null;
  return (
    <div className="lines">
      <span className="lines-title">{title}</span>
      {shown.map((l) => (
        <span key={l} className="line">
          <span className="muted">Over {l}</span> <b>{pct(probs[`${prefix}_O${l}`])}</b>
        </span>
      ))}
    </div>
  );
}

function CornersCards({ data }) {
  const { home, away, model, fixture: f } = data;
  const H = home.overall;
  const A = away.overall;
  return (
    <div className="stack">
      <section className="panel">
        <div className="cmp-head">
          <span>{f.home.name}</span>
          <span>{f.away.name}</span>
        </div>
        <Compare label="Corners won" a={H.corners.for} b={A.corners.for} />
        <Compare label="Corners conceded" a={H.corners.against} b={A.corners.against} />
        <Compare label="Corners per game" a={H.corners.total} b={A.corners.total} />
        <Compare label="Yellows received" a={H.cards.for} b={A.cards.for} />
        <Compare label="Opponent yellows" a={H.cards.against} b={A.cards.against} />
        <Compare label="Yellows per game" a={H.cards.total} b={A.cards.total} />
        <p className="muted small">
          Averages over the last {H.corners.n} and {A.corners.n} matches with stats.
        </p>
      </section>

      {model && (
        <section className="panel">
          <h3>Model for this match</h3>
          {model.corners && (
            <p>
              Expected corners <b>{num(model.corners.total, 1)}</b> ({f.home.name} {num(model.corners.home, 1)},{' '}
              {f.away.name} {num(model.corners.away, 1)})
            </p>
          )}
          <LineRow title="Corners" lines={[7.5, 8.5, 9.5, 10.5, 11.5]} prefix="C" probs={model.probs} />
          {model.cards && (
            <p>
              Expected yellow cards <b>{num(model.cards.total, 1)}</b> ({f.home.name} {num(model.cards.home, 1)},{' '}
              {f.away.name} {num(model.cards.away, 1)})
              {f.referee ? `. Referee: ${f.referee}.` : ''}
            </p>
          )}
          <LineRow title="Yellow cards" lines={[2.5, 3.5, 4.5, 5.5]} prefix="Y" probs={model.probs} />
          <p className="muted small">The model counts yellow cards only; red cards are not included.</p>
        </section>
      )}
    </div>
  );
}
