"""
Made-up stock prices for testing and for offline demos (DEMO=1 python run.py).

Written by Jonah Wong.

The numbers are simulated (a random walk), NOT real market data. Every ticker
shares one simulated "market", so the stocks are correlated with each other the
way real stocks are, and the same ticker always produces the same prices.
"""

from __future__ import annotations

import zlib

import numpy as np
import pandas as pd

# ticker: (starting price, yearly drift, yearly volatility, link to "market")
_PROFILES = {
    "DEMO-TECH": (150.0, 0.18, 0.30, 0.8),
    "DEMO-BANK": (45.0, 0.07, 0.22, 0.6),
    "DEMO-ENERGY": (80.0, 0.04, 0.35, 0.3),
    "DEMO-RETAIL": (60.0, 0.10, 0.25, 0.5),
}


def _ticker_seed(ticker: str) -> int:
    return zlib.crc32(ticker.upper().encode())


def _profile(ticker: str):
    """Known demo profile, or a repeatable made-up one for any other ticker."""
    if ticker.upper() in _PROFILES:
        return _PROFILES[ticker.upper()]
    r = np.random.default_rng(_ticker_seed(ticker) + 1)
    return (float(r.uniform(20, 400)), float(r.uniform(-0.05, 0.25)),
            float(r.uniform(0.18, 0.45)), float(r.uniform(0.3, 0.85)))


def make_sample_prices(tickers=None, years: int = 5, seed: int = 122) -> dict[str, pd.DataFrame]:
    """Return {ticker: DataFrame} of simulated daily OHLCV data on business days.

    Columns match ``data.get_prices``: open, high, low, close, adj_close, volume,
    indexed by a DatetimeIndex named "date".
    """
    tickers = list(tickers or _PROFILES)
    dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=252 * years)
    market = np.random.default_rng(seed).normal(0, 1, len(dates))

    data = {}
    for ticker in tickers:
        rng = np.random.default_rng(_ticker_seed(ticker))
        start, drift, vol, beta = _profile(ticker)
        daily_vol = vol / np.sqrt(252)
        shocks = beta * market + np.sqrt(1 - beta**2) * rng.normal(0, 1, len(dates))
        log_ret = (drift / 252 - 0.5 * daily_vol**2) + daily_vol * shocks
        close = start * np.exp(np.cumsum(log_ret))

        open_ = np.concatenate([[start], close[:-1]]) * (1 + rng.normal(0, daily_vol / 3, len(dates)))
        high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, daily_vol / 2, len(dates))))
        low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, daily_vol / 2, len(dates))))
        volume = rng.lognormal(mean=rng.uniform(14.5, 16.5), sigma=0.35, size=len(dates)).round()

        data[ticker] = pd.DataFrame(
            {"open": open_, "high": high, "low": low, "close": close,
             "adj_close": close, "volume": volume.astype("int64")},
            index=pd.DatetimeIndex(dates, name="date"),
        ).round(2)
    return data
