"""
Pages of the app.

  /                      Home page: price and volume for one stock over a date range (Kelvin)
  /analysis              Analysis page: metrics, indicators and comparisons for several stocks
  /analysis/summary.csv  Summary table for the analysis page, as CSV
  /analysis/<ticker>.csv One stock's prices with every indicator, as CSV
  /plotly.min.js         The plotly.js library bundled with the plotly package

Every page reads its settings from the URL (?ticker=AAPL&start=...), so forms
use GET and any view can be bookmarked or shared.
"""

import math
import re
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
from flask import Blueprint, Response, current_app, flash, render_template, request, url_for
from plotly.offline import get_plotlyjs
from plotly.subplots import make_subplots

from . import analysis as an
from . import data
from . import visualization as viz

bp = Blueprint("main", __name__)

MAX_TICKERS = 8                       # one color per ticker in the charts
MA_CHOICES = [20, 50, 100, 200]
DEFAULT_MAS = [20, 50, 200]
TICKER_PATTERN = re.compile(r"^[A-Z0-9.\-^=]{1,15}$")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def default_tickers():
    if current_app.config.get("DEMO_MODE"):
        return ["DEMO-TECH", "DEMO-BANK", "DEMO-ENERGY"]
    return ["AAPL", "MSFT", "GOOGL"]


def parse_tickers(text):
    """'aapl, msft tsla' -> ['AAPL', 'MSFT', 'TSLA'] (no duplicates, valid symbols only)."""
    tickers, invalid = [], []
    for raw in re.split(r"[,\s]+", (text or "").upper()):
        if not raw or raw in tickers:
            continue
        (tickers if TICKER_PATTERN.match(raw) else invalid).append(raw)
    if invalid:
        flash(f"Ignored invalid symbol(s): {', '.join(invalid)}", "warning")
    if len(tickers) > MAX_TICKERS:
        flash(f"Showing the first {MAX_TICKERS} stocks only.", "warning")
        tickers = tickers[:MAX_TICKERS]
    return tickers


def load_stock(ticker, start=None, end=None, force=False):
    """Prices for one ticker, cleaned for analysis, or None if nothing was found.

    Uses data.load_prices (SQLite cache + Yahoo Finance). With DEMO_MODE on,
    simulated prices are used instead so the app works without internet.
    """
    try:
        if current_app.config.get("DEMO_MODE"):
            from .sample_data import make_sample_prices
            df = make_sample_prices([ticker])[ticker]
            df = df.loc[str(start or df.index.min().date()):str(end or df.index.max().date())]
        else:
            df = data.load_prices(ticker, start, end, force=force)
    except Exception as err:  # network problems, Yahoo errors, etc.
        current_app.logger.warning("could not load %s: %s", ticker, err)
        return None
    if df is None or df.empty:
        return None
    return an.prepare_data(df)


# Display filters for templates: {{ value|money }}, {{ value|pct }}, ...
def _ok(value):
    return value is not None and not (isinstance(value, float) and math.isnan(value))


@bp.app_template_filter("money")
def money(value):
    if not _ok(value):
        return "–"
    return f"-${-value:,.2f}" if value < 0 else f"${value:,.2f}"


@bp.app_template_filter("pct")
def pct(value, signed=False, places=2):
    if not _ok(value):
        return "–"
    return f"{value:+.{places}%}" if signed else f"{value:.{places}%}"


@bp.app_template_filter("num")
def num(value, places=0):
    return f"{value:,.{places}f}" if _ok(value) else "–"


# --------------------------------------------------------------------------- #
# Home page (Kelvin)
# --------------------------------------------------------------------------- #
DEFAULT_TICKER = "AAPL"

# quick range buttons on the home page: (label, days back from today)
# YTD has no fixed length, so it is handled separately in quick_ranges()
QUICK_RANGES = [("1M", 30), ("6M", 182), ("YTD", None), ("1Y", 365), ("5Y", 5 * 365)]


def quick_ranges():
    """start/end dates for each quick range button, ending today."""
    today = date.today()
    ranges = []
    for label, days in QUICK_RANGES:
        if label == "YTD":
            range_start = date(today.year, 1, 1)
        else:
            range_start = today - timedelta(days=days)
        ranges.append({"label": label, "start": range_start.isoformat(), "end": today.isoformat()})
    return ranges


