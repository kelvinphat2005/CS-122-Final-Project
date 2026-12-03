import pandas as pd
import pytest

from app import create_app, data
from app.sample_data import make_sample_prices


def fake_yahoo(ticker, start=None, end=None):
    """Stand-in for data.fetch_prices: yfinance-shaped data, no internet needed."""
    if ticker.upper().startswith("BAD"):
        return pd.DataFrame()                       # what yfinance gives for unknown symbols
    df = make_sample_prices([ticker.upper()])[ticker.upper()]
    df = df.rename(columns={"open": "Open", "high": "High", "low": "Low", "close": "Close",
                            "adj_close": "Adj Close", "volume": "Volume"})
    df.index = df.index.tz_localize("America/New_York")
    start, end = data.resolve_dates(start, end)
    return df.loc[str(start):str(end)]


@pytest.fixture
def app(tmp_path, monkeypatch):
    """App using a temporary database, with Yahoo Finance replaced by fake_yahoo."""
    calls = []

    def fetch(ticker, start=None, end=None):
        calls.append(ticker.upper())
        return fake_yahoo(ticker, start, end)

    monkeypatch.setattr(data, "fetch_prices", fetch)
    app = create_app()
    app.config.update(TESTING=True, DATABASE=str(tmp_path / "test.db"), DEMO_MODE=False)
    with app.app_context():
        data.init_db()
    app.fetch_calls = calls
    return app


@pytest.fixture
def client(app):
    return app.test_client()
