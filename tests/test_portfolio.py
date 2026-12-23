"""Portfolio construction: caps, buffer rule, holdings handling."""

import json

import pytest

from src.portfolio import latest_results_file, load_holdings, select_portfolio


def candidate(symbol, score, sector="Technology", industry="Software - Application", qualified=True,
              ausschluss=None, qualifikation=None):
    return {
        "symbol": symbol,
        "ausschluss": ausschluss,
        "stammdaten": {"sector": sector, "industry": industry},
        "gesamtbewertung": {"qualifiziert": qualified, "rank_score": score,
                            "qualifikation": qualifikation},
    }


def diversified_universe(count=30):
    """Scores descending with name index; every company in its own sector and industry."""
    return {f"C{i:02d}": candidate(f"S{i:02d}", 1 - i / 100, f"Sector {i}", f"Industry {i}")
            for i in range(count)}


def names(portfolio, aktion=None):
    return [p["name"] for p in portfolio["portfolio"] if aktion is None or p["aktion"] == aktion]


def test_new_portfolio_takes_top_n_with_equal_weights():
    portfolio = select_portfolio(diversified_universe(), anzahl=10)
    assert names(portfolio) == [f"C{i:02d}" for i in range(10)]
    assert all(p["aktion"] == "kaufen" for p in portfolio["portfolio"])
    assert sum(p["gewicht"] for p in portfolio["portfolio"]) == pytest.approx(1.0)
    assert [p["rang"] for p in portfolio["portfolio"]] == list(range(1, 11))


def test_industry_cap_limits_semiconductors():
    results = {f"Semi{i}": candidate(f"SEMI{i}", 0.99 - i / 100, "Technology", "Semiconductors") for i in range(4)}
    results.update({f"Other{i}": candidate(f"O{i}", 0.5 - i / 100, f"Sector {i}", f"Industry {i}") for i in range(10)})
    portfolio = select_portfolio(results, anzahl=10, max_pro_sektor=5, max_pro_industrie=2)
    assert [n for n in names(portfolio) if n.startswith("Semi")] == ["Semi0", "Semi1"]
    assert [p["name"] for p in portfolio["uebersprungen"]] == ["Semi2", "Semi3"]
    assert len(portfolio["portfolio"]) == 10


def test_sector_cap_spans_different_industries():
    industries = ["Semiconductors", "Software - Application", "Software - Infrastructure", "Computer Hardware"]
    results = {f"Tech{i}": candidate(f"T{i}", 0.99 - i / 100, "Technology", industry)
               for i, industry in enumerate(industries)}
    results.update({f"Other{i}": candidate(f"O{i}", 0.5 - i / 100, f"Sector {i}", f"Industry {i}") for i in range(10)})
    portfolio = select_portfolio(results, anzahl=10, max_pro_sektor=3, max_pro_industrie=2)
    assert sum(n.startswith("Tech") for n in names(portfolio)) == 3
    assert portfolio["sektoren"]["Technology"] == 3


def test_buffer_rule_keeps_holding_within_hold_rank():
    portfolio = select_portfolio(diversified_universe(), holdings=["C14"], anzahl=10, halte_rang=25)
    assert names(portfolio, "halten") == ["C14"]
    assert names(portfolio, "kaufen") == [f"C{i:02d}" for i in range(9)]
    assert portfolio["verkaufen"] == []


def test_holding_below_hold_rank_is_sold():
    portfolio = select_portfolio(diversified_universe(), holdings=["C26"], anzahl=10, halte_rang=25)
    assert portfolio["verkaufen"][0]["name"] == "C26"
    assert portfolio["verkaufen"][0]["grund"] == "Rang 27 > Halte-Rang 25"
    assert "C26" not in names(portfolio)


def test_unqualified_excluded_and_unknown_holdings_are_sold_with_reason():
    results = diversified_universe(12)
    results["Weak"] = candidate("WEAK", 0.99, qualified=False, qualifikation="Nur 3/7 Kriterien erfüllt (min. 5)")
    results["Miner"] = candidate("GOLD", 0.0, qualified=False, ausschluss="Industrie ausgeschlossen: Gold")
    portfolio = select_portfolio(results, holdings=["Weak", "Miner", "DELISTED"], anzahl=10)
    reasons = {p["name"]: p["grund"] for p in portfolio["verkaufen"]}
    assert reasons == {
        "DELISTED": "Nicht im Analyse-Universum",
        "Weak": "Nur 3/7 Kriterien erfüllt (min. 5)",
        "Miner": "Industrie ausgeschlossen: Gold",
    }
    assert names(portfolio) == [f"C{i:02d}" for i in range(10)]


def test_holdings_match_symbols_case_insensitively_and_ignore_duplicates():
    portfolio = select_portfolio(diversified_universe(), holdings=["s03", "C03", "S03"], anzahl=10)
    assert names(portfolio, "halten") == ["C03"]
    assert len(portfolio["portfolio"]) == 10


def test_holdings_violating_caps_are_reduced_starting_with_the_weakest():
    results = {f"Semi{i}": candidate(f"SEMI{i}", 0.9 - i / 100, "Technology", "Semiconductors") for i in range(3)}
    results.update(diversified_universe(10))
    portfolio = select_portfolio(results, holdings=["Semi0", "Semi1", "Semi2"], anzahl=10, max_pro_industrie=2)
    assert names(portfolio, "halten") == ["Semi0", "Semi1"]
    assert portfolio["verkaufen"][0]["name"] == "Semi2"
    assert portfolio["verkaufen"][0]["grund"] == "Sektor-/Industrie-Obergrenze"


def test_too_few_candidates_produces_a_hint():
    portfolio = select_portfolio(diversified_universe(4), anzahl=10)
    assert len(portfolio["portfolio"]) == 4
    assert portfolio["portfolio"][0]["gewicht"] == pytest.approx(0.25)
    assert "Nur 4 von 10" in portfolio["hinweise"][0]


@pytest.mark.parametrize("content, expected", [
    (["NVD.F", " Visa ", "", 5], ["NVD.F", "Visa"]),
    ({"positionen": ["ASML"]}, ["ASML"]),
    ({}, []),
])
def test_load_holdings_formats(tmp_path, content, expected):
    path = tmp_path / "holdings.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    assert load_holdings(path) == expected


def test_missing_holdings_file_means_no_holdings(tmp_path):
    assert load_holdings(tmp_path / "missing.json") == []


def test_invalid_holdings_format_is_rejected(tmp_path):
    path = tmp_path / "holdings.json"
    path.write_text(json.dumps({"positionen": "NVD.F"}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_holdings(path)


def test_latest_results_file_ignores_portfolio_files(tmp_path):
    for name in ["results_20251112_162918.json", "results_20261024_234217.json",
                 "portfolio_20261113_090000.json"]:
        (tmp_path / name).write_text("{}", encoding="utf-8")
    assert latest_results_file(tmp_path).name == "results_20261024_234217.json"


def test_latest_results_file_requires_a_result(tmp_path):
    with pytest.raises(FileNotFoundError):
        latest_results_file(tmp_path)

