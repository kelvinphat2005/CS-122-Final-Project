"""Tests for the Flask pages, using the real data.py pipeline with fake Yahoo data."""

import io

import pandas as pd


def test_home_default_page(client):
    r = client.get("/")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "AAPL" in html and "Latest close" in html and "Daily prices" in html
    assert html.count("plotly-graph-div") == 1          # price + volume chart


def test_home_with_dates_and_weekly_frequency(client):
    r = client.get("/?ticker=msft&start=2026-01-01&end=2026-06-30&frequency=weekly")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "MSFT price and volume" in html
    assert "<td>2026-06-" in html and "<td>2025-12-" not in html  # table respects the range


def test_home_bad_ticker_and_bad_dates(client):
    html = client.get("/?ticker=BADXYZ").get_data(as_text=True)
    assert "No data found for" in html
    html = client.get("/?ticker=AAPL&start=2026-05-01&end=2026-01-01").get_data(as_text=True)
    assert "Start date must be before end date" in html


def test_home_quick_ranges(client):
    from datetime import date, timedelta
    html = client.get("/?ticker=AAPL").get_data(as_text=True)
    for label in ["1M", "6M", "YTD", "1Y", "5Y"]:
        assert f">{label}</a>" in html
    one_month_ago = (date.today() - timedelta(days=30)).isoformat()
    assert f"start={one_month_ago}" in html
    assert f"start={date.today().year}-01-01" in html     # YTD starts on Jan 1


def test_home_saved_stocks(app, client):
    html = client.get("/?ticker=AAPL").get_data(as_text=True)
    assert "Saved stocks" in html and "Last downloaded" in html
    client.get("/?ticker=MSFT")
    client.get("/?ticker=BADXYZ")                         # bad tickers are never saved
    with app.app_context():
        from app import data
        saved = data.get_saved_stocks()
    assert sorted(s["ticker"] for s in saved) == ["AAPL", "MSFT"]
    assert all(s["rows"] > 0 and s["last_fetched"] is not None for s in saved)


def test_cache_used_until_refresh(app, client):
    client.get("/analysis?tickers=AAPL")
    client.get("/?ticker=AAPL")
    assert app.fetch_calls.count("AAPL") == 1             # second visit read from SQLite
    client.get("/analysis?tickers=AAPL&refresh=1")
    assert app.fetch_calls.count("AAPL") == 2


def test_analysis_default_page_has_every_chart(client):
    r = client.get("/analysis")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    for t in ["AAPL", "MSFT", "GOOGL"]:
        assert t in html
    assert html.count("plotly-graph-div") == 6
    assert "Summary statistics" in html and "Download summary (CSV)" in html
    assert 'src="/plotly.min.js"' in html


def test_analysis_options(client):
    url = "/analysis?tickers=aapl,+tsla&period=6M&ma=50&rsi=10&focus=TSLA"
    html = client.get(url).get_data(as_text=True)
    assert "TSLA closing price" in html and "50-day MA" in html and "20-day MA" not in html
    assert "RSI (10-day)" in html


def test_analysis_single_and_bad_tickers(client):
    html = client.get("/analysis?tickers=AAPL,BADONE,%3Cscript%3E").get_data(as_text=True)
    assert "No price data found for: BADONE" in html
    assert "Ignored invalid symbol(s): &lt;SCRIPT&gt;" in html   # shown escaped, never run
    assert html.count("plotly-graph-div") == 4            # no comparison charts for one stock
    assert "Add a second ticker" in html

    html = client.get("/analysis?tickers=BADONE").get_data(as_text=True)
    assert "plotly-graph-div" not in html


def test_csv_downloads(client):
    r = client.get("/analysis/summary.csv?tickers=AAPL,MSFT&period=1Y")
    assert r.mimetype == "text/csv" and "attachment" in r.headers["Content-Disposition"]
    table = pd.read_csv(io.StringIO(r.get_data(as_text=True)), index_col=0)
    assert list(table.index) == ["AAPL", "MSFT"]

    r = client.get("/analysis/AAPL.csv?tickers=AAPL&period=3M&ma=20&ma=200&rsi=14")
    detail = pd.read_csv(io.StringIO(r.get_data(as_text=True)), index_col=0, parse_dates=True)
    assert {"MA20", "MA200", "RSI", "Daily Return"} <= set(detail.columns)
    assert detail["MA200"].notna().all()                    # warm-up came from earlier history
    assert (detail.index.max() - detail.index.min()).days <= 93

    assert client.get("/analysis/BADONE.csv").status_code == 404


def test_demo_mode(app, client):
    app.config["DEMO_MODE"] = True
    html = client.get("/analysis").get_data(as_text=True)
    assert "Demo mode" in html and "DEMO-TECH" in html
    assert app.fetch_calls == []                            # never touched Yahoo
