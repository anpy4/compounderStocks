"""Listing selection: prefer liquid home-exchange quotes over secondary listings."""

import pytest

from src.symbols import _is_secondary_listing, extract_yahoo_symbol


def stock(country, *symbols, name="Test"):
    return {"name": name, "country": country, "symbols": [{"yahoo": symbol} for symbol in symbols]}


@pytest.mark.parametrize("pyticker, expected", [
    # Stale Frankfurt quote (LAR.F) must not win over the primary US listing.
    (stock("United States", "LAR.F", "LRCX", "0JT5.L"), "LRCX"),
    (stock("United Kingdom", "ZEG.F", "AZN", "ZEGA.F", "AZNCF", "AZN.L"), "AZN.L"),
    (stock("Netherlands", "ASME.F", "ASML", "ASML.AS"), "ASML.AS"),
    (stock("Sweden", "E3G1.F", "EVVTY", "EVO.ST"), "EVO.ST"),
    (stock("China", "9PDA.F", "PDD"), "PDD"),
    # Wrong country in the source data: LSE order-book code is skipped, US listing used.
    (stock("United Kingdom", "LIN.F", "LIN", "0M2B.L"), "LIN"),
    # OTC quotes (…F/…Y, -PK) are skipped in favour of the exchange listing.
    (stock("United States", "GOS.F", "GS-PK", "GS"), "GS"),
    (stock("United States", "UMGNF", "0UMG.L", "0VD.F", "UMG.AS"), "UMG.AS"),
    # German stocks: Xetra if known, otherwise Frankfurt - never a US OTC ADR.
    (stock("Germany", "SAP.F", "SAPGF", "SAP"), "SAP.F"),
    (stock("Germany", "G24.F", "SCOTF", "G24.DE"), "G24.DE"),
    # Only secondary listings available: keep the old behaviour (first symbol).
    (stock("Finland", "KC4.F", "KNYJF", "KNYJY", "0II2.L"), "KC4.F"),
    (stock("Belgium", "AVHNF", "AVHNY"), "AVHNF"),
    (stock(None, "ABC.F"), "ABC.F"),
])
def test_most_reliable_listing_is_selected(pyticker, expected):
    assert extract_yahoo_symbol(pyticker) == expected


@pytest.mark.parametrize("symbols", [None, [], [{"google": "X"}]])
def test_missing_symbols_return_none(symbols, capsys):
    assert extract_yahoo_symbol({"name": "Nameless", "symbols": symbols}) is None
    assert "Nameless" in capsys.readouterr().out


@pytest.mark.parametrize("symbol, secondary", [
    ("0M2B.L", True), ("0Q0Y.L", True), ("AZN.L", False), ("DPLM.L", False),
    ("AEGOF", True), ("UNVGY", True), ("GS-PK", True), ("0P0000KQL0", True),
    ("LRCX", False), ("GOOGL", False), ("META", False), ("SAP.F", False),
])
def test_secondary_listing_detection(symbol, secondary):
    assert _is_secondary_listing(symbol) is secondary

