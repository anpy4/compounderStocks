import re

from pytickersymbols import PyTickerSymbols
from typing import Dict, Any, Optional


# countries = stock_data.get_all_countries()
# indices = stock_data.get_all_indices()
# industries = stock_data.get_all_industries()


def extract_all_tickers() -> Dict[str, str]:
    """Company name -> Yahoo symbol for all members of the configured indices."""
    indexes = [
        "AEX",
        "BEL 20",
        "CAC 40",
        "DAX",
        "DOW JONES",
        "FTSE 100",
        "IBEX 35",
        "MDAX",
        "NASDAQ 100",
        "OMX Helsinki 15",
        "OMX Helsinki 25",
        "OMX Stockholm 30",
        "S & P 100",
        "S & P 500",
        "SDAX",
        "SMI",
        "TECDAX",
        # "MOEX", no russia
    ]
    all_tickers = {}
    for index in indexes:
        tickers = extract_index_members(index)
        all_tickers.update(tickers)

    return all_tickers

def extract_index_members(index_name: str) -> Dict[str, str]:
    stock_data = PyTickerSymbols()
    stocks_in_index = stock_data.get_stocks_by_index(index_name)
    yahoo_tickers = {}
    for stock in stocks_in_index:
        name = extract_ticker_name(stock)
        yahoo_symbol = extract_yahoo_symbol(stock)
        if yahoo_symbol:
            yahoo_tickers[name] = yahoo_symbol
    return yahoo_tickers

def extract_ticker_name(pyticker: Dict[str, Any]) -> Optional[str]:
    return pyticker.get("name")


# Bevorzugte Yahoo-Suffixe je Sitzland (Heimatbörse zuerst). "" = US-Listing ohne Suffix.
# Frankfurt-Zweitlistings (.F) ausländischer Aktien werden oft kaum gehandelt; ihr Kurs
# kann veraltet sein (z. B. LAR.F: 12,30 EUR statt ~225 USD bei LRCX) und verfälscht
# dann Marktkapitalisierung und FCF-Rendite. Die Abschlusszahlen sind davon unabhängig.
BOERSEN_PRAEFERENZ = {
    "United States": [""],
    "United Kingdom": [".L"],
    "Isle of Man": [".L"],
    "Guernsey": [".L"],
    "Netherlands": [".AS"],
    "Belgium": [".BR"],
    "Spain": [".MC"],
    "Finland": [".HE"],
    "Sweden": [".ST"],
    "Germany": [".DE", ".F"],
    "China": [""],  # US-ADR statt Frankfurt
}


def _suffix(symbol: str) -> str:
    return "." + symbol.rsplit(".", 1)[1] if "." in symbol else ""


def _is_secondary_listing(symbol: str) -> bool:
    """Thinly traded secondary quotes that should never be preferred.

    * LSE International Order Book codes like ``0M2B.L`` (Linde) or ``0Q0Y.L``
    * US OTC quotes: 5-letter codes ending in F/Y (``AEGOF``, ``UNVGY``) or ``-PK``
    * Morningstar identifiers such as ``0P0000KQL0``
    """
    base = symbol.rsplit(".", 1)[0] if "." in symbol else symbol
    if _suffix(symbol) == ".L" and re.fullmatch(r"0[A-Z0-9]{3}", base):
        return True
    if _suffix(symbol) == "":
        return (base.endswith("-PK") or base.startswith("0P")
                or (len(base) == 5 and base.isalpha() and base[-1] in "FY"))
    return False


def extract_yahoo_symbol(pyticker: Dict[str, Any]) -> Optional[str]:
    """Yahoo symbol of the most reliable listing.

    Order: home exchange of the country -> US primary listing/ADR -> any other
    regular listing -> Frankfurt -> first symbol (if only secondaries exist).
    """
    symbols = [entry.get("yahoo") for entry in pyticker.get("symbols") or [] if entry.get("yahoo")]
    if not symbols:
        print("No symbols found for ticker:", pyticker.get("name"))
        return None
    regular = [symbol for symbol in symbols if not _is_secondary_listing(symbol)]
    preferences = BOERSEN_PRAEFERENZ.get(pyticker.get("country"), []) + [""]
    for suffix in preferences:
        for symbol in regular:
            if _suffix(symbol) == suffix:
                return symbol
    for symbol in regular:
        if _suffix(symbol) != ".F":
            return symbol
    return regular[0] if regular else symbols[0]


if __name__ == "__main__":
    tickers = extract_index_members("DAX")

    # tickers = extract_all_tickers()
    print(tickers)