import { useEffect, useState } from 'react';
import { api } from './api.js';
import Icon from './Icon.jsx';
import FixturesPage from './FixturesPage.jsx';
import MatchView from './MatchView.jsx';
import SportsPage from './SportsPage.jsx';
import PerformancePage from './PerformancePage.jsx';

function useHash() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => {
      setHash(window.location.hash);
      window.scrollTo(0, 0);
    };
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);
  return hash;
}

const NAV = [
  { key: 'matches', href: '#/', label: 'Matches', icon: 'home' },
  { key: 'sports', href: '#/sports', label: 'Sports', icon: 'trophy' },
  { key: 'performance', href: '#/performance', label: 'Model performance', icon: 'chart-no-axes-combined' },
];

export default function App() {
  const hash = useHash();
  const [status, setStatus] = useState(null);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    api.status().then(setStatus).catch(() => setStatus(null));
  }, [hash]);
  useEffect(() => setMenuOpen(false), [hash]);

  const matchId = hash.match(/^#\/match\/(\d+)/)?.[1];
  const date = hash.match(/date=(\d{4}-\d{2}-\d{2})/)?.[1];
  const section = hash.startsWith('#/sports') ? 'sports' : hash.startsWith('#/performance') ? 'performance' : 'matches';

  return (
    <div className="shell">
      <aside className={menuOpen ? 'sidebar open' : 'sidebar'} aria-label="Primary">
        <a href="#/" className="brand">
          <Icon name="activity" size={26} className="brand-mark" />
          <span>MATCHIENS</span>
        </a>
        <nav className="nav">
          {NAV.map((n) => (
            <a key={n.key} href={n.href} className={section === n.key ? 'nav-item active' : 'nav-item'} aria-current={section === n.key ? 'page' : undefined}>
              <Icon name={n.icon} />
              <span>{n.label}</span>
            </a>
          ))}
        </nav>
        <p className="tagline">Every sport. Every match. Every statistic. Intelligent predictions.</p>
      </aside>

      <div className="content">
        <header className="topbar">
          <button type="button" className="menu-btn" aria-label="Toggle navigation" aria-expanded={menuOpen} onClick={() => setMenuOpen((o) => !o)}>
            <Icon name="menu" />
          </button>
          <a href="#/" className="brand brand-top"><span>MATCHIENS</span></a>
          {status && (
            <div className="topbar-meta">
              {status.mode === 'demo' ? (
                <span className="pill pill-demo" title="Add API_FOOTBALL_KEY to .env to load real matches">
                  Demo data
                </span>
              ) : (
                <span className="pill">
                  <Icon name="shield-check" size={16} />
                  {status.quota?.remaining != null
                    ? `${status.quota.remaining} of ${status.quota.limit} API calls left ${status.quota.unit === 'minute' ? 'this minute' : 'today'}`
                    : 'Live data'}
                </span>
              )}
            </div>
          )}
        </header>

        <main>
          {matchId ? (
            <MatchView id={matchId} />
          ) : section === 'sports' ? (
            <SportsPage />
          ) : section === 'performance' ? (
            <PerformancePage />
          ) : (
            <FixturesPage date={date} today={status?.today} />
          )}
        </main>

        <footer className="footer">
          <p>
            Matchiens is a statistical analysis and research platform. Probabilities are model estimates
            based on past matches, not guarantees, and the platform offers no betting or wagering.
          </p>
        </footer>
      </div>
    </div>
  );
}
