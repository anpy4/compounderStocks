"""Portfolio construction for an annual rebalance.

Rules (configurable in ``src/thresholds.py`` -> ``PORTFOLIO``):

* Only qualified companies (not excluded, minimum criteria met) are candidates.
* Equal weight, target ``anzahl`` titles.
* Diversification caps: at most ``max_pro_sektor`` per Yahoo sector and
  ``max_pro_industrie`` per Yahoo industry (e.g. two semiconductor makers).
* Buffer rule: an existing holding is kept while it stays qualified and ranks
  within ``halte_rang``. This avoids selling winners (and paying tax) just
  because they slipped from rank 9 to 12.
* Free slots are filled with the best-ranked candidates that fit the caps.
"""

import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.thresholds import PORTFOLIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HOLDINGS_FILE = PROJECT_ROOT / "portfolio" / "holdings.json"
UNBEKANNT = "Unbekannt"


def _sector(result: Dict[str, Any]) -> str:
    return (result.get('stammdaten') or {}).get('sector') or UNBEKANNT


def _industry(result: Dict[str, Any]) -> str:
    return (result.get('stammdaten') or {}).get('industry') or UNBEKANNT


def _position(name: str, result: Optional[Dict[str, Any]], aktion: str,
              grund: Optional[str] = None, rang: Optional[int] = None) -> Dict[str, Any]:
    result = result or {}
    bewertung = result.get('gesamtbewertung', {})
    return {
        'name': name,
        'symbol': result.get('symbol'),
        'rang': rang,
        'score': bewertung.get('rank_score'),
        'sektor': _sector(result) if result else None,
        'industrie': _industry(result) if result else None,
        'aktion': aktion,
        'grund': grund,
    }


def load_holdings(path: Path = DEFAULT_HOLDINGS_FILE) -> List[str]:
    """Current positions as names or symbols; a missing file means no holdings.

    Accepted formats: ``["NVD.F", "Visa"]`` or ``{"positionen": [...]}``.
    """
    path = Path(path)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("positionen", [])
    if not isinstance(data, list):
        raise ValueError(f"Unerwartetes Format in {path}: Liste oder {{'positionen': [...]}} erwartet")
    return [entry.strip() for entry in data if isinstance(entry, str) and entry.strip()]


def _resolve_holdings(results: Dict[str, Dict[str, Any]],
                      holdings: Iterable[str]) -> Tuple[List[str], List[str]]:
    """Map holding entries (name or symbol, case-insensitive) to result names."""
    lookup = {}
    for name, result in results.items():
        lookup[name.casefold()] = name
        symbol = result.get('symbol')
        if isinstance(symbol, str):
            lookup.setdefault(symbol.casefold(), name)
    matched, unknown = [], []
    for entry in holdings:
        name = lookup.get(entry.casefold())
        if name is None:
            unknown.append(entry)
        elif name not in matched:
            matched.append(name)
    return matched, unknown


