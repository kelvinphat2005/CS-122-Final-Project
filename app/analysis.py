"""
Data analysis for the Stock Analyzer project.

Written by Jonah Wong.

Every function here takes stock price data as a pandas DataFrame with one row
per trading day, such as the ones returned by ``data.load_prices``:

    index   : dates (a DatetimeIndex), OR a column named "Date"
    columns : Open, High, Low, Close, Volume    (required)
              Adj Close                         (optional, used when present)

Column names are matched case-insensitively, so the lowercase names used by
``data.py`` ("close", "adj_close", ...) work as-is. Call ``prepare_data`` once
on loaded data before using the other functions.

Functions that compare several stocks take a dictionary that maps a ticker
symbol to its DataFrame, e.g. ``{"AAPL": aapl_df, "MSFT": msft_df}``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252

REQUIRED_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]

# Time ranges a user can choose in the interface -> pandas offset
PERIODS = {
    "1M": pd.DateOffset(months=1),
    "3M": pd.DateOffset(months=3),
    "6M": pd.DateOffset(months=6),
    "1Y": pd.DateOffset(years=1),
    "2Y": pd.DateOffset(years=2),
    "5Y": pd.DateOffset(years=5),
    "All": None,
}

# Alternate spellings we accept for each standard column name
_COLUMN_ALIASES = {
    "date": "Date",
    "datetime": "Date",
    "open": "Open",
    "high": "High",
    "low": "Low",
    "close": "Close",
    "adj close": "Adj Close",
    "adj_close": "Adj Close",
    "adjclose": "Adj Close",
    "adjusted close": "Adj Close",
    "volume": "Volume",
}


# --------------------------------------------------------------------------- #
# Data preparation
# --------------------------------------------------------------------------- #
def prepare_data(df: pd.DataFrame) -> pd.DataFrame:
    """Clean raw price data so the rest of the module can rely on its format.

    Steps:
      1. Standardize column names (e.g. "close" -> "Close").
      2. Use the "Date" column as a sorted DatetimeIndex.
      3. Drop duplicate dates (keeping the last one).
      4. Convert price/volume columns to numbers.
      5. Forward-fill small gaps, then drop rows that are still missing a Close.

    Raises ValueError if a required column is missing.
    """
    df = df.copy()

    # yfinance sometimes returns two-level columns like ("Close", "AAPL")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df = df.rename(columns=lambda c: _COLUMN_ALIASES.get(str(c).strip().lower(), c))

    if "Date" in df.columns:
        df = df.set_index("Date")
    df.index = pd.to_datetime(df.index)
    if df.index.tz is not None:  # drop time zones so dates compare cleanly
        df.index = df.index.tz_localize(None)
    df.index.name = "Date"

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Price data is missing required column(s): {', '.join(missing)}")

    numeric_cols = [c for c in REQUIRED_COLUMNS + ["Adj Close"] if c in df.columns]
    df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric, errors="coerce")

    df = df.sort_index()
    df = df[~df.index.duplicated(keep="last")]
    df[numeric_cols] = df[numeric_cols].ffill()
    df = df.dropna(subset=["Close"])

    return df[numeric_cols]


def prepare_all(data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Run ``prepare_data`` on every ticker in a {ticker: DataFrame} dictionary."""
    return {ticker: prepare_data(df) for ticker, df in data.items()}


def filter_date_range(df: pd.DataFrame, start=None, end=None) -> pd.DataFrame:
    """Keep only rows between ``start`` and ``end`` (inclusive). Either may be None."""
    if start is not None:
        df = df[df.index >= pd.Timestamp(start)]
    if end is not None:
        df = df[df.index <= pd.Timestamp(end)]
    return df


def filter_period(df: pd.DataFrame, period: str = "1Y") -> pd.DataFrame:
    """Keep the most recent ``period`` of data, e.g. "6M" or "1Y" (see PERIODS)."""
    if period not in PERIODS:
        raise ValueError(f"Unknown period {period!r}. Choose from {list(PERIODS)}")
    offset = PERIODS[period]
    if offset is None or df.empty:
        return df
    return df[df.index >= df.index.max() - offset]


def price_column(df: pd.DataFrame) -> str:
    """Name of the column to use for returns: "Adj Close" if available, else "Close".

    Adjusted close accounts for stock splits and dividends, so returns
    calculated from it are more accurate.
    """
    if "Adj Close" in df.columns and df["Adj Close"].notna().any():
        return "Adj Close"
    return "Close"


# --------------------------------------------------------------------------- #
# Single-stock analysis
# --------------------------------------------------------------------------- #
def daily_returns(df: pd.DataFrame) -> pd.Series:
    """Percentage change in price from one trading day to the next (0.01 = 1%)."""
    return df[price_column(df)].pct_change().dropna().rename("Daily Return")


def cumulative_returns(df: pd.DataFrame) -> pd.Series:
    """Total growth since the first day of ``df`` (0.25 = up 25%).

    Calculated as the running product of (1 + daily return), minus 1.
    The first day is always 0.
    """
    prices = df[price_column(df)]
    return (prices / prices.iloc[0] - 1).rename("Cumulative Return")


