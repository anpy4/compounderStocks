"""Exercise the dependency path that triggered the pandas warning, offline."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest
from yfinance.scrapers.fundamentals import Financials


@pytest.mark.filterwarnings("error")
@pytest.mark.parametrize("timescale, prefix", [
    ("yearly", "annual"),
    ("quarterly", "quarterly"),
    ("trailing", "trailing"),
])
def test_fundamentals_time_series_has_no_pandas_deprecation_warning(timescale, prefix):
    date = pd.Timestamp("2024-12-31")
    response = {"timeseries": {"result": [{
        "meta": {},
        "timestamp": [int(date.timestamp())],
        f"{prefix}TotalRevenue": [{
            "asOfDate": "2024-12-31", "reportedValue": {"raw": 100.0},
        }],
    }]}}
    data = Mock()
    data.cache_get.return_value = SimpleNamespace(text=json.dumps(response))
    financials = Financials(data, "TEST")

    result = financials._get_financials_time_series(timescale, ["TotalRevenue"])

    assert result.loc["TotalRevenue", date] == 100.0
    data.cache_get.assert_called_once()
    assert "period2=" in data.cache_get.call_args.kwargs["url"]


def test_income_statement_falls_back_to_data_id_v2_codes():
    """Since Dec 2026 Yahoo leaves TotalRevenue/EPS/average shares empty under
    their legacy names and only serves them as dataIdV2 codes. Without the
    fallback (yfinance < 1.9) FCF margin, revenue and EPS growth become null.
    """
    dates = [pd.Timestamp("2025-06-30"), pd.Timestamp("2024-06-30")]

    def legacy_empty(key):
        return {"meta": {"type": [f"annual{key}"]}}

    def v2_series(code, values):
        type_name = f"{code}_12M"
        return {
            "meta": {"type": [type_name]},
            "timestamp": [int(d.timestamp()) for d in dates],
            type_name: [
                {"dataIdV2": code, "asOfDate": d.strftime("%Y-%m-%d"), "periodType": "12M",
                 "restatedValue": {"raw": v}}
                for d, v in zip(dates, values)
            ],
        }

    response = {"timeseries": {"result": [
        {
            "meta": {"type": ["annualOperatingIncome"]},
            "timestamp": [int(d.timestamp()) for d in dates],
            "annualOperatingIncome": [
                {"asOfDate": d.strftime("%Y-%m-%d"), "reportedValue": {"raw": v}}
                for d, v in zip(dates, [40.0, 30.0])
            ],
        },
        legacy_empty("TotalRevenue"),
        legacy_empty("DilutedEPS"),
        legacy_empty("DilutedAverageShares"),
        v2_series("EQ2CG", [120.0, 100.0]),  # TotalRevenue
        v2_series("EQ4P8", [2.4, 2.0]),      # DilutedEPS
        v2_series("EQAFC", [50.0, 50.0]),    # DilutedAverageShares
    ]}}
    data = Mock()
    data.fundamentals_use_chunked = False
    data.cache_get.return_value = SimpleNamespace(text=json.dumps(response))

    income = Financials(data, "TEST").get_income_time_series("yearly")

    assert income.loc["TotalRevenue", dates[0]] == 120.0
    assert income.loc["DilutedEPS", dates[1]] == 2.0
    assert income.loc["DilutedAverageShares", dates[0]] == 50.0
    assert income.loc["OperatingIncome", dates[0]] == 40.0