def price_chart(df, ticker):
    """
    closing price line with a volume bar chart underneath, as an HTML snippet.
    use plotly for interactive charts like zoom and pan.
    styled to match the analysis page; plotly.js itself is loaded by base.html.
    """
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                        row_heights=[0.72, 0.28], vertical_spacing=0.04)
    fig.add_trace(go.Scatter(
        x=df.index, y=df["close"], name="Close",
        line=dict(color=viz.PRICE_COLOR, width=2),
        fill="tozeroy", fillcolor="rgba(37,125,224,0.08)",
        hovertemplate="$%{y:,.2f}",
    ), row=1, col=1)
    up_day = df["close"] >= df["open"]
    # set bar width from the typical gap between rows (in ms); otherwise one
    # short gap (e.g. a partial month at the end) makes every bar a hairline
    gaps = df.index.to_series().diff().dropna()
    bar_width = gaps.median().total_seconds() * 1000 * 0.7 if len(gaps) else None
    fig.add_trace(go.Bar(
        x=df.index, y=df["volume"], name="Volume", width=bar_width,
        marker_color=[viz.UP_COLOR if u else viz.DOWN_COLOR for u in up_day],
        opacity=0.7, hovertemplate="%{y:,.0f}",
    ), row=2, col=1)

    # zoom the price axis to the data instead of starting at $0
    low, high = df["close"].min(), df["close"].max()
    pad = (high - low) * 0.08 or high * 0.05
    fig.update_yaxes(range=[low - pad, high + pad], tickprefix="$", row=1, col=1)
    fig.update_yaxes(title_text="Volume", row=2, col=1)
    fig.update_layout(showlegend=False, xaxis_rangeslider_visible=False)
    fig = viz._style(fig, f"{ticker} price and volume", height=560)
    return viz.to_html(fig)


@bp.route("/")
def home():
    ticker = request.args.get("ticker", DEFAULT_TICKER).strip().upper()
    end = request.args.get("end") or date.today().isoformat()
    start = request.args.get("start") or (date.today() - timedelta(days=365)).isoformat()
    frequency = request.args.get("frequency", "daily")
    refresh = "refresh" in request.args

    form = {"ticker": ticker, "start": start, "end": end, "frequency": frequency}
    error = None
    chart = None
    table = None
    summary = None

    if frequency not in data.FREQUENCIES:
        error = f"Unknown frequency '{frequency}'."
    elif not ticker:
        error = "Please enter a ticker symbol."
    else:
        try:
            try:
                start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)
            except ValueError:
                raise ValueError("Dates must be in YYYY-MM-DD format.")
            if start_ts > end_ts:
                raise ValueError("Start date must be before end date.")
            df = data.load_prices(ticker, start, end, force=refresh)
        except ValueError as e:
            # bad dates, start > end
            error = str(e)
        except Exception as e:
            # network / yfinance problems
            error = f"Could not load data for {ticker}: {e}"
        else:
            if df.empty:
                error = f"No data found for '{ticker}'. Check the symbol and date range."
            else:
                df = data.resample_prices(df, frequency)
                chart = price_chart(df, ticker)
                summary = {
                    "first": df["close"].iloc[0],
                    "last": df["close"].iloc[-1],
                    "change_pct": (df["close"].iloc[-1] / df["close"].iloc[0] - 1) * 100,
                    "high": df["high"].max(),
                    "low": df["low"].min(),
                    "avg_volume": df["volume"].mean(),
                    "rows": len(df),
                }
                # newest first for the table
                table = df.sort_index(ascending=False).reset_index().to_dict("records")

    log = None
    if ticker:
        log = data.get_fetch_log(ticker)

    # every stock already saved in the database, for the "Saved stocks" panel
    saved_stocks = data.get_saved_stocks()

    return render_template(
        "home.html",
        form=form,
        frequencies=list(data.FREQUENCIES),
        quick_ranges=quick_ranges(),
        saved_stocks=saved_stocks,
        error=error,
        chart=chart,
        table=table,
        summary=summary,
        last_fetched=log["last_fetched"] if log else None,
    )


# --------------------------------------------------------------------------- #
# Analysis page
# --------------------------------------------------------------------------- #
def _analysis_settings():
    """Read the analysis form from the URL, with defaults for a first visit."""
    args = request.args
    submitted = "tickers" in args
    tickers = parse_tickers(args.get("tickers")) if submitted else default_tickers()
    if not tickers:
        tickers = default_tickers()

    period = args.get("period", "1Y")
    if period not in an.PERIODS:
        period = "1Y"

    if submitted:
        mas = sorted({int(m) for m in args.getlist("ma") if m.isdigit() and int(m) in MA_CHOICES})
    else:
        mas = DEFAULT_MAS
    try:
        rsi_window = min(max(int(args.get("rsi", 14)), 2), 50)
    except ValueError:
        rsi_window = 14

    focus = (args.get("focus") or "").upper()
    return dict(tickers=tickers, period=period, mas=mas, rsi=rsi_window, focus=focus,
                show_volume=args.get("volume", "1" if not submitted else "0") == "1",
                force=args.get("refresh") == "1")


