// Match analysis engine.
// Input is normalised data (same shape for live API data and demo data):
//   fixture: { id, kickoff, home:{id,name}, away:{id,name}, league, referee, ... }
//   match records: { id, date, league, homeId, awayId, homeName, awayName,
//                    homeGoals, awayGoals, stats: { [teamId]: {corners, yellow, red} } | null }

export const HISTORY_LIMIT = 10;

const avg = (arr) => (arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : null);
const pct = (n, d) => (d ? n / d : null);
const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));

// ---------- Poisson helpers ----------
export function poissonPmf(lambda, maxK) {
  const out = [Math.exp(-lambda)];
  for (let k = 1; k <= maxK; k++) out.push((out[k - 1] * lambda) / k);
  return out;
}

// P(X > line) for a Poisson variable, e.g. line 2.5 -> P(X >= 3)
export function poissonOver(lambda, line) {
  const k = Math.floor(line);
  const pmf = poissonPmf(lambda, k);
  return clamp(1 - pmf.reduce((a, b) => a + b, 0), 0, 1);
}

// Full scoreline matrix for two independent Poisson scorers.
export function scoreMatrix(lh, la, max = 10) {
  const ph = poissonPmf(lh, max);
  const pa = poissonPmf(la, max);
  const m = [];
  for (let i = 0; i <= max; i++) {
    m.push([]);
    for (let j = 0; j <= max; j++) m[i].push(ph[i] * pa[j]);
  }
  return m;
}

// ---------- Team summaries ----------
function isPlayed(m) {
  return m.homeGoals != null && m.awayGoals != null;
}

function beforeKickoff(matches, fixture) {
  const ko = fixture?.kickoff ? new Date(fixture.kickoff).getTime() : Infinity;
  return matches.filter((m) => m.id !== fixture?.id && new Date(m.date).getTime() < ko);
}

export function teamSummary(teamId, matches, limit = HISTORY_LIMIT) {
  const games = matches
    .filter((m) => isPlayed(m) && (m.homeId === teamId || m.awayId === teamId))
    .sort((a, b) => new Date(b.date) - new Date(a.date))
    .slice(0, limit)
    .map((m) => {
      const isHome = m.homeId === teamId;
      const oppId = isHome ? m.awayId : m.homeId;
      const gf = isHome ? m.homeGoals : m.awayGoals;
      const ga = isHome ? m.awayGoals : m.homeGoals;
      const s = m.stats?.[teamId];
      const o = m.stats?.[oppId];
      return {
        id: m.id,
        date: m.date,
        league: m.league,
        isHome,
        opponent: isHome ? m.awayName : m.homeName,
        gf,
        ga,
        result: gf > ga ? 'W' : gf < ga ? 'L' : 'D',
        cornersFor: s?.corners ?? null,
        cornersAgainst: o?.corners ?? null,
        yellowFor: s?.yellow ?? null,
        yellowAgainst: o?.yellow ?? null,
      };
    });

  return {
    games,
    form: games.slice(0, 5).map((g) => g.result),
    overall: split(games),
    home: split(games.filter((g) => g.isHome)),
    away: split(games.filter((g) => !g.isHome)),
  };
}

function split(games) {
  const n = games.length;
  const count = (f) => games.filter(f).length;
  const c = games.filter((g) => g.cornersFor != null && g.cornersAgainst != null);
  const y = games.filter((g) => g.yellowFor != null && g.yellowAgainst != null);
  return {
    played: n,
    won: count((g) => g.result === 'W'),
    drawn: count((g) => g.result === 'D'),
    lost: count((g) => g.result === 'L'),
    gf: avg(games.map((g) => g.gf)),
    ga: avg(games.map((g) => g.ga)),
    btts: pct(count((g) => g.gf > 0 && g.ga > 0), n),
    over15: pct(count((g) => g.gf + g.ga > 1.5), n),
    over25: pct(count((g) => g.gf + g.ga > 2.5), n),
    over35: pct(count((g) => g.gf + g.ga > 3.5), n),
    cleanSheet: pct(count((g) => g.ga === 0), n),
    failedToScore: pct(count((g) => g.gf === 0), n),
    corners: {
      n: c.length,
      for: avg(c.map((g) => g.cornersFor)),
      against: avg(c.map((g) => g.cornersAgainst)),
      total: avg(c.map((g) => g.cornersFor + g.cornersAgainst)),
      over95: pct(c.filter((g) => g.cornersFor + g.cornersAgainst > 9.5).length, c.length),
    },
    cards: {
      n: y.length,
      for: avg(y.map((g) => g.yellowFor)),
      against: avg(y.map((g) => g.yellowAgainst)),
      total: avg(y.map((g) => g.yellowFor + g.yellowAgainst)),
      over35: pct(y.filter((g) => g.yellowFor + g.yellowAgainst > 3.5).length, y.length),
    },
  };
}

