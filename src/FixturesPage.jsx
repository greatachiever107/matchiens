import { useEffect, useMemo, useState } from 'react';
import { api } from './api.js';
import { addDays, localISO, longDate, time, LIVE, FINISHED } from './format.js';
import Icon from './Icon.jsx';

// API-Football league ids shown first: big European leagues and cups, then the rest.
// Competition ids from both providers: football-data.org (2001 Champions League, 2021 Premier League, ...) then API-Football.
const TOP_LEAGUES = [2001, 2021, 2014, 2019, 2002, 2015, 2003, 2017, 2016, 2013, 2018, 2000, 2, 3, 848, 39, 140, 135, 78, 61, 1, 4, 9, 88, 94, 40, 203, 144, 253, 307, 71, 128];
const FAVOURITE_COUNTRIES = ['Kenya'];

function leagueRank(lg) {
  const i = TOP_LEAGUES.indexOf(lg.id);
  if (i !== -1) return i;
  if (FAVOURITE_COUNTRIES.includes(lg.country)) return 50;
  return 100;
}

function dayLabel(iso, today) {
  if (iso === today) return 'Today';
  if (iso === addDays(today, -1)) return 'Yesterday';
  if (iso === addDays(today, 1)) return 'Tomorrow';
  const d = new Date(`${iso}T12:00:00`);
  return d.toLocaleDateString([], { weekday: 'short', day: 'numeric' });
}

function StatusCell({ f }) {
  const s = f.status.short;
  if (LIVE.has(s)) return <span className="status live">{s === 'HT' ? 'HT' : f.status.elapsed != null ? `${f.status.elapsed}'` : 'LIVE'}</span>;
  if (FINISHED.has(s)) return <span className="status done">FT</span>;
  if (s === 'NS' || s === 'TBD') return <span className="status">{time(f.kickoff)}</span>;
  return <span className="status muted">{s}</span>;
}

export default function FixturesPage({ date: dateParam, today: serverToday }) {
  const today = serverToday || localISO();
  const date = dateParam || today;
  const [fixtures, setFixtures] = useState(null);
  const [error, setError] = useState(null);
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');

  useEffect(() => {
    let alive = true;
    setFixtures(null);
    setError(null);
    api
      .fixtures(date)
      .then((r) => alive && setFixtures(r.fixtures))
      .catch((e) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, [date]);

  const groups = useMemo(() => {
    if (!fixtures) return [];
    const q = query.trim().toLowerCase();
    const list = fixtures.filter((f) => {
      if (filter === 'upcoming' && f.status.short !== 'NS') return false;
      if (filter === 'live' && !LIVE.has(f.status.short)) return false;
      if (filter === 'top' && leagueRank(f.league) >= 100) return false;
      if (!q) return true;
      return [f.home.name, f.away.name, f.league.name, f.league.country].some((s) => s?.toLowerCase().includes(q));
    });
    const map = new Map();
    for (const f of list) {
      const k = f.league.id;
      if (!map.has(k)) map.set(k, { league: f.league, fixtures: [] });
      map.get(k).fixtures.push(f);
    }
    return [...map.values()].sort(
      (a, b) =>
        leagueRank(a.league) - leagueRank(b.league) ||
        `${a.league.country} ${a.league.name}`.localeCompare(`${b.league.country} ${b.league.name}`)
    );
  }, [fixtures, query, filter]);

  const days = [-1, 0, 1, 2, 3, 4, 5].map((n) => addDays(today, n));
  const total = groups.reduce((s, g) => s + g.fixtures.length, 0);

  return (
    <div className="page">
      <section className="intro">
        <h1>{longDate(`${date}T12:00:00`)}</h1>
        <p className="lede">
          Pick a match to see its head-to-head record, recent form, goal, corner and card trends,
          and the model’s probability estimates.
        </p>
      </section>

      <nav className="daystrip" aria-label="Choose a day">
        {days.map((d) => (
          <a key={d} href={`#/?date=${d}`} className={d === date ? 'day active' : 'day'} aria-current={d === date ? 'date' : undefined}>
            {dayLabel(d, today)}
          </a>
        ))}
      </nav>

      <div className="controls">
        <input
          type="search"
          className="search"
          placeholder="Search team, league or country"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Search fixtures"
        />
        <div className="segmented" role="group" aria-label="Filter fixtures">
          {[
            ['all', 'All'],
            ['top', 'Top leagues'],
            ['upcoming', 'Not started'],
            ['live', 'Live'],
          ].map(([k, label]) => (
            <button key={k} type="button" className={filter === k ? 'seg active' : 'seg'} onClick={() => setFilter(k)} aria-pressed={filter === k}>
              {label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="callout error">
          <strong>Couldn’t load fixtures.</strong> {error}
        </div>
      )}
      {!fixtures && !error && <p className="loading">Loading fixtures…</p>}
      {fixtures && total === 0 && (
        <p className="note">No matches fit these filters. Try another day or clear the search.</p>
      )}
      {fixtures && total > 0 && (
        <p className="count">
          {total} {total === 1 ? 'match' : 'matches'} in {groups.length} {groups.length === 1 ? 'competition' : 'competitions'}
        </p>
      )}

      <div className="leagues">
        {groups.map((g) => (
          <section key={g.league.id} className="league">
            <h2 className="league-head">
              {g.league.flag && <img src={g.league.flag} alt="" className="flag" loading="lazy" />}
              <span>{g.league.name}</span>
              <span className="country">{g.league.country}</span>
            </h2>
            <ul className="rows">
              {g.fixtures.map((f) => (
                <li key={f.id}>
                  <a href={`#/match/${f.id}`} className="row">
                    <StatusCell f={f} />
                    <span className="team home">
                      {f.home.name}
                      {f.home.logo && <img src={f.home.logo} alt="" loading="lazy" />}
                    </span>
                    <span className="score">
                      {f.goals.home != null ? `${f.goals.home} – ${f.goals.away}` : 'v'}
                    </span>
                    <span className="team away">
                      {f.away.logo && <img src={f.away.logo} alt="" loading="lazy" />}
                      {f.away.name}
                    </span>
                    <span className="go" aria-hidden="true">Analyse <Icon name="arrow-up-right" size={14} /></span>
                  </a>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
