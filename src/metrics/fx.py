"""Exchange rates for comparing statement amounts with market values.

Most tickers in the universe are Frankfurt listings (e.g. ``NVD.F``): the market
capitalisation is quoted in EUR while the statements are reported in USD.
"""

from typing import Dict, Optional, Tuple

import yfinance as yf
from curl_cffi import requests

from src.metrics.metrics import finite_number

_RATE_CACHE: Dict[Tuple[str, str], float] = {}


def yahoo_fx_rate(source: str, target: str) -> Optional[float]:
    """Latest rate converting one unit of ``source`` into ``target``.

    Only successful lookups are cached, so a transient failure is retried.
    """
    if source == target:
        return 1.0
    key = (source, target)
    if key in _RATE_CACHE:
        return _RATE_CACHE[key]
    try:
        with requests.Session(impersonate="chrome") as session:
            session.verify = False
            info = yf.Ticker(f"{source}{target}=X", session=session).info
    except Exception:
        return None
    for field in ("regularMarketPrice", "previousClose"):
        rate = finite_number(info.get(field))
        if rate is not None and rate > 0:
            _RATE_CACHE[key] = rate
            return rate
    return None

