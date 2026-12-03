"""
Charts for the Stock Analyzer project.

Written by Jonah Wong.

Every function returns an interactive Plotly ``Figure``. To put one on a Flask
page, pass ``to_html(fig)`` to the template and render it with ``{{ chart|safe }}``.
The page must load plotly.js once (``base.html`` does this from the app's
``/plotly.min.js`` route, so charts work without internet access).
Each chart has a camera button in its toolbar that saves it as a PNG.

Input DataFrames should already have been cleaned with
``analysis.prepare_data``.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from . import analysis

# Fixed color order, so each ticker keeps the same color across every chart
SERIES_COLORS = [
    "#257de0",  # blue
    "#f47230",  # orange
    "#00b894",  # aqua
    "#f2a600",  # yellow
    "#ee7fac",  # magenta
    "#008a17",  # green
    "#6a4ce2",  # violet
    "#ec4647",  # red
]
PRICE_COLOR = SERIES_COLORS[0]
MA_COLORS = {20: SERIES_COLORS[1], 50: SERIES_COLORS[2], 200: SERIES_COLORS[6]}
UP_COLOR = "#008a17"
DOWN_COLOR = "#ec4647"
NEUTRAL_GRAY = "#9c9c9c"

# Diverging blue <-> gray <-> red scale for correlations (-1 ... 0 ... 1)
CORRELATION_SCALE = [
    [0.0, "#1757ac"],
    [0.25, "#84b9f3"],
    [0.5, "#efefef"],
    [0.75, "#f5a3a3"],
    [1.0, "#c42b2c"],
]


def to_html(fig: go.Figure) -> str:
    """HTML snippet for one chart (plotly.js itself is loaded once by base.html)."""
    return fig.to_html(
        full_html=False, include_plotlyjs=False,
        config={"displaylogo": False, "responsive": True,
                "toImageButtonOptions": {"format": "png", "scale": 2}},
    )


def color_for(ticker: str, tickers: list[str]) -> str:
    """Color for a ticker, based on its position in the full ticker list."""
    return SERIES_COLORS[tickers.index(ticker) % len(SERIES_COLORS)]


def _style(fig: go.Figure, title: str, y_title: str | None = None, height: int = 450) -> go.Figure:
    """Shared layout so every chart looks consistent."""
    fig.update_layout(
        template="plotly_white",
        font=dict(family="system-ui, -apple-system, Segoe UI, Roboto, sans-serif", size=13),
        title=dict(text=title, x=0, xanchor="left"),
        height=height,
        hovermode="x unified",
        margin=dict(l=10, r=10, t=60, b=10),
        legend=dict(orientation="h", yanchor="top", y=-0.12, xanchor="left", x=0),
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.2)", zeroline=False)
    if y_title:
        fig.update_yaxes(title_text=y_title)
    return fig


# --------------------------------------------------------------------------- #
# 1. Price history with moving averages
# --------------------------------------------------------------------------- #
def price_chart(df: pd.DataFrame, ticker: str, ma_windows=(20, 50, 200), start=None) -> go.Figure:
    """Closing price over time, with optional moving-average overlays.

    Pass ``ma_windows=()`` to hide the moving averages. If ``start`` is given,
    the averages are still calculated from all of ``df`` (so a 200-day average
    is filled in from the first visible day) but only dates from ``start`` on
    are plotted.
    """
    mas = analysis.moving_averages(df, ma_windows) if ma_windows else pd.DataFrame(index=df.index)
    if start is not None:
        df, mas = df[df.index >= pd.Timestamp(start)], mas[mas.index >= pd.Timestamp(start)]

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df.index, y=df["Close"], name="Close",
        line=dict(color=PRICE_COLOR, width=2),
        hovertemplate="$%{y:,.2f}",
    ))
    for i, w in enumerate(ma_windows):
        fig.add_trace(go.Scatter(
            x=mas.index, y=mas[f"MA{w}"], name=f"{w}-day MA",
            line=dict(color=MA_COLORS.get(w, SERIES_COLORS[(i + 1) % 8]), width=1.5),
            hovertemplate="$%{y:,.2f}",
        ))
    return _style(fig, f"{ticker} closing price", "Price (USD)")


# --------------------------------------------------------------------------- #
# 2 + 3. Candlestick with volume underneath
# --------------------------------------------------------------------------- #
def candlestick_chart(df: pd.DataFrame, ticker: str, show_volume: bool = True) -> go.Figure:
    """Daily open/high/low/close candles, with a volume bar chart beneath.

    Volume gets its own panel (not a second y-axis on the price chart) so both
    are easy to read.
    """
    rows = 2 if show_volume else 1
    fig = make_subplots(
        rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.04,
        row_heights=[0.75, 0.25] if show_volume else [1.0],
    )
    fig.add_trace(go.Candlestick(
        x=df.index, open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"],
        name="Price",
        increasing=dict(line=dict(color=UP_COLOR), fillcolor=UP_COLOR),
        decreasing=dict(line=dict(color=DOWN_COLOR), fillcolor=DOWN_COLOR),
    ), row=1, col=1)

    if show_volume:
        up_day = df["Close"] >= df["Open"]
        fig.add_trace(go.Bar(
            x=df.index, y=df["Volume"], name="Volume",
            marker_color=[UP_COLOR if u else DOWN_COLOR for u in up_day],
            opacity=0.6, hovertemplate="%{y:,.0f}",
        ), row=2, col=1)
        fig.update_yaxes(title_text="Volume", row=2, col=1)

    fig.update_layout(xaxis_rangeslider_visible=False, showlegend=False)
    fig.update_yaxes(title_text="Price (USD)", row=1, col=1)
    return _style(fig, f"{ticker} daily prices", height=600 if show_volume else 450)


def volume_chart(df: pd.DataFrame, ticker: str) -> go.Figure:
    """Daily trading volume on its own, colored green on up days and red on down days."""
    up_day = df["Close"] >= df["Open"]
    fig = go.Figure(go.Bar(
        x=df.index, y=df["Volume"], name="Volume",
        marker_color=[UP_COLOR if u else DOWN_COLOR for u in up_day],
        hovertemplate="%{y:,.0f}",
    ))
    fig.update_layout(showlegend=False)
    return _style(fig, f"{ticker} trading volume", "Shares traded", height=300)


# --------------------------------------------------------------------------- #
# 4. Cumulative return comparison
# --------------------------------------------------------------------------- #
def cumulative_return_chart(data: dict[str, pd.DataFrame]) -> go.Figure:
    """Growth of each stock since the first shared date, on one chart."""
    cum = analysis.compare_cumulative_returns(data)
    tickers = list(data)
    fig = go.Figure()
    for t in cum.columns:
        fig.add_trace(go.Scatter(
            x=cum.index, y=cum[t], name=t,
            line=dict(color=color_for(t, tickers), width=2),
            hovertemplate="%{y:+.1%}",
        ))
    fig.add_hline(y=0, line=dict(color=NEUTRAL_GRAY, width=1, dash="dot"))
    fig.update_yaxes(tickformat="+.0%")
    return _style(fig, "Cumulative return comparison", "Return since start")


# --------------------------------------------------------------------------- #
# 5. Daily returns histogram
# --------------------------------------------------------------------------- #
def returns_histogram(df: pd.DataFrame, ticker: str, bins: int = 50) -> go.Figure:
    """Distribution of daily returns. A wider spread means a more volatile stock."""
    rets = analysis.daily_returns(df)
    fig = go.Figure(go.Histogram(
        x=rets, nbinsx=bins, name=ticker,
        marker=dict(color=PRICE_COLOR, line=dict(color="white", width=1)),
        hovertemplate="Return: %{x:.1%}<br>Days: %{y}<extra></extra>",
    ))
    if len(rets):
        fig.add_vline(
            x=rets.mean(), line=dict(color=NEUTRAL_GRAY, width=1.5, dash="dash"),
            annotation_text=f"Mean {rets.mean():+.2%}", annotation_position="top right",
        )
    fig.update_xaxes(tickformat=".0%", title_text="Daily return")
    fig.update_layout(showlegend=False, hovermode="closest", bargap=0)
    return _style(fig, f"{ticker} distribution of daily returns", "Number of days", height=400)


# --------------------------------------------------------------------------- #
# 6. Correlation heatmap
# --------------------------------------------------------------------------- #
def correlation_heatmap(data: dict[str, pd.DataFrame]) -> go.Figure:
    """Color-coded matrix of how closely each pair of stocks moves together."""
    corr = analysis.correlation_matrix(data)
    fig = go.Figure(go.Heatmap(
        z=corr.values, x=corr.columns, y=corr.index,
        zmin=-1, zmax=1, colorscale=CORRELATION_SCALE,
        text=corr.round(2).values, texttemplate="%{text}",
        hovertemplate="%{y} vs %{x}: %{z:.2f}<extra></extra>",
        colorbar=dict(title="Correlation"),
        xgap=2, ygap=2,
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_layout(hovermode="closest")
    size = max(350, 90 * len(corr) + 150)
    return _style(fig, "Correlation of daily returns", height=size)


# --------------------------------------------------------------------------- #
# 7. RSI
# --------------------------------------------------------------------------- #
def rsi_chart(df: pd.DataFrame, ticker: str, window: int = 14, start=None) -> go.Figure:
    """RSI over time with reference lines at 30 (oversold) and 70 (overbought).

    Like ``price_chart``, ``start`` limits the plotted dates while RSI is
    still calculated from all of ``df``.
    """
    values = analysis.rsi(df, window)
    if start is not None:
        values = values[values.index >= pd.Timestamp(start)]
    fig = go.Figure(go.Scatter(
        x=values.index, y=values, name="RSI",
        line=dict(color=SERIES_COLORS[6], width=2),
        hovertemplate="%{y:.1f}",
    ))
    fig.add_hrect(y0=70, y1=100, fillcolor=DOWN_COLOR, opacity=0.08, line_width=0)
    fig.add_hrect(y0=0, y1=30, fillcolor=UP_COLOR, opacity=0.08, line_width=0)
    fig.add_hline(y=70, line=dict(color=DOWN_COLOR, width=1, dash="dash"),
                  annotation_text="Overbought (70)", annotation_position="top left")
    fig.add_hline(y=30, line=dict(color=UP_COLOR, width=1, dash="dash"),
                  annotation_text="Oversold (30)", annotation_position="bottom left")
    fig.update_yaxes(range=[0, 100])
    fig.update_layout(showlegend=False)
    return _style(fig, f"{ticker} RSI ({window}-day)", "RSI", height=350)
