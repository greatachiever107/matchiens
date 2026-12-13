// Demo data: invented leagues and clubs, simulated deterministically so the app works without an API key.

function hash(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) h = Math.imul(h ^ str.charCodeAt(i), 16777619);
  return h >>> 0;
}
function rng(seed) {
  let a = typeof seed === 'number' ? seed : hash(seed);
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function poissonSample(lambda, r) {
  const L = Math.exp(-lambda);
  let k = 0, p = 1;
  do { k++; p *= r(); } while (p > L);
  return k - 1;
}

const LEAGUES = [
  { id: 9001, name: 'Coastal Premier League', country: 'Demo North',
    clubs: ['Harbour City', 'Saltmarsh United', 'Port Alder', 'Kestrel Town', 'Bayview Rovers', 'Lighthouse FC', 'Drift Athletic', 'Marlow Bay'] },
  { id: 9002, name: 'Highlands Super League', country: 'Demo East',
    clubs: ['Ridgeback FC', 'Summit Stars', 'Granite Albion', 'Cedar Valley', 'Ironpeak United', 'Mistwood', 'Falcon Heights', 'Stonebridge'] },
  { id: 9003, name: 'Savanna Championship', country: 'Demo South',
    clubs: ['Acacia Sporting', 'Red Dune FC', 'Baobab Rangers', 'Sunfield City', 'Thornveld', 'Kopje Athletic', 'Riverbend', 'Lion Rock'] },
  { id: 9004, name: 'Metro League One', country: 'Demo West',
    clubs: ['Central Borough', 'Union Square', 'Northgate', 'Canal Street', 'Old Mill', 'Station Park', 'Eastfield', 'Tower Hamlets FC'] },
];

const TEAMS = new Map();
LEAGUES.forEach((lg, li) => {
  lg.clubs.forEach((name, ci) => {
    const r = rng(`team-${name}`);
    const id = 90000 + li * 100 + ci;
    TEAMS.set(id, {
      id,
      name,
      leagueIdx: li,
      att: 0.85 + r() * 1.05,
      def: 0.75 + r() * 1.0,
      corn: 3.6 + r() * 2.8,
      cards: 1.2 + r() * 1.5,
    });
  });
});
const teamsOf = (li) => [...TEAMS.values()].filter((t) => t.leagueIdx === li);

function expected(h, a) {
  return {
    lh: Math.max(0.2, (h.att * 1.1 + a.def) / 2),
    la: Math.max(0.2, (a.att * 0.92 + h.def) / 2),
    ch: h.corn * 1.06,
    ca: a.corn * 0.94,
    yh: h.cards * 0.95,
    ya: a.cards * 1.08,
  };
}

function simulate(id, date, h, a, r) {
  const e = expected(h, a);
  return {
    id,
    date,
    league: LEAGUES[h.leagueIdx].name,
    homeId: h.id,
    awayId: a.id,
    homeName: h.name,
    awayName: a.name,
    homeGoals: poissonSample(e.lh, r),
    awayGoals: poissonSample(e.la, r),
    stats: {
      [h.id]: { corners: poissonSample(e.ch, r), yellow: poissonSample(e.yh, r), red: r() < 0.06 ? 1 : 0 },
      [a.id]: { corners: poissonSample(e.ca, r), yellow: poissonSample(e.ya, r), red: r() < 0.07 ? 1 : 0 },
    },
  };
}

const ymd = (d) => d.toISOString().slice(0, 10);
const addDays = (date, n) => {
  const d = new Date(`${date}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d;
};

function fixtureList(date) {
  const list = [];
  const dateNum = Number(date.replaceAll('-', ''));
  LEAGUES.forEach((lg, li) => {
    const r = rng(`fx-${date}-${li}`);
    const teams = teamsOf(li).sort(() => r() - 0.5);
    const count = 2 + Math.floor(r() * 3);
    for (let mi = 0; mi < count; mi++) {
      const h = teams[mi * 2];
      const a = teams[mi * 2 + 1];
      const hour = 12 + Math.floor(r() * 9);
      const minute = r() < 0.5 ? 0 : 30;
      list.push({ id: dateNum * 1000 + li * 100 + mi, li, h, a, kickoff: `${date}T${String(hour).padStart(2, '0')}:${minute ? '30' : '00'}:00Z` });
    }
  });
  return list;
}

function toFixture(f) {
  const lg = LEAGUES[f.li];
  const finished = new Date(f.kickoff).getTime() + 115 * 60000 < Date.now();
  const started = new Date(f.kickoff).getTime() < Date.now();
  let goals = { home: null, away: null };
  let status = { short: 'NS', long: 'Not Started', elapsed: null };
  if (finished) {
    const m = simulate(f.id, f.kickoff, f.h, f.a, rng(`res-${f.id}`));
    goals = { home: m.homeGoals, away: m.awayGoals };
    status = { short: 'FT', long: 'Match Finished', elapsed: 90 };
  } else if (started) {
    const mins = Math.min(90, Math.floor((Date.now() - new Date(f.kickoff).getTime()) / 60000));
    const m = simulate(f.id, f.kickoff, f.h, f.a, rng(`res-${f.id}`));
    const frac = mins / 90;
    goals = { home: Math.floor(m.homeGoals * frac), away: Math.floor(m.awayGoals * frac) };
    status = { short: mins > 45 ? '2H' : '1H', long: 'In Play', elapsed: mins };
  }
  return {
    id: f.id,
    kickoff: f.kickoff,
    status,
    referee: ['A. Mwangi', 'J. Otieno', 'P. Kamau', 'S. Wanjiru'][f.id % 4],
    venue: `${f.h.name} Stadium`,
    league: { id: lg.id, name: lg.name, country: lg.country, logo: null, flag: null, season: 2026, round: 'Regular Season' },
    home: { id: f.h.id, name: f.h.name, logo: null },
    away: { id: f.a.id, name: f.a.name, logo: null },
    goals,
  };
}

function history(team, date) {
  const r = rng(`hist-${team.id}-${date}`);
  const opponents = teamsOf(team.leagueIdx).filter((t) => t.id !== team.id);
  const out = [];
  for (let i = 0; i < 10; i++) {
    const d = ymd(addDays(date, -(3 + i * 7))) + 'T15:00:00Z';
    const opp = opponents[Math.floor(r() * opponents.length)];
    const home = i % 2 === 0;
    out.push(simulate(Number(`8${team.id}${i}${date.replaceAll('-', '').slice(4)}`), d, home ? team : opp, home ? opp : team, r));
  }
  return out;
}

function headToHead(h, a, date) {
  const key = [h.id, a.id].sort().join('-');
  const r = rng(`h2h-${key}`);
  const out = [];
  const n = 4 + Math.floor(r() * 4);
  for (let i = 0; i < n; i++) {
    const d = ymd(addDays(date, -(40 + i * 150))) + 'T15:00:00Z';
    const homeSide = i % 2 === 0 ? h : a;
    const awaySide = homeSide === h ? a : h;
    out.push(simulate(Number(`7${key.replace('-', '')}${i}`), d, homeSide, awaySide, r));
  }
  return out;
}

export const demo = {
  fixturesByDate(date) {
    return fixtureList(date).map(toFixture).sort((a, b) => new Date(a.kickoff) - new Date(b.kickoff));
  },
  matchData(id) {
    const num = Number(id);
    const dateNum = Math.floor(num / 1000);
    const s = String(dateNum);
    const date = `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}`;
    const f = fixtureList(date).find((x) => x.id === num);
    if (!f) {
      const err = new Error('Match not found.');
      err.status = 404;
      throw err;
    }
    const base = {
      fixture: toFixture(f),
      homeHistory: history(f.h, date),
      awayHistory: history(f.a, date),
      h2h: headToHead(f.h, f.a, date),
    };
    return {
      ...base,
      dataSource: 'demo',
      warnings: ['DEMO DATA: clubs and results are invented. Never used for training or evaluation. Add your API-Football key to see real matches.'],
    };
  },
};
