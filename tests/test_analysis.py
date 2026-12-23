"""Offline integration checks for the calculator results consumed by screening."""

from types import SimpleNamespace

import pandas as pd
import pytest

import src.analysis as analysis_module
from src.analysis import (
    _analyze_compounder,
    _calculate_average_performance,
    _normalize_for_ranking,
)


def test_all_seven_metrics_contribute_to_screening():
    dates = pd.to_datetime(["2024-12-31", "2023-12-31", "2022-12-31"])

    def frame(rows):
        return pd.DataFrame.from_dict(rows, orient="index", columns=dates)

    company = SimpleNamespace(
        ticker="TEST",
        info={
            "returnOnEquity": 0.2, "longName": "Test AG", "quoteType": "EQUITY",
            "sector": "Technology", "industry": "Software - Application", "country": "Germany",
            "marketCap": 200, "currency": "EUR", "financialCurrency": "USD",
        },
        financials=frame({
            "Operating Income": [32, 28, 24],
            "Pretax Income": [32, 28, 24],
            "Tax Provision": [8, 7, 6],
            "Total Revenue": [100, 80, 64],
            "Diluted EPS": [2.88, 2.4, 2.0],
        }),
        balance_sheet=frame({
            "Stockholders Equity": [100, 80, 70],
            "Total Debt": [60, 50, 40],
            "Long Term Debt": [40, 30, 20],
            "Current Debt": [20, 20, 20],
            "Cash And Cash Equivalents": [30, 20, 10],
        }),
        cashflow=frame({"Free Cash Flow": [12, 10, 8]}),
    )
    fx_calls = []

    def fx_rate(source, target):
        fx_calls.append((source, target))
        return 0.9

    result = _analyze_compounder(company, fx_rate=fx_rate)
    expected = {
        "ROE": 0.2, "ROIC": 0.2, "FCF_Margin": 0.12,
        "Revenue_Growth": 0.25, "EPS_Growth": 0.2, "Debt_to_Equity": 0.6,
        # USD 12 FCF -> EUR 10.8, market cap EUR 200
        "FCF_Yield": 0.054,
    }
    assert result["symbol"] == "TEST"
    assert fx_calls == [("USD", "EUR")]
    for metric, value in expected.items():
        assert result["kennzahlen"][metric]["wert"] == pytest.approx(value)
    assert all(result["erfuellt_kriterien"].values())
    assert len(result["erfuellt_kriterien"]) == 7
    assert result["stammdaten"] == {
        "name": "Test AG", "quoteType": "EQUITY", "sector": "Technology",
        "industry": "Software - Application", "country": "Germany",
        "currency": "EUR", "financialCurrency": "USD", "marketCap": 200.0,
    }
    summary = result["gesamtbewertung"]
    assert summary["erfuellte_kriterien"] == 7
    assert summary["gesamtkriterien"] == 7
    assert summary["erfolgsquote"] == 1
    assert summary["compounder_qualitaet"] == "Exzellenter Compounder"
    expected_performance = (
        0.2 / 0.6 + 0.2 / 0.6 + 0.12 / 0.5 + 0.25 / 0.5 + 0.2 / 0.5 + 0.6 + 0.054 / 0.1
    ) / 7
    assert summary["durchschnittliche_performance"] == pytest.approx(expected_performance)
    # Ranking is relative to the universe and assigned in analyze_batch.
    assert summary["rank_score"] is None


def test_debt_criterion_maps_to_the_actual_metric_name():
    results = {
        "kennzahlen": {"Debt_to_Equity": {"wert": 0.6}},
        "erfuellt_kriterien": {"Debt_Equity_ok": True},
    }
    assert _calculate_average_performance(results) == pytest.approx(0.6)


def test_explicit_zero_debt_gets_best_leverage_ranking_not_worst():
    assert _normalize_for_ranking("Debt_to_Equity", 0.0) == 1.0
    assert _normalize_for_ranking("Debt_to_Equity", None) == 0.0
    assert _normalize_for_ranking("ROE", 0.0) == 0.0


def test_missing_financials_do_not_satisfy_any_screening_criteria():
    company = SimpleNamespace(ticker="EMPTY", info={}, financials=pd.DataFrame(),
                              balance_sheet=pd.DataFrame(), cashflow=pd.DataFrame())
    result = _analyze_compounder(company)
    assert not any(result["erfuellt_kriterien"].values())
    assert all(data["wert"] is None for data in result["kennzahlen"].values())
    assert all(value is None for value in result["stammdaten"].values())
    assert result["gesamtbewertung"]["rank_score"] is None
    assert result["gesamtbewertung"]["durchschnittliche_performance"] == 0


def test_failed_info_endpoint_yields_empty_master_data_not_an_error():
    class Company:
        ticker = "FAIL"
        financials = balance_sheet = cashflow = pd.DataFrame()

        @property
        def info(self):
            raise RuntimeError("Info endpoint unavailable")

    result = _analyze_compounder(Company())
    assert all(value is None for value in result["stammdaten"].values())
    assert result["kennzahlen"]["FCF_Yield"]["wert"] is None


def test_analyze_batch_scores_relative_to_universe_and_sorts(monkeypatch):
    def fake_result(symbol, roic, sector="Technology", industry="Software - Application"):
        return {
            "symbol": symbol,
            "stammdaten": {"quoteType": "EQUITY", "sector": sector, "industry": industry},
            "kennzahlen": {"ROIC": {"wert": roic}},
            "erfuellt_kriterien": {"ROIC_min": True, **{f"K{i}": True for i in range(6)}},
            "gesamtbewertung": {"erfuellte_kriterien": 7, "rank_score": None},
        }

    fakes = {
        "LOW": fake_result("LOW", 0.2),
        "GOLD": fake_result("GOLD", 0.9, "Basic Materials", "Gold"),
        "HIGH": fake_result("HIGH", 0.5),
    }
    monkeypatch.setattr(analysis_module, "_analyze_one", lambda symbol, print_results: fakes[symbol])

    results = analysis_module.analyze_batch({"Low AG": "LOW", "Gold Mine": "GOLD", "High AG": "HIGH"})

    assert list(results) == ["High AG", "Low AG", "Gold Mine"]
    assert results["High AG"]["gesamtbewertung"]["rang"] == 1
    assert results["Gold Mine"]["ausschluss"] == "Industrie ausgeschlossen: Gold"
    assert results["Gold Mine"]["gesamtbewertung"]["rank_score"] == 0.0
