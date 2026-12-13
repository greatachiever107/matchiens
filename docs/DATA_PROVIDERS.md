# Data providers

Providers plug in behind the normalisation layer (`app/data/`). A sport stays "awaiting provider" in
`shared/sports.json` until a provider is connected AND its data has passed validation.

## Connected
### API-Football (football)
- Sports: football only. Competitions: very many leagues and cups worldwide (coverage varies by competition).
- Statistics: fixtures, results, head-to-head, team match statistics (corners, cards) where the competition has them.
- Limits: the free plan allows 100 requests/day (the app throttles and caches; see `server/apiFootball.js`).
  The free plan may restrict which seasons are available, so historical backfill for training needs a paid plan.
- Licensing: check API-Football's terms before storing data long-term or redistributing it. Matchiens stores data for
  its own analysis only and never exposes raw provider datasets.

## Not connected (no verified data source yet; no predictions are produced)
Basketball, tennis, esports (EA SPORTS FC / FIFA), cricket, volleyball, rugby and the "other sports" group.
Candidate source types: sport-specific commercial APIs, official competition data, licensed historical datasets,
and user-imported CSV. For each one you adopt, record coverage, historical depth, update frequency, rate limits and
licence terms here before switching its `dataStatus` to `active`. I have deliberately not listed specific vendors'
limits or prices, because I cannot verify them from this environment.

## Rules every provider must satisfy
Schema validation, timezone-aware timestamps, duplicate detection (provider id and team+time), provider source tracked
on every match, and `data_source` set truthfully (`provider`, `csv_import`, or `demo`).