def _load_analysis_data(settings):
    """Full history (default 5 years) for each ticker + the slice for the chosen period."""
    full, failed = {}, []
    for t in settings["tickers"]:
        df = load_stock(t, force=settings["force"])
        if df is None or len(df) < 2:
            failed.append(t)
        else:
            full[t] = df
    if failed:
        flash(f"No price data found for: {', '.join(failed)}", "error")

    visible = {t: an.filter_period(df, settings["period"]) for t, df in full.items()}
    visible = {t: df for t, df in visible.items() if len(df) >= 2}
    return full, visible


@bp.route("/analysis")
def analysis():
    s = _analysis_settings()
    full, data_ = _load_analysis_data(s)
    if s["force"] and full:
        flash("Downloaded the latest data.", "success")

    form = dict(tickers=", ".join(s["tickers"]), period=s["period"], periods=list(an.PERIODS),
                mas=s["mas"], ma_choices=MA_CHOICES, rsi=s["rsi"], show_volume=s["show_volume"])

    if not data_:
        return render_template("analysis.html", form=form, ready=False)

    tickers = list(data_)
    focus = s["focus"] if s["focus"] in data_ else tickers[0]
    df = data_[focus]
    start = df.index.min()

    stats = an.summary_statistics(df)
    rsi_value = stats["Latest RSI"]
    rsi_label = ("Overbought" if rsi_value > 70 else "Oversold" if rsi_value < 30 else "Neutral") \
        if _ok(rsi_value) else ""

    charts = dict(
        price=viz.to_html(viz.price_chart(full[focus], focus, tuple(s["mas"]), start=start)),
        candlestick=viz.to_html(viz.candlestick_chart(df, focus, s["show_volume"])),
        histogram=viz.to_html(viz.returns_histogram(df, focus)),
        rsi=viz.to_html(viz.rsi_chart(full[focus], focus, s["rsi"], start=start)),
    )
    if len(data_) >= 2:
        charts["compare"] = viz.to_html(viz.cumulative_return_chart(data_))
        charts["correlation"] = viz.to_html(viz.correlation_heatmap(data_))

    # keep the current settings in links that switch the focus stock or download CSVs
    query = request.args.to_dict(flat=False)
    query.pop("refresh", None)
    query.setdefault("tickers", [form["tickers"]])

    def link(endpoint, **overrides):
        q = {**query, **{k: [v] for k, v in overrides.items()}}
        return url_for(endpoint, **q)

    return render_template(
        "analysis.html", form=form, ready=True,
        tickers=tickers, focus=focus, stats=stats, rsi_label=rsi_label,
        charts=charts, summary=an.summary_table(data_),
        focus_links={t: link("main.analysis", focus=t) for t in tickers},
        summary_csv=link("main.summary_csv"),
        focus_csv=link("main.ticker_csv", ticker=focus),
    )


@bp.route("/analysis/summary.csv")
def summary_csv():
    s = _analysis_settings()
    _, data_ = _load_analysis_data(s)
    table = an.summary_table(data_)
    return _csv_response(table.to_csv(), f"summary_{s['period']}.csv")


@bp.route("/analysis/<ticker>.csv")
def ticker_csv(ticker):
    s = _analysis_settings()
    ticker = ticker.upper()
    df = load_stock(ticker) if TICKER_PATTERN.match(ticker) else None
    if df is None:
        return Response(f"No data for {ticker}", status=404, mimetype="text/plain")
    detail = an.add_indicators(df, tuple(s["mas"]) or (20,), s["rsi"])
    detail = an.filter_period(detail, s["period"])
    return _csv_response(detail.to_csv(float_format="%.4f"), f"{ticker}_analysis_{s['period']}.csv")


@bp.route("/plotly.min.js")
def plotly_js():
    """Serve plotly.js from the installed package, so charts work offline and
    always match the Python plotly version. Browsers cache it for a day."""
    return Response(get_plotlyjs(), mimetype="application/javascript",
                    headers={"Cache-Control": "public, max-age=86400"})


def _csv_response(text, filename):
    return Response(text, mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})
