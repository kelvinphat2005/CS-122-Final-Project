# Financial Market Analysis Dashboard

> **To run the app, see [How to Run](#how-to-run).** It needs Python 3.12 or newer and takes about 3 minutes to set up.

## Authors
- Kelvin Phat
- Jonah Wong

## Project Description
Our app is a Flask web application that collects publicly available historical stock-market data from the web. The purpose of our app is to provide an easy way for users to access historical stock data and to view in an easy to understand way. Our app will also be able to analyze the collected stock data. This analysis includes the analysis of price changes, daily returns, moving averages, and volatility for selected stocks. It will display the results using tables and visualizations such as price charts, volume charts, and return comparisons. 

## Project Outline/Plan

### Interface
Our application will be created using Python and Flask. There will be at least two pages. One for the home page and another one for an analysis page. We will utilize HTML components for user interactivity including, but not limited to:
- start date selector
- end date selector 
- input boxes
- refresh/collect data button
- frequency drop-down
- charts
- drop downs
- form buttons
- navigation buttons

There will be two main pages:

1. Home Page - Users will be able to visualize stock market data, with controls that allow users to customize a date-range. Users will also be able to view information about stock prices and trading volume. 

2. Analysis Page - Our app will also analyze stock information, like price changes, returns, and daily averages. All this information will be visualized with graphs, tables, and charts.

### Data Collection & Storage Plan
#### Written by Kelvin Phat
Our program will utilize Yahoo Finance free plan via the `yfinance` Python package to retrieve 5 years of financial data, and more. To avoid being rate limited, our program will cache data locally and retrieve on a user defined interval or manually refreshed.

For each selected stock, the program will collect data relating to:
- the date
- opening price
- highest price
- lowest price
- closing price
- trading volume

This data will be stored using `SQLite`, after the data has been cleaned.


### Data Analysis and Visualization Plan
#### Written by Jonah Wong

Once stock data has been collected and stored, our tool will use **pandas** and **NumPy** to analyze it and **Matplotlib** (with **Plotly** for interactive charts) to visualize the results. The goal is to turn raw daily price data into clear metrics and charts that help a user understand how a stock has performed and how it compares to others.

#### Data Preparation
- Load stored price data (Date, Open, High, Low, Close, Adjusted Close, Volume) into a pandas DataFrame indexed by date.
- Clean the data by removing duplicate rows, handling missing values (e.g., market holidays) with forward-fill, and ensuring correct data types.
- Let the user filter the data by ticker symbol and date range (e.g., 1 month, 6 months, 1 year, 5 years).

#### Analysis
| Metric | Description | How It Will Be Calculated |
|---|---|---|
| Daily Returns | Percentage change in price from one day to the next | `pct_change()` on the closing price |
| Cumulative Returns | Total growth of an investment over the selected period | Running product of `(1 + daily return)` |
| Moving Averages | Smoothed price trends over 20, 50, and 200 days | `rolling(window).mean()` |
| Volatility | How much the price fluctuates (risk) | Standard deviation of daily returns, annualized |
| Relative Strength Index (RSI) | Momentum indicator showing whether a stock may be overbought or oversold | 14-day average gains vs. average losses |
| Summary Statistics | High, low, average price, and average volume for the period | `describe()`, `max()`, `min()`, `mean()` |
| Correlation | How closely multiple stocks move together | `corr()` on the daily returns of selected tickers |

#### Visualizations
1. **Price History Line Chart:** closing price over time, with optional 20/50/200-day moving average overlays.
2. **Candlestick Chart:** daily open, high, low, and close prices (interactive, using Plotly).
3. **Volume Bar Chart:** daily trading volume displayed beneath the price chart.
4. **Cumulative Return Comparison:** multiple stocks plotted on one chart to compare performance over the same period.
5. **Daily Returns Histogram:** the distribution of daily returns, showing how volatile a stock is.
6. **Correlation Heatmap:** a color-coded matrix showing how strongly selected stocks move together.
7. **RSI Chart:** RSI plotted over time with reference lines at 30 (oversold) and 70 (overbought).

#### Output to the User
- Key metrics will be displayed in a summary table alongside the charts in the interface.
- Users will be able to choose which stocks, time range, and indicators to display.
- Charts can be saved as PNG files, and analysis results can be exported to CSV.

#### Limitations
This tool analyzes **historical** data only and is intended for educational purposes. Past performance does not predict future results, and the tool does not provide investment advice.

# How to Run

These steps are written for **macOS** (Windows differences are noted). Run every command in **Terminal**.

### 1. Get the code
```bash
git clone https://github.com/kelvinphat2005/CS-122-Final-Project.git
cd CS-122-Final-Project
```

### 2. Create an environment with Python 3.12 or newer
The pinned packages (pandas 3, NumPy 2.5) need **Python 3.12+**. The `python3` that ships with macOS is 3.9, which is too old. Use **either** option:

**Option A: conda** (Anaconda / Miniconda)
```bash
conda create -n market-dashboard python=3.12 -y
conda activate market-dashboard
pip install -r requirements.txt
```

**Option B: venv** (needs Python 3.12+ from [python.org](https://www.python.org/downloads/) or `brew install python@3.12`)
```bash
python3.12 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```
Check the version with `python --version` after activating; it should say 3.12 or higher.

### 3. Start the app
```bash
python run.py
```
Then open **http://127.0.0.1:5001** in a browser.

- **Home page** (`/`): enter a ticker such as `AAPL`, choose dates and a frequency, click **Show**.
- **Analysis page** (`/analysis`): enter tickers such as `AAPL, MSFT, GOOGL`, click **Analyze**.

The first lookup of each stock downloads its history from Yahoo Finance (a few seconds); after that it loads from the local SQLite cache in `instance/main.db`. Stop the app with **Ctrl+C**.

### 4. Run the tests (optional)
```bash
pytest
```
All tests should pass. They replace Yahoo Finance with simulated data, so they run offline.

### Troubleshooting
| Problem | Fix |
|---|---|
| `ERROR: No matching distribution found for numpy==2.5.4` (or pandas) | Your Python is older than 3.12. Recreate the environment with Option A or B above. |
| `command not found: python` | Activate the environment first (step 2), or use `python3`. |
| `Address already in use` | Another program is using port 5001. Run `PORT=5002 python run.py` and open http://127.0.0.1:5002. |
| "No data found" for every stock | Check the internet connection, then click **Refresh data**. |
| No internet at all | `DEMO=1 python run.py` gives the Analysis page simulated prices (the Home page still needs internet). |

The app uses port **5001** instead of Flask's usual 5000 because macOS's AirPlay Receiver occupies port 5000.

# Using the App

### Home page (`/`)
Enter a ticker (e.g. `AAPL`), pick a start and end date and a frequency (daily, weekly or monthly), then click **Show**. The page shows a summary (start and end close, change, high, low, average volume), a price and volume chart, and a table of prices. **Refresh data** downloads the newest prices instead of using the saved copy.

### Analysis page (`/analysis`)
Enter one or more tickers separated by commas (up to 8), choose a time range, moving averages and RSI window, then click **Analyze**. The page shows:
- key metrics for the selected stock (switch stocks with the buttons under the form)
- price with moving averages, candlesticks with volume, a daily-returns histogram and RSI
- cumulative return comparison and a correlation heatmap (with 2 or more stocks)
- a summary table for every stock, with CSV downloads

Every chart has a camera icon in its toolbar for saving it as a PNG.

# Project Structure
```
run.py                  start the app
app/
  __init__.py           app setup (database, config, routes)
  data.py               download, clean, cache, load and resample prices       - Kelvin
  analysis.py           returns, moving averages, volatility, RSI, etc.        - Jonah
  visualization.py      Plotly charts                                          - Jonah
  sample_data.py        simulated prices for demo mode and tests               - Jonah
  routes.py             page routes: home (Kelvin), analysis + CSV downloads (Jonah)
  templates/home.html   home page                                              - Kelvin
  templates/base.html, analysis.html, static/style.css   analysis page        - Jonah
tests/                  pytest tests for the analysis code and the pages
```
