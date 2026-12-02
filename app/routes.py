from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
from flask import Blueprint, render_template, request
from plotly.subplots import make_subplots

from . import data
from . import analysis as an

bp = Blueprint("main", __name__)

DEFAULT_TICKER = "AAPL"


def price_chart(df, ticker):
    """
    closing price line with a volume bar chart underneath, as an HTML snippet.
    use plotly for interactive charts like zoom and pan
    """
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                        row_heights=[0.7, 0.3], vertical_spacing=0.05)
    fig.add_trace(go.Scatter(x=df.index, y=df["close"], name="Close"), row=1, col=1)
    fig.add_trace(go.Bar(x=df.index, y=df["volume"], name="Volume"), row=2, col=1)
    fig.update_layout(title=f"{ticker} price and volume", height=550,
                      showlegend=False, margin=dict(l=40, r=20, t=50, b=30))
    fig.update_yaxes(title_text="Price ($)", row=1, col=1)
    fig.update_yaxes(title_text="Volume", row=2, col=1)
    return fig.to_html(full_html=False, include_plotlyjs="cdn")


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

    return render_template(
        "home.html",
        form=form,
        frequencies=list(data.FREQUENCIES),
        error=error,
        chart=chart,
        table=table,
        summary=summary,
        last_fetched=log["last_fetched"] if log else None,
    )


@bp.route("/analysis")
def analysis():
    return render_template("analysis.html")