// ---------- Head to head ----------
export function h2hSummary(matches, homeId, awayId, limit = HISTORY_LIMIT) {
  const games = matches
    .filter(
      (m) =>
        isPlayed(m) &&
        ((m.homeId === homeId && m.awayId === awayId) || (m.homeId === awayId && m.awayId === homeId))
    )
    .sort((a, b) => new Date(b.date) - new Date(a.date))
    .slice(0, limit);

  const n = games.length;
  const goalsOf = (m, id) => (m.homeId === id ? m.homeGoals : m.awayGoals);
  const withStats = games.filter((m) => m.stats?.[m.homeId] && m.stats?.[m.awayId]);
  const total = (m, k) => m.stats[m.homeId][k] + m.stats[m.awayId][k];

  return {
    played: n,
    homeWins: games.filter((m) => goalsOf(m, homeId) > goalsOf(m, awayId)).length,
    draws: games.filter((m) => m.homeGoals === m.awayGoals).length,
    awayWins: games.filter((m) => goalsOf(m, awayId) > goalsOf(m, homeId)).length,
    avgGoals: avg(games.map((m) => m.homeGoals + m.awayGoals)),
    homeTeamGoals: avg(games.map((m) => goalsOf(m, homeId))),
    awayTeamGoals: avg(games.map((m) => goalsOf(m, awayId))),
    btts: pct(games.filter((m) => m.homeGoals > 0 && m.awayGoals > 0).length, n),
    over25: pct(games.filter((m) => m.homeGoals + m.awayGoals > 2.5).length, n),
    avgCorners: avg(withStats.map((m) => total(m, 'corners'))),
    avgYellow: avg(withStats.map((m) => total(m, 'yellow'))),
    games: games.map((m) => ({
      id: m.id,
      date: m.date,
      league: m.league,
      homeName: m.homeName,
      awayName: m.awayName,
      homeId: m.homeId,
      homeGoals: m.homeGoals,
      awayGoals: m.awayGoals,
      corners: m.stats?.[m.homeId] && m.stats?.[m.awayId] ? total(m, 'corners') : null,
      yellow: m.stats?.[m.homeId] && m.stats?.[m.awayId] ? total(m, 'yellow') : null,
    })),
  };
}

// ---------- Model ----------
// Blend a venue-specific average (home games / away games) with the overall average,
// trusting the venue split more as its sample grows.
function blend(venueVal, venueN, overallVal) {
  if (overallVal == null) return null;
  if (venueVal == null || !venueN) return overallVal;
  const w = venueN / (venueN + 3);
  return w * venueVal + (1 - w) * overallVal;
}

const GOAL_LINES = [0.5, 1.5, 2.5, 3.5, 4.5, 5.5];
const CORNER_LINES = [6.5, 7.5, 8.5, 9.5, 10.5, 11.5, 12.5, 13.5];
const CARD_LINES = [1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5];
const MIN_STAT_GAMES = 3;

