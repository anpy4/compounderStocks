"""Universe-relative scoring.

Replaces the former "count criteria, then sort by average performance" ranking:
binary thresholds created cliffs (15.9% ROIC "fails", 16.0% "passes") that
outweighed actual quality differences. Now:

1. Exclusion: companies whose metrics are not meaningful (funds/trusts, banks,
   insurers, commodity producers) are flagged and not ranked.
2. Score: percentile rank of each metric within the eligible universe,
   weighted average (0..1). Percentiles are robust against outliers.
3. Qualification: the thresholds remain a minimum gate for portfolio candidates.
"""

from typing import Any, Dict, Optional

import pandas as pd

from src.thresholds import (
    AUSSCHLUSS,
    MINDEST_KRITERIEN,
    PFLICHT_KRITERIEN,
    SCORE_GEDECKELTE_KENNZAHLEN,
    SCORE_GEWICHTE,
    SCORE_NIEDRIGER_BESSER,
    SCORE_WACHSTUM_CAP,
)


def exclusion_reason(stammdaten: Optional[Dict[str, Any]]) -> Optional[str]:
    """Reason why a company does not belong in the universe, otherwise None."""
    stammdaten = stammdaten or {}
    quote_type = stammdaten.get('quoteType')
    if quote_type is None:
        return "Keine Stammdaten verfügbar"
    if quote_type not in AUSSCHLUSS['erlaubte_quote_types']:
        return f"Kein Einzelaktien-Titel ({quote_type})"
    sector = stammdaten.get('sector')
    industry = stammdaten.get('industry')
    if not sector and AUSSCHLUSS['ohne_sektor_ausschliessen']:
        return "Keine Sektorzuordnung (Fonds/Trust?)"
    if sector in AUSSCHLUSS['sektoren']:
        return f"Sektor ausgeschlossen: {sector}"
    if industry in AUSSCHLUSS['industrien']:
        return f"Industrie ausgeschlossen: {industry}"
    return None


def qualification_gap(result: Dict[str, Any]) -> Optional[str]:
    """Why an eligible company is not a portfolio candidate, otherwise None."""
    erfuellt = result.get('erfuellt_kriterien', {})
    missing = [kriterium for kriterium in PFLICHT_KRITERIEN if not erfuellt.get(kriterium)]
    if missing:
        return "Pflichtkriterium nicht erfüllt: " + ", ".join(missing)
    count = sum(bool(value) for value in erfuellt.values())
    if count < MINDEST_KRITERIEN:
        return f"Nur {count}/{len(erfuellt)} Kriterien erfüllt (min. {MINDEST_KRITERIEN})"
    return None


def _metric_value(result: Dict[str, Any], metric: str) -> Optional[float]:
    return result.get('kennzahlen', {}).get(metric, {}).get('wert')


def percentile_components(results: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, float]]:
    """Per company and metric: percentile rank in (0, 1]; missing values score 0."""
    names = list(results)
    if not names:
        return {}
    frame = pd.DataFrame(
        {metric: [_metric_value(results[name], metric) for name in names] for metric in SCORE_GEWICHTE},
        index=names,
        dtype=float,
    )
    for metric in SCORE_GEWICHTE:
        series = frame[metric]
        if metric in SCORE_GEDECKELTE_KENNZAHLEN:
            series = series.clip(upper=SCORE_WACHSTUM_CAP)
        frame[metric] = series.rank(
            pct=True, ascending=metric not in SCORE_NIEDRIGER_BESSER,
        ).fillna(0.0)
    return {name: {metric: float(frame.at[name, metric]) for metric in SCORE_GEWICHTE} for name in names}


def score_universe(results: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Annotate results in place with exclusion, score, qualification and rank."""
    eligible = {}
    for name, result in results.items():
        bewertung = result.setdefault('gesamtbewertung', {})
        reason = exclusion_reason(result.get('stammdaten'))
        result['ausschluss'] = reason
        if reason:
            bewertung.update(rank_score=0.0, score_komponenten={}, qualifiziert=False,
                             qualifikation=reason, rang=None)
        else:
            eligible[name] = result

    components = percentile_components(eligible)
    total_weight = sum(SCORE_GEWICHTE.values())
    for name, result in eligible.items():
        parts = components[name]
        score = sum(SCORE_GEWICHTE[metric] * parts[metric] for metric in parts) / total_weight
        gap = qualification_gap(result)
        result['gesamtbewertung'].update(
            rank_score=score, score_komponenten=parts, qualifiziert=gap is None,
            qualifikation=gap or "Qualifiziert", rang=None,
        )

    qualified = sorted(
        (name for name, result in eligible.items() if result['gesamtbewertung']['qualifiziert']),
        key=lambda name: results[name]['gesamtbewertung']['rank_score'],
        reverse=True,
    )
    for position, name in enumerate(qualified, 1):
        results[name]['gesamtbewertung']['rang'] = position
    return results


def sort_by_score(results: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Qualified first, then other eligible companies, then excluded; each by score."""
    def key(item):
        result = item[1]
        bewertung = result.get('gesamtbewertung', {})
        return (
            bool(bewertung.get('qualifiziert')),
            not result.get('ausschluss'),
            bewertung.get('rank_score') or 0.0,
        )

    return dict(sorted(results.items(), key=key, reverse=True))

