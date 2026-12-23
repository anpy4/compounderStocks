from typing import Callable, Optional, Tuple

from src.metrics.metrics import MetricCalculator, finite_number, free_cash_flow, normalize_currency
from src.thresholds import SCHWELLENWERTE

FxRate = Callable[[str, str], Optional[float]]


class FCFYieldCalculator(MetricCalculator):
    """Latest annual free cash flow / current market capitalisation.

    The only valuation measure in the screen: quality bought at any price
    tends to disappoint. Statement and market values are converted into the
    same currency first (reporting currency -> trading currency).
    """

    def __init__(self, fx_rate: Optional[FxRate] = None):
        if fx_rate is None:
            from src.metrics.fx import yahoo_fx_rate  # network access only when needed
            fx_rate = yahoo_fx_rate
        self._fx_rate = fx_rate

    def calculate(self, ticker) -> Tuple[Optional[float], str]:
        try:
            try:
                info = ticker.info or {}
            except Exception:
                return None, "Marktdaten nicht verfügbar"

            market_cap = finite_number(info.get('marketCap'))
            if market_cap is None or market_cap <= 0:
                return None, "Marktkapitalisierung nicht verfügbar"

            trading = normalize_currency(info.get('currency'))
            reporting = normalize_currency(info.get('financialCurrency'))
            if trading is None or reporting is None:
                return None, "Handels- oder Berichtswährung unbekannt"

            cashflow = ticker.cashflow
            if cashflow.empty:
                return None, "Keine Cashflow-Daten verfügbar"
            fcf = free_cash_flow(cashflow, max(cashflow.columns))
            if fcf is None:
                return None, "Free Cash Flow nicht berechenbar"

            rate = 1.0 if reporting == trading else finite_number(self._fx_rate(reporting, trading))
            if rate is None or rate <= 0:
                return None, f"Wechselkurs {reporting}/{trading} nicht verfügbar"

            fcf_yield = finite_number(fcf * rate / market_cap)
            if fcf_yield is None:
                return None, "FCF-Rendite nicht berechenbar"
            return fcf_yield, self.classify(fcf_yield)
        except Exception as e:
            return None, f"Fehler bei FCF-Rendite-Berechnung: {str(e)}"

    def classify(self, value: float) -> str:
        if value >= SCHWELLENWERTE['FCF_Yield_gut']:
            return "Günstig"
        elif value >= SCHWELLENWERTE['FCF_Yield_min']:
            return "Fair"
        else:
            return "Teuer"