export function buildModel(home, away, h2h, fixture) {
  const H = home.overall;
  const A = away.overall;
  if (H.played < 3 || A.played < 3) return null;

  const hAtt = blend(home.home.gf, home.home.played, H.gf);
  const hDef = blend(home.home.ga, home.home.played, H.ga);
  const aAtt = blend(away.away.gf, away.away.played, A.gf);
  const aDef = blend(away.away.ga, away.away.played, A.ga);

  let lh = (hAtt + aDef) / 2;
  let la = (aAtt + hDef) / 2;
  if (h2h.played >= 3) {
    lh = 0.85 * lh + 0.15 * h2h.homeTeamGoals;
    la = 0.85 * la + 0.15 * h2h.awayTeamGoals;
  }
  lh = clamp(lh, 0.15, 5);
  la = clamp(la, 0.15, 5);

  const max = 10;
  const m = scoreMatrix(lh, la, max);
  let pHome = 0, pDraw = 0, pAway = 0, pBtts = 0;
  const totals = new Array(2 * max + 1).fill(0);
  const scores = [];
  for (let i = 0; i <= max; i++) {
    for (let j = 0; j <= max; j++) {
      const p = m[i][j];
      if (i > j) pHome += p;
      else if (i === j) pDraw += p;
      else pAway += p;
      if (i > 0 && j > 0) pBtts += p;
      totals[i + j] += p;
      scores.push({ score: `${i}-${j}`, prob: p });
    }
  }
  const norm = pHome + pDraw + pAway; // tiny mass is lost beyond 10 goals
  pHome /= norm; pDraw /= norm; pAway /= norm;
  scores.sort((a, b) => b.prob - a.prob);

  const hn = fixture.home.name;
  const an = fixture.away.name;
  const probs = {};
  const catalog = {};
  const add = (key, group, label, prob) => {
    probs[key] = clamp(prob, 0, 1);
    catalog[key] = { group, label };
  };

  add('1', 'Match result', `${hn} win`, pHome);
  add('X', 'Match result', 'Draw', pDraw);
  add('2', 'Match result', `${an} win`, pAway);
  add('1X', 'Double chance', `${hn} or draw`, pHome + pDraw);
  add('12', 'Double chance', `${hn} or ${an}`, pHome + pAway);
  add('X2', 'Double chance', `Draw or ${an}`, pDraw + pAway);
  add('BTTS_Y', 'Both teams to score', 'Yes', pBtts / norm);
  add('BTTS_N', 'Both teams to score', 'No', 1 - pBtts / norm);

  for (const line of GOAL_LINES) {
    let under = 0;
    for (let t = 0; t <= Math.floor(line); t++) under += totals[t];
    under /= norm;
    add(`G_O${line}`, 'Total goals', `Over ${line}`, 1 - under);
    add(`G_U${line}`, 'Total goals', `Under ${line}`, under);
  }
  for (const line of [0.5, 1.5, 2.5]) {
    add(`HG_O${line}`, 'Team goals', `${hn} over ${line}`, poissonOver(lh, line));
    add(`AG_O${line}`, 'Team goals', `${an} over ${line}`, poissonOver(la, line));
  }

  // Corners
  let corners = null;
  if (H.corners.n >= MIN_STAT_GAMES && A.corners.n >= MIN_STAT_GAMES) {
    const hFor = blend(home.home.corners.for, home.home.corners.n, H.corners.for);
    const hAg = blend(home.home.corners.against, home.home.corners.n, H.corners.against);
    const aFor = blend(away.away.corners.for, away.away.corners.n, A.corners.for);
    const aAg = blend(away.away.corners.against, away.away.corners.n, A.corners.against);
    const expHome = (hFor + aAg) / 2;
    const expAway = (aFor + hAg) / 2;
    const total = expHome + expAway;
    corners = { home: expHome, away: expAway, total };
    for (const line of CORNER_LINES) {
      const over = poissonOver(total, line);
      add(`C_O${line}`, 'Total corners', `Over ${line}`, over);
      add(`C_U${line}`, 'Total corners', `Under ${line}`, 1 - over);
    }
  }

  // Yellow cards
  let cards = null;
  if (H.cards.n >= MIN_STAT_GAMES && A.cards.n >= MIN_STAT_GAMES) {
    const hFor = blend(home.home.cards.for, home.home.cards.n, H.cards.for);
    const hAg = blend(home.home.cards.against, home.home.cards.n, H.cards.against);
    const aFor = blend(away.away.cards.for, away.away.cards.n, A.cards.for);
    const aAg = blend(away.away.cards.against, away.away.cards.n, A.cards.against);
    const expHome = (hFor + aAg) / 2;
    const expAway = (aFor + hAg) / 2;
    let total = expHome + expAway;
    if (h2h.avgYellow != null && h2h.games.filter((g) => g.yellow != null).length >= 3) {
      total = 0.85 * total + 0.15 * h2h.avgYellow; // derbies and rivalries tend to run hot
    }
    cards = { home: expHome, away: expAway, total };
    for (const line of CARD_LINES) {
      const over = poissonOver(total, line);
      add(`Y_O${line}`, 'Total yellow cards', `Over ${line}`, over);
      add(`Y_U${line}`, 'Total yellow cards', `Under ${line}`, 1 - over);
    }
  }

  // Which markets to show in the table by default
  const display = [
    '1', 'X', '2', '1X', '12', 'X2',
    'BTTS_Y', 'BTTS_N',
    'G_O1.5', 'G_U1.5', 'G_O2.5', 'G_U2.5', 'G_O3.5', 'G_U3.5',
    'HG_O0.5', 'HG_O1.5', 'AG_O0.5', 'AG_O1.5',
    'C_O8.5', 'C_U8.5', 'C_O9.5', 'C_U9.5', 'C_O10.5', 'C_U10.5',
    'Y_O2.5', 'Y_U2.5', 'Y_O3.5', 'Y_U3.5', 'Y_O4.5', 'Y_U4.5',
  ].filter((k) => k in probs);

  return {
    xg: { home: lh, away: la },
    result: { home: pHome, draw: pDraw, away: pAway },
    topScores: scores.slice(0, 6).map((s) => ({ ...s, prob: s.prob / norm })),
    corners,
    cards,
    probs,
    catalog,
    display,
  };
}

// ---------- Entry point ----------
export function analyseMatch({ fixture, homeHistory, awayHistory, h2h, warnings = [] }) {
  const home = teamSummary(fixture.home.id, beforeKickoff(homeHistory, fixture));
  const away = teamSummary(fixture.away.id, beforeKickoff(awayHistory, fixture));
  const h = h2hSummary(beforeKickoff(h2h, fixture), fixture.home.id, fixture.away.id);
  const sample = Math.min(home.overall.played, away.overall.played);
  const confidence = sample >= 8 ? 'high' : sample >= 5 ? 'medium' : 'low';
  const model = buildModel(home, away, h, fixture);

  const notes = [...warnings];
  if (!model) notes.push('Not enough recent matches for one of the teams to build a prediction.');
  else {
    if (!model.corners) notes.push('Corner stats are missing for this competition, so corner markets are skipped.');
    if (!model.cards) notes.push('Card stats are missing for this competition, so card markets are skipped.');
  }
  if (confidence === 'low' && model) notes.push('Small sample: treat these numbers as rough.');

  return { fixture, home, away, h2h: h, model, confidence, warnings: notes };
}
