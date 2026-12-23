import json
from datetime import datetime
from pathlib import Path

from src.analysis import analyze_batch
from src.portfolio import DEFAULT_HOLDINGS_FILE, load_holdings, print_portfolio, select_portfolio
from src.symbols import extract_all_tickers


DEFAULT_RESULTS_PREFIX = Path(__file__).resolve().parents[1] / "compounder_analysis" / "results"
DEFAULT_PORTFOLIO_PREFIX = Path(__file__).resolve().parents[1] / "compounder_analysis" / "portfolio"


def main():
    tickers = extract_all_tickers()

    print(f"Gefundene Ticker: {len(tickers)}")
    sorted_results = analyze_batch(tickers)
    filename = _store_results_to_json(sorted_results, DEFAULT_RESULTS_PREFIX)
    print(f"Ergebnisse gespeichert: {filename}")
    build_portfolio(sorted_results)


def build_portfolio(results, holdings_file: str | Path = DEFAULT_HOLDINGS_FILE) -> Path:
    """Select the target portfolio against current holdings and save it.

    The saved portfolio files double as a forward test: compare each year's
    selection with a benchmark (e.g. MSCI World Quality ETF).
    """
    holdings = load_holdings(Path(holdings_file))
    if not holdings:
        print(f"Kein Bestand gefunden ({holdings_file}) – Vorschlag für ein neues Portfolio.")
    portfolio = select_portfolio(results, holdings)
    portfolio['erstellt'] = datetime.now().isoformat(timespec="seconds")
    portfolio['bestand'] = holdings
    print_portfolio(portfolio)
    filename = _store_results_to_json(portfolio, DEFAULT_PORTFOLIO_PREFIX)
    print(f"Portfolio-Vorschlag gespeichert: {filename}")
    return filename


def _store_results_to_json(results, filename_prefix: str | Path) -> Path:
    """Write timestamped JSON, creating missing parent directories as needed."""
    current_datetime = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = Path(f"{filename_prefix}_{current_datetime}.json")
    filename.parent.mkdir(parents=True, exist_ok=True)
    with filename.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=4, ensure_ascii=False)
    return filename

if __name__ == "__main__":

    main()