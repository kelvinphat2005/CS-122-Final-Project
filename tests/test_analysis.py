"""Tests for the analysis and visualization modules. Run with:  pytest"""

import numpy as np
import pandas as pd
import pytest

from app import analysis, visualization as viz
from app.sample_data import make_sample_prices


def make_df(closes, start="2024-01-01"):
    """Small hand-made price table where Open/High/Low are based on Close."""
    closes = np.asarray(closes, dtype=float)
    dates = pd.bdate_range(start, periods=len(closes))
    return pd.DataFrame({
        "Date": dates, "Open": closes, "High": closes + 1, "Low": closes - 1,
        "Close": closes, "Volume": 1000,
    })


# ----------------------------- preparation -------------------------------- #
def test_prepare_data_cleans_names_order_duplicates_and_gaps():
    raw = pd.DataFrame({
        "date": ["2024-01-03", "2024-01-02", "2024-01-02", "2024-01-04"],
        "open": [2, 1, 1, None], "high": [2, 1, 1, None], "low": [2, 1, 1, None],
        "close": ["2", "1", "1.5", None], "volume": [10, 10, 10, None],
    })
    df = analysis.prepare_data(raw)
    assert list(df.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert df.index.is_monotonic_increasing
    assert len(df) == 3                              # duplicate date removed
    assert df.loc["2024-01-02", "Close"] == 1.5      # kept the last duplicate
    assert df.loc["2024-01-04", "Close"] == 2.0      # gap forward-filled


def test_prepare_data_missing_column_raises():
    with pytest.raises(ValueError, match="Volume"):
        analysis.prepare_data(make_df([1, 2, 3]).drop(columns="Volume"))


def test_prepare_data_handles_yfinance_multiindex():
    raw = make_df([1, 2, 3]).set_index("Date")
    raw.columns = pd.MultiIndex.from_product([raw.columns, ["AAPL"]])
    assert "Close" in analysis.prepare_data(raw).columns


def test_price_column_prefers_adjusted_close():
    df = analysis.prepare_data(make_df([1, 2, 3]))
    assert analysis.price_column(df) == "Close"
    df["Adj Close"] = df["Close"]
    assert analysis.price_column(df) == "Adj Close"


def test_filter_period_and_range():
    df = analysis.prepare_data(make_df(range(1, 600)))
    one_year = analysis.filter_period(df, "1Y")
    assert one_year.index.max() == df.index.max()
    assert (one_year.index.max() - one_year.index.min()).days <= 366
    assert len(analysis.filter_period(df, "All")) == len(df)
    with pytest.raises(ValueError):
        analysis.filter_period(df, "10Y")
    sub = analysis.filter_date_range(df, "2024-02-01", "2024-02-29")
    assert sub.index.min() >= pd.Timestamp("2024-02-01")
    assert sub.index.max() <= pd.Timestamp("2024-02-29")


# ------------------------------- returns ---------------------------------- #
def test_daily_and_cumulative_returns():
    df = analysis.prepare_data(make_df([100, 110, 99]))
    assert analysis.daily_returns(df).round(4).tolist() == [0.10, -0.10]
    assert analysis.cumulative_returns(df).round(4).tolist() == [0.0, 0.10, -0.01]


def test_moving_averages():
    df = analysis.prepare_data(make_df([1, 2, 3, 4, 5]))
    ma = analysis.moving_averages(df, windows=(3,))
    assert ma["MA3"].isna().sum() == 2
    assert ma["MA3"].iloc[-1] == 4.0


def test_volatility_zero_for_constant_growth_and_scaled_when_annualized():
    steady = analysis.prepare_data(make_df(100 * 1.01 ** np.arange(50)))
    assert analysis.volatility(steady) == pytest.approx(0, abs=1e-12)

    df = analysis.prepare_data(make_df([100, 102, 99, 101, 103, 100]))
    daily = analysis.volatility(df, annualize=False)
    assert analysis.volatility(df) == pytest.approx(daily * np.sqrt(252))


def test_rsi_extremes_and_range():
    rising = analysis.prepare_data(make_df(range(1, 40)))
    falling = analysis.prepare_data(make_df(range(40, 1, -1)))
    assert analysis.rsi(rising).dropna().eq(100).all()
    assert analysis.rsi(falling).dropna().eq(0).all()

    df = make_sample_prices(["DEMO-TECH"], years=1)["DEMO-TECH"]
    values = analysis.rsi(analysis.prepare_data(df)).dropna()
    assert values.between(0, 100).all()
    assert analysis.rsi(analysis.prepare_data(df)).iloc[:13].isna().all()


def test_max_drawdown():
    df = analysis.prepare_data(make_df([100, 120, 90, 130]))
    assert analysis.max_drawdown(df) == pytest.approx(-0.25)


# ----------------------------- multi-stock -------------------------------- #
def test_compare_and_correlate():
    a = analysis.prepare_data(make_df([100, 110, 121, 110]))
    b = analysis.prepare_data(make_df([50, 55, 60.5, 55]))        # same moves as a
    c = analysis.prepare_data(make_df([10, 9, 8.1, 9]))            # opposite moves
    data = {"A": a, "B": b, "C": c}

    cum = analysis.compare_cumulative_returns(data)
    assert cum.iloc[0].eq(0).all()
    assert cum["A"].round(6).tolist() == cum["B"].round(6).tolist()

    corr = analysis.correlation_matrix(data)
    assert corr.loc["A", "B"] == pytest.approx(1.0)
    assert corr.loc["A", "C"] < -0.9


def test_summary_table_and_indicators(tmp_path):
    data = analysis.prepare_all(make_sample_prices(["DEMO-TECH", "DEMO-BANK"], years=2))
    table = analysis.summary_table(data)
    assert list(table.index) == ["DEMO-TECH", "DEMO-BANK"]
    assert {"Total Return", "Annualized Volatility", "Latest RSI"} <= set(table.columns)

    full = analysis.add_indicators(data["DEMO-TECH"])
    assert {"Daily Return", "Cumulative Return", "MA20", "MA50", "MA200", "RSI"} <= set(full.columns)

    path = tmp_path / "out.csv"
    analysis.export_to_csv(table, path)
    assert pd.read_csv(path, index_col=0).shape == table.shape


# ------------------------------ charts ------------------------------------ #
def test_every_chart_builds():
    data = analysis.prepare_all(make_sample_prices(years=1))
    df = data["DEMO-TECH"]
    figures = [
        viz.price_chart(df, "DEMO-TECH"),
        viz.candlestick_chart(df, "DEMO-TECH"),
        viz.candlestick_chart(df, "DEMO-TECH", show_volume=False),
        viz.volume_chart(df, "DEMO-TECH"),
        viz.cumulative_return_chart(data),
        viz.returns_histogram(df, "DEMO-TECH"),
        viz.correlation_heatmap(data),
        viz.rsi_chart(df, "DEMO-TECH"),
    ]
    assert all(len(fig.data) > 0 for fig in figures)
    assert len(viz.price_chart(df, "X").data) == 4          # close + 3 MAs
    assert len(viz.price_chart(df, "X", ma_windows=()).data) == 1


def test_ticker_colors_stay_fixed():
    tickers = ["A", "B", "C"]
    assert viz.color_for("B", tickers) == viz.SERIES_COLORS[1]


def test_prepare_data_accepts_data_py_format():
    # exactly what data.get_prices returns: lowercase columns, index named "date"
    raw = make_sample_prices(["DEMO-TECH"], years=1)["DEMO-TECH"]
    assert list(raw.columns) == ["open", "high", "low", "close", "adj_close", "volume"]
    df = analysis.prepare_data(raw)
    assert {"Open", "High", "Low", "Close", "Volume", "Adj Close"} == set(df.columns)
    assert analysis.price_column(df) == "Adj Close"


def test_charts_with_start_keep_indicator_warmup():
    df = analysis.prepare_data(make_sample_prices(["DEMO-TECH"], years=2)["DEMO-TECH"])
    start = df.index[-60]
    fig = viz.price_chart(df, "T", ma_windows=(200,), start=start)
    ma_trace = fig.data[1]
    assert pd.Timestamp(ma_trace.x[0]) == start
    assert not np.isnan(ma_trace.y[0])                 # 200-day MA already filled in
    rsi_fig = viz.rsi_chart(df, "T", start=start)
    assert pd.Timestamp(rsi_fig.data[0].x[0]) == start
    assert "<div" in viz.to_html(fig)