def select_portfolio(results: Dict[str, Dict[str, Any]], holdings: Iterable[str] = (), *,
                     anzahl: Optional[int] = None, max_pro_sektor: Optional[int] = None,
                     max_pro_industrie: Optional[int] = None,
                     halte_rang: Optional[int] = None) -> Dict[str, Any]:
    """Target portfolio plus buy/hold/sell actions relative to ``holdings``."""
    anzahl = PORTFOLIO['anzahl'] if anzahl is None else anzahl
    max_pro_sektor = PORTFOLIO['max_pro_sektor'] if max_pro_sektor is None else max_pro_sektor
    max_pro_industrie = PORTFOLIO['max_pro_industrie'] if max_pro_industrie is None else max_pro_industrie
    halte_rang = PORTFOLIO['halte_rang'] if halte_rang is None else halte_rang

    ranked = sorted(
        (name for name, result in results.items()
         if result.get('gesamtbewertung', {}).get('qualifiziert')),
        key=lambda name: results[name]['gesamtbewertung'].get('rank_score') or 0.0,
        reverse=True,
    )
    rank = {name: position for position, name in enumerate(ranked, 1)}

    sectors, industries = Counter(), Counter()
    portfolio, verkaufen, uebersprungen = [], [], []

    def fits(result):
        return (sectors[_sector(result)] < max_pro_sektor
                and industries[_industry(result)] < max_pro_industrie)

    def add(name, aktion):
        result = results[name]
        sectors[_sector(result)] += 1
        industries[_industry(result)] += 1
        portfolio.append(_position(name, result, aktion, rang=rank[name]))

    held, unknown = _resolve_holdings(results, holdings)
    for entry in unknown:
        verkaufen.append(_position(entry, None, 'verkaufen', "Nicht im Analyse-Universum"))

    # 1. Bestand prüfen (beste zuerst, damit Obergrenzen die schwächeren treffen)
    for name in sorted(held, key=lambda n: rank.get(n, float('inf'))):
        result = results[name]
        if name not in rank:
            grund = (result.get('ausschluss')
                     or result.get('gesamtbewertung', {}).get('qualifikation')
                     or "Nicht qualifiziert")
        elif rank[name] > halte_rang:
            grund = f"Rang {rank[name]} > Halte-Rang {halte_rang}"
        elif len(portfolio) >= anzahl:
            grund = "Portfolio bereits voll"
        elif not fits(result):
            grund = "Sektor-/Industrie-Obergrenze"
        else:
            add(name, 'halten')
            continue
        verkaufen.append(_position(name, result, 'verkaufen', grund, rang=rank.get(name)))

    # 2. Freie Plätze mit den besten Kandidaten auffüllen
    for name in ranked:
        if len(portfolio) >= anzahl:
            break
        if name in held:
            continue
        result = results[name]
        if not fits(result):
            uebersprungen.append(_position(
                name, result, 'übersprungen',
                f"Obergrenze: {_sector(result)} / {_industry(result)}", rang=rank[name],
            ))
            continue
        add(name, 'kaufen')

    portfolio.sort(key=lambda position: position['rang'])
    gewicht = 1 / len(portfolio) if portfolio else 0.0
    for position in portfolio:
        position['gewicht'] = gewicht

    hinweise = []
    if len(portfolio) < anzahl:
        hinweise.append(
            f"Nur {len(portfolio)} von {anzahl} Plätzen besetzt: zu wenige qualifizierte "
            f"Titel innerhalb der Obergrenzen ({len(ranked)} qualifiziert)."
        )
    if ranked and not any((results[name].get('stammdaten') or {}).get('sector') for name in ranked):
        hinweise.append("Keine Sektordaten vorhanden – Obergrenzen wirken nicht.")

    return {
        'parameter': {
            'anzahl': anzahl, 'max_pro_sektor': max_pro_sektor,
            'max_pro_industrie': max_pro_industrie, 'halte_rang': halte_rang,
        },
        'qualifizierte_kandidaten': len(ranked),
        'portfolio': portfolio,
        'verkaufen': verkaufen,
        'uebersprungen': uebersprungen,
        'sektoren': dict(sectors),
        'hinweise': hinweise,
    }


def print_portfolio(portfolio: Dict[str, Any]) -> None:
    """Console summary of the rebalance."""
    p = portfolio['parameter']
    print("\n" + "=" * 100)
    print(f"PORTFOLIO-VORSCHLAG ({p['anzahl']} Titel, max. {p['max_pro_sektor']}/Sektor, "
          f"max. {p['max_pro_industrie']}/Industrie, Halte-Rang <= {p['halte_rang']})")
    print("=" * 100)
    print(f"Qualifizierte Kandidaten: {portfolio['qualifizierte_kandidaten']}\n")
    for position in portfolio['portfolio']:
        print(f"  {position['aktion'].upper():8s} #{position['rang']:<3} {position['name'][:38]:38s} "
              f"({position['symbol'] or '-':10s}) Score {position['score']:.3f} | "
              f"{position['sektor']} / {position['industrie']} | {position['gewicht']:.1%}")
    if portfolio['verkaufen']:
        print("\n  Verkaufen:")
        for position in portfolio['verkaufen']:
            print(f"  VERKAUFEN     {position['name'][:38]:38s} – {position['grund']}")
    if portfolio['uebersprungen']:
        print("\n  Wegen Obergrenze übersprungen:")
        for position in portfolio['uebersprungen']:
            print(f"           #{position['rang']:<3} {position['name'][:38]:38s} – {position['grund']}")
    print("\n  Sektorverteilung: " + ", ".join(
        f"{sektor} {anzahl}" for sektor, anzahl in sorted(portfolio['sektoren'].items(), key=lambda x: -x[1])
    ))
    for hinweis in portfolio['hinweise']:
        print(f"  HINWEIS: {hinweis}")
    print()


def latest_results_file(directory: Path = PROJECT_ROOT / "compounder_analysis") -> Path:
    """Newest results_YYYYMMDD_HHMMSS.json (timestamped names sort chronologically)."""
    files = sorted(Path(directory).glob("results_[0-9]*_[0-9]*.json"))
    if not files:
        raise FileNotFoundError(f"Keine Ergebnisdatei results_*.json in {directory}")
    return files[-1]


def main() -> None:
    """Rebalance from the latest saved analysis without re-downloading data.

    The saved results are re-scored with the current configuration, so weights,
    exclusions and portfolio caps can be tuned offline.
    """
    from src.main import build_portfolio
    from src.scoring import score_universe, sort_by_score

    results_file = latest_results_file()
    print(f"Verwende Ergebnisdatei: {results_file}")
    results = json.loads(results_file.read_text(encoding="utf-8"))
    if not any(result.get('stammdaten') for result in results.values()):
        print("WARNUNG: Die Datei enthält keine Stammdaten (Sektor, Marktkapitalisierung). "
              "Bitte die Analyse neu ausführen: python -m src.main")
    build_portfolio(sort_by_score(score_universe(results)))


if __name__ == "__main__":
    main()




