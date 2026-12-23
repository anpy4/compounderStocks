"""Universe exclusion, percentile scoring, qualification gate and ordering."""

import pytest

from src.scoring import (
    exclusion_reason,
    percentile_components,
    qualification_gap,
    score_universe,
    sort_by_score,
)
from src.thresholds import MINDEST_KRITERIEN, SCORE_GEWICHTE, SCORE_WACHSTUM_CAP

ALL_CRITERIA = ["ROE_min", "ROIC_min", "FCF_Margin_min", "Revenue_Growth_min",
                "EPS_Growth_min", "Debt_Equity_ok", "FCF_Yield_min"]


def company(*, sector="Technology", industry="Software - Application", quote_type="EQUITY",
            failed=(), **metrics):
    return {
        "stammdaten": {"quoteType": quote_type, "sector": sector, "industry": industry},
        "kennzahlen": {name: {"wert": value} for name, value in metrics.items()},
        "erfuellt_kriterien": {criterion: criterion not in failed for criterion in ALL_CRITERIA},
        "gesamtbewertung": {},
    }


@pytest.mark.parametrize("stammdaten, reason", [
    (None, "Keine Stammdaten verfügbar"),
    ({"quoteType": "ETF", "sector": "Technology"}, "Kein Einzelaktien-Titel (ETF)"),
    ({"quoteType": "EQUITY", "sector": None}, "Keine Sektorzuordnung (Fonds/Trust?)"),
    ({"quoteType": "EQUITY", "sector": "Energy", "industry": "Oil & Gas Integrated"}, "Sektor ausgeschlossen: Energy"),
    ({"quoteType": "EQUITY", "sector": "Basic Materials", "industry": "Gold"}, "Industrie ausgeschlossen: Gold"),
    ({"quoteType": "EQUITY", "sector": "Financial Services", "industry": "Insurance - Property & Casualty"},
     "Industrie ausgeschlossen: Insurance - Property & Casualty"),
    ({"quoteType": "EQUITY", "sector": "Financial Services", "industry": "Banks - Diversified"},
     "Industrie ausgeschlossen: Banks - Diversified"),
])
def test_companies_with_meaningless_metrics_are_excluded(stammdaten, reason):
    assert exclusion_reason(stammdaten) == reason


@pytest.mark.parametrize("industry", ["Credit Services", "Financial Data & Stock Exchanges", "Specialty Chemicals"])
def test_capital_light_financials_and_chemicals_stay_in_the_universe(industry):
    # Visa/Mastercard, Deutsche Börse and Linde-like businesses must not be dropped by sector.
    sector = "Basic Materials" if industry == "Specialty Chemicals" else "Financial Services"
    assert exclusion_reason({"quoteType": "EQUITY", "sector": sector, "industry": industry}) is None


def test_percentiles_reward_high_returns_and_low_leverage_and_score_missing_as_worst():
    components = percentile_components({
        "A": company(ROIC=0.30, Debt_to_Equity=0.1),
        "B": company(ROIC=0.20, Debt_to_Equity=0.5),
        "C": company(ROIC=None, Debt_to_Equity=None),
    })
    assert components["A"]["ROIC"] == 1.0
    assert components["B"]["ROIC"] == 0.5
    assert components["C"]["ROIC"] == 0.0
    assert components["A"]["Debt_to_Equity"] == 1.0
    assert components["B"]["Debt_to_Equity"] == 0.5
    assert components["C"]["Debt_to_Equity"] == 0.0


def test_growth_above_cap_is_not_rewarded_further():
    components = percentile_components({
        "Recovery": company(EPS_Growth=2.66),
        "Steady": company(EPS_Growth=SCORE_WACHSTUM_CAP + 0.01),
        "Slow": company(EPS_Growth=0.05),
    })
    assert components["Recovery"]["EPS_Growth"] == components["Steady"]["EPS_Growth"]
    assert components["Slow"]["EPS_Growth"] < components["Steady"]["EPS_Growth"]


def test_best_in_every_metric_scores_one_and_score_is_bounded():
    best = {metric: 1.0 for metric in SCORE_GEWICHTE}
    best["Debt_to_Equity"] = 0.0
    worst = {metric: 0.01 for metric in SCORE_GEWICHTE}
    worst["Debt_to_Equity"] = 2.0
    results = score_universe({"Best": company(**best), "Worst": company(**worst)})
    assert results["Best"]["gesamtbewertung"]["rank_score"] == pytest.approx(1.0)
    assert 0 < results["Worst"]["gesamtbewertung"]["rank_score"] < 1


def test_excluded_companies_do_not_distort_the_universe():
    eligible = {"A": company(ROIC=0.3), "B": company(ROIC=0.2)}
    alone = score_universe({name: {**data, "gesamtbewertung": {}} for name, data in eligible.items()})
    with_trust = score_universe({
        **{name: {**data, "gesamtbewertung": {}} for name, data in eligible.items()},
        "Trust": company(sector=None, ROIC=9.9),
    })
    for name in eligible:
        assert with_trust[name]["gesamtbewertung"]["rank_score"] == alone[name]["gesamtbewertung"]["rank_score"]
    trust = with_trust["Trust"]
    assert trust["ausschluss"] == "Keine Sektorzuordnung (Fonds/Trust?)"
    assert trust["gesamtbewertung"]["rank_score"] == 0.0
    assert trust["gesamtbewertung"]["qualifiziert"] is False


def test_roic_is_mandatory_for_qualification():
    assert qualification_gap(company(failed={"ROIC_min"})) == "Pflichtkriterium nicht erfüllt: ROIC_min"


def test_minimum_number_of_criteria_is_required():
    too_many_failures = set(ALL_CRITERIA[2:2 + len(ALL_CRITERIA) - MINDEST_KRITERIEN + 1])
    assert "ROIC_min" not in too_many_failures
    assert qualification_gap(company(failed=too_many_failures)).startswith("Nur ")
    allowed_failures = set(list(too_many_failures)[:-1])
    assert qualification_gap(company(failed=allowed_failures)) is None


def test_qualified_companies_get_consecutive_ranks_by_score():
    results = score_universe({
        "Mid": company(ROIC=0.2),
        "Unqualified": company(ROIC=0.9, failed={"ROIC_min"}),
        "Top": company(ROIC=0.3),
    })
    assert results["Top"]["gesamtbewertung"]["rang"] == 1
    assert results["Mid"]["gesamtbewertung"]["rang"] == 2
    assert results["Unqualified"]["gesamtbewertung"]["rang"] is None
    assert results["Unqualified"]["gesamtbewertung"]["qualifiziert"] is False


def test_sort_puts_qualified_first_then_eligible_then_excluded():
    results = sort_by_score(score_universe({
        "Excluded": company(sector="Energy", ROIC=0.9),
        "Unqualified": company(ROIC=0.8, failed={"ROIC_min"}),
        "Qualified low": company(ROIC=0.1),
        "Qualified high": company(ROIC=0.5),
    }))
    assert list(results) == ["Qualified high", "Qualified low", "Unqualified", "Excluded"]

