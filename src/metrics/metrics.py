from abc import ABC, abstractmethod
from math import isfinite
from statistics import mean, median
from typing import List, Tuple, Optional


def finite_number(value) -> Optional[float]:
    """Normalize provider scalars, rejecting missing and non-finite values."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if isfinite(number) else None


def statement_value(frame, labels, period) -> Optional[float]:
    """Use the first valid alias in this period; never borrow another year."""
    if period not in frame.columns:
        return None
    for label in labels:
        if label in frame.index:
            value = finite_number(frame.loc[label, period])
            if value is not None:
                return value
    return None


def total_debt(balance_sheet, period) -> Optional[float]:
    """Prefer the reported total; component aliases must not be added twice."""
    debt = statement_value(balance_sheet, ["Total Debt"], period)
    if debt is not None:
        return debt if debt >= 0 else None
    long_term = statement_value(
        balance_sheet, ["Long Term Debt", "Long Term Debt And Capital Lease Obligation"], period
    )
    current = statement_value(
        balance_sheet,
        ["Current Debt", "Current Debt And Capital Lease Obligation", "Short Term Debt", "Short Long Term Debt"],
        period,
    )
    # An absent component is unknown, not evidence of zero borrowings.
    if long_term is None or current is None or long_term < 0 or current < 0:
        return None
    return finite_number(long_term + current)


def free_cash_flow(cashflow, period) -> Optional[float]:
    """Reported FCF, otherwise operating cash flow less capital expenditure."""
    fcf = statement_value(cashflow, ['Free Cash Flow'], period)
    if fcf is None:
        ocf = statement_value(cashflow, ['Operating Cash Flow'], period)
        capex = statement_value(cashflow, ['Capital Expenditure'], period)
        if ocf is None or capex is None:
            return None
        # Providers report investment outflows either signed or unsigned.
        fcf = ocf - abs(capex)
    return finite_number(fcf)


# Sub-unit quotes (pence, cents, agorot); Yahoo reports market cap in the main unit.
_CURRENCY_MAIN_UNITS = {"GBX": "GBP", "ZAC": "ZAR", "ILA": "ILS"}


def normalize_currency(code) -> Optional[str]:
    """ISO main-unit currency code, e.g. 'GBp' -> 'GBP'; None if unknown."""
    if not isinstance(code, str) or not code.strip():
        return None
    upper = code.strip().upper()
    return _CURRENCY_MAIN_UNITS.get(upper, upper)


def is_annual_pair(current, previous) -> bool:
    """Allow 52/53-week fiscal years, but not quarters or missing whole years."""
    return 350 <= (current - previous).days <= 380


def previous_annual_period(frame, period):
    return next(
        (date for date in sorted(frame.columns, reverse=True) if is_annual_pair(period, date)),
        None,
    )


def _annual_growth_rates(values, *, allow_losses=False) -> List[float]:
    """Valid adjacent annual changes, newest first.

    Percentage growth from a zero/negative base is not economically comparable.
    Missing observations must not create a synthetic multi-year growth rate.
    """
    values = values.sort_index(ascending=False)
    rates = []
    for index in range(len(values) - 1):
        if not is_annual_pair(values.index[index], values.index[index + 1]):
            continue
        current = finite_number(values.iloc[index])
        previous = finite_number(values.iloc[index + 1])
        if current is None or previous is None or previous <= 0:
            continue
        if current < 0 and not allow_losses:
            continue
        rate = finite_number((current - previous) / previous)
        if rate is not None:
            rates.append(rate)
    return rates


def average_annual_growth(values, *, allow_losses=False) -> Optional[float]:
    """Arithmetic mean of valid adjacent annual changes, not CAGR."""
    rates = _annual_growth_rates(values, allow_losses=allow_losses)
    return finite_number(mean(rates)) if rates else None


def median_annual_growth(values, *, allow_losses=False) -> Optional[float]:
    """Median of valid adjacent annual changes.

    Robust against a single recovery year (e.g. +266% after a weak base year),
    and - unlike CAGR - still defined when the latest value is a loss.
    """
    rates = _annual_growth_rates(values, allow_losses=allow_losses)
    return finite_number(median(rates)) if rates else None


def cagr_growth(values) -> Optional[float]:
    """Compound annual growth over the most recent unbroken annual run.

    The run consists of consecutive fiscal years with finite values; all
    observations except the newest must be positive (valid base), the newest
    may fall to zero. Gaps are never bridged: if the newest year is unusable,
    the most recent older run with at least two observations is used.
    """
    values = values.sort_index(ascending=False)
    dates = list(values.index)
    numbers = [finite_number(value) for value in values]
    for end in range(len(numbers)):
        latest = numbers[end]
        if latest is None or latest < 0:
            continue
        start = end
        while (start + 1 < len(numbers)
               and is_annual_pair(dates[start], dates[start + 1])
               and numbers[start + 1] is not None and numbers[start + 1] > 0):
            start += 1
        if start > end:
            years = start - end
            return finite_number((latest / numbers[start]) ** (1 / years) - 1)
    return None


class MetricCalculator(ABC):
    @abstractmethod
    def calculate(self, ticker) -> Tuple[Optional[float], str]:
        """Abstract method to calculate the metric."""
        pass

    @abstractmethod
    def classify(self, value: float) -> str:
        """Abstract method to evaluate the metric."""
        pass