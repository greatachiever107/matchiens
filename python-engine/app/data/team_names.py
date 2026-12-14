"""Team-name mapping between data sources. The model is keyed by the Football-Data.co.uk slug (e.g. 'man-united');
live fixtures arrive with football-data.org names ('Manchester United FC', 'Man United', 'Nottingham').
Matching FAILS CLOSED: an unknown name means no trained prediction, never a guess."""
from __future__ import annotations

import re
import unicodedata

ALIASES: dict[str, list[str]] = {
    "arsenal": ["Arsenal", "Arsenal FC"],
    "aston-villa": ["Aston Villa", "Aston Villa FC"],
    "bournemouth": ["Bournemouth", "AFC Bournemouth"],
    "brentford": ["Brentford", "Brentford FC"],
    "brighton": ["Brighton", "Brighton Hove", "Brighton & Hove Albion", "Brighton & Hove Albion FC"],
    "burnley": ["Burnley", "Burnley FC"],
    "cardiff": ["Cardiff", "Cardiff City", "Cardiff City FC"],
    "chelsea": ["Chelsea", "Chelsea FC"],
    "coventry": ["Coventry", "Coventry City", "Coventry City FC"],
    "crystal-palace": ["Crystal Palace", "Crystal Palace FC"],
    "everton": ["Everton", "Everton FC"],
    "fulham": ["Fulham", "Fulham FC"],
    "huddersfield": ["Huddersfield", "Huddersfield Town", "Huddersfield Town AFC"],
    "hull": ["Hull", "Hull City", "Hull City AFC"],
    "ipswich": ["Ipswich", "Ipswich Town", "Ipswich Town FC"],
    "leeds": ["Leeds", "Leeds United", "Leeds United FC"],
    "leicester": ["Leicester", "Leicester City", "Leicester City FC"],
    "liverpool": ["Liverpool", "Liverpool FC"],
    "luton": ["Luton", "Luton Town", "Luton Town FC"],
    "man-city": ["Man City", "Manchester City", "Manchester City FC"],
    "man-united": ["Man United", "Manchester United", "Manchester United FC"],
    "newcastle": ["Newcastle", "Newcastle United", "Newcastle United FC"],
    "norwich": ["Norwich", "Norwich City", "Norwich City FC"],
    "nott-m-forest": ["Nott'm Forest", "Nottingham", "Nottingham Forest", "Nottingham Forest FC"],
    "sheffield-united": ["Sheffield United", "Sheffield Utd", "Sheffield United FC"],
    "southampton": ["Southampton", "Southampton FC"],
    "sunderland": ["Sunderland", "Sunderland AFC"],
    "tottenham": ["Tottenham", "Tottenham Hotspur", "Tottenham Hotspur FC", "Spurs"],
    "watford": ["Watford", "Watford FC"],
    "west-brom": ["West Brom", "West Bromwich Albion", "West Bromwich Albion FC"],
    "west-ham": ["West Ham", "West Ham United", "West Ham United FC"],
    "wolves": ["Wolves", "Wolverhampton Wanderers", "Wolverhampton Wanderers FC"],
}


def normalise(name: str) -> str:
    """Lowercase, strip accents and punctuation, collapse spaces. Identical rule in server/footballModel.js."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def alias_map() -> dict[str, str]:
    out: dict[str, str] = {}
    for slug, names in ALIASES.items():
        for n in names + [slug.replace("-", " ")]:
            key = normalise(n)
            if out.setdefault(key, slug) != slug:
                raise ValueError(f"alias '{n}' maps to two teams")
    return out


def canonical(name: str) -> str | None:
    return alias_map().get(normalise(name))