def moving_averages(df: pd.DataFrame, windows=(20, 50, 200)) -> pd.DataFrame:
    """Simple moving averages of the closing price, one column per window.

    Columns are named like "MA20". Values are NaN until enough days exist
    to fill the window.
    """
    close = df["Close"]
    return pd.DataFrame({f"MA{w}": close.rolling(window=w).mean() for w in windows})


def volatility(df: pd.DataFrame, annualize: bool = True) -> float:
    """Standard deviation of daily returns - a common measure of risk.

    With ``annualize=True`` the value is scaled by sqrt(252) so it reads as
    a yearly figure (e.g. 0.30 = 30% annual volatility).
    """
    rets = daily_returns(df)
    if len(rets) < 2:
        return float("nan")
    vol = rets.std()
    return float(vol * np.sqrt(TRADING_DAYS_PER_YEAR) if annualize else vol)


def rolling_volatility(df: pd.DataFrame, window: int = 21) -> pd.Series:
    """Annualized volatility over a rolling window (21 trading days ~ 1 month)."""
    rets = daily_returns(df)
    return (rets.rolling(window).std() * np.sqrt(TRADING_DAYS_PER_YEAR)).rename("Rolling Volatility")


def rsi(df: pd.DataFrame, window: int = 14) -> pd.Series:
    """Relative Strength Index (0-100) using Wilder's smoothing.

    RSI compares the size of recent gains to recent losses:
      * above 70 -> often considered "overbought"
      * below 30 -> often considered "oversold"
    """
    delta = df["Close"].diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)

    # Wilder's smoothing is an exponential average with alpha = 1/window
    avg_gain = gains.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()
    avg_loss = losses.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()

    rs = avg_gain / avg_loss
    result = 100 - 100 / (1 + rs)
    # No losses at all in the window -> RSI is 100
    result = result.where(avg_loss != 0, 100.0)
    result[avg_gain.isna()] = np.nan
    return result.rename("RSI")


def max_drawdown(df: pd.DataFrame) -> float:
    """Largest drop from a previous peak, as a negative fraction (-0.35 = fell 35%)."""
    prices = df[price_column(df)]
    running_peak = prices.cummax()
    return float((prices / running_peak - 1).min())


def summary_statistics(df: pd.DataFrame) -> dict:
    """Key numbers for one stock over the rows in ``df``."""
    if df.empty:
        return {}
    close = df["Close"]
    rets = daily_returns(df)
    latest_rsi = rsi(df).dropna()
    return {
        "Start Date": df.index.min().date(),
        "End Date": df.index.max().date(),
        "Trading Days": len(df),
        "Latest Close": float(close.iloc[-1]),
        "Period High": float(df["High"].max()),
        "Period Low": float(df["Low"].min()),
        "Average Close": float(close.mean()),
        "Average Volume": float(df["Volume"].mean()),
        "Total Return": float(cumulative_returns(df).iloc[-1]),
        "Average Daily Return": float(rets.mean()) if len(rets) else float("nan"),
        "Annualized Volatility": volatility(df),
        "Max Drawdown": max_drawdown(df),
        "Latest RSI": float(latest_rsi.iloc[-1]) if len(latest_rsi) else float("nan"),
    }


def add_indicators(df: pd.DataFrame, ma_windows=(20, 50, 200), rsi_window: int = 14) -> pd.DataFrame:
    """Return ``df`` with daily return, cumulative return, MAs and RSI added as columns.

    Handy for exporting a single, complete table to CSV.
    """
    out = df.copy()
    out["Daily Return"] = out[price_column(out)].pct_change()
    out["Cumulative Return"] = cumulative_returns(out)
    out = out.join(moving_averages(out, ma_windows))
    out["RSI"] = rsi(out, rsi_window)
    return out


# --------------------------------------------------------------------------- #
# Multi-stock analysis
# --------------------------------------------------------------------------- #
def compare_cumulative_returns(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Cumulative return of each ticker, one column per ticker, on shared dates.

    Only dates where every stock traded are kept, and each stock is measured
    from the first shared date, so the comparison is fair.
    """
    prices = pd.DataFrame({t: df[price_column(df)] for t, df in data.items()}).dropna()
    if prices.empty:
        return prices
    return prices / prices.iloc[0] - 1


def correlation_matrix(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Correlation (-1 to 1) between the daily returns of each pair of tickers.

    1 = always move together, 0 = unrelated, -1 = move in opposite directions.
    """
    returns = pd.DataFrame({t: daily_returns(df) for t, df in data.items()}).dropna()
    return returns.corr()


def summary_table(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """``summary_statistics`` for every ticker, as one table (one row per ticker)."""
    rows = {t: summary_statistics(df) for t, df in data.items() if not df.empty}
    table = pd.DataFrame.from_dict(rows, orient="index")
    table.index.name = "Ticker"
    return table


# --------------------------------------------------------------------------- #
# Export
# --------------------------------------------------------------------------- #
def export_to_csv(df: pd.DataFrame, path) -> None:
    """Save any result table (e.g. from ``add_indicators`` or ``summary_table``) to CSV."""
    df.to_csv(path)
