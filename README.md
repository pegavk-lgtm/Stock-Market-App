# Stock Market App

Folio is a local Streamlit dashboard for US stock portfolios. Import a CSV, review holdings by stock or sector, and compare historical performance with the S&P 500. The app tracks long positions in USD.

[Watch the Folio demo](https://raw.githubusercontent.com/pegavk-lgtm/Stock-Market-App/main/output/video/Folio-demo.mp4) (2:04, silent, 1080p) to see how to launch the app, import a sample CSV and explore all three tabs.

![Folio portfolio overview with fictional sample holdings](docs/screenshots/overview.jpg)

[Transactions screenshot](docs/screenshots/transactions.jpg) · [Historical performance screenshot](docs/screenshots/history.jpg) · [Architecture diagram](system%20design/stock-portfolio-architecture.png)

See the [illustrated project guide](docs/Folio-project-guide.md) or [open the PDF](output/pdf/Folio-project-guide.pdf) for the sample import walkthrough, screenshots of all three tabs and a guide to the code.

## Start

Install [uv](https://docs.astral.sh/uv/) and download or clone the repository. On Windows, double-click **start.cmd** in the project folder to launch Folio. On any supported platform, you can also run these commands from the project directory.

```sh
uv sync --locked
uv run streamlit run app.py
```

Open the local address printed by Streamlit, usually [127.0.0.1:8501](http://127.0.0.1:8501). Use the menu in the top right for theme settings. Stop a foreground server with Ctrl+C.

## Try the app

- **Transactions** accepts a UTF-8 CSV up to 10 MB. Review the first eight rows and any warnings, then select **Save and open portfolio**. Each distinct file is a separate portfolio. To add transactions, upload the full updated history. Reimporting identical bytes with the same split setting reopens the saved copy.
- **Portfolio overview** shows open positions. Switch allocation between stocks and sectors, compare gains in dollars or percent, filter by ticker and sort by clicking a column header. For more than seven categories, the chart groups smaller allocations under Remaining. Individual stock weights stay available in the table.
- **Historical performance** shows lifetime totals and a date-range chart. The SPY comparison tracks the same net contributions invested in an S&P 500 ETF with distributions reinvested. It is hidden when prices are unavailable or a withdrawal would overdraw the benchmark.

The portfolio selector includes two examples. [Sample transactions](sample_transactions.csv) contains fictional trades and payouts for 15 stocks. [Sample snapshot](sample_us_stocks_portfolio.csv) uses the original CSV's illustrative quotes for an offline overview. Turn off **Use prices from the CSV** to request market prices. A snapshot has no timeline or annualized return.

## Transaction format

Use one row per event, with same-day events in execution order. Use a period for decimals and omit currency signs and thousands separators.

| Column | Meaning |
| --- | --- |
| date | Trade or payment date in YYYY-MM-DD format |
| symbol | US ticker using Yahoo Finance conventions, e.g. BRK-B |
| action | BUY, SELL or DIVIDEND |
| quantity | Positive share count including fractions, blank or zero for dividends |
| price | USD per share, blank or zero for dividends |
| fees | Optional fee for this event in USD |
| dividend | Total gross USD received for a DIVIDEND row, zero or blank for trades |
| sector | Optional grouping for the allocation chart. The last non-empty value wins |

Include original purchases for every position. Record reinvestment as a dividend and a purchase. By default, enter actual trade-date quantities and prices. The app applies later Yahoo splits to share counts to match the split-adjusted daily Close. If all of your transactions already reflect subsequent splits, check the corresponding box at import. Refresh such a file after another split. Do not mix both conventions.

Snapshot files require symbol, shares and average_cost_usd. Sector and sample_price_usd are optional. Totals are recomputed from shares and unit prices.

## Accounting and privacy

- Portfolio value is the market value of stocks, excluding cash. Purchases including fees are contributions. Sales and dividends after fees are withdrawals. Reinvested money counts toward cumulative purchases.
- Partial sales remove cost at the weighted average per share. Realized gains use net sale amounts. This tracks investment performance and does not implement tax-lot reporting.
- Lifetime proceeds include gross sales and dividends less their fees. Profit equals final market value plus proceeds minus purchases including fees. XIRR uses the dates of those net flows and adds final holdings value on the last quote date. A dash indicates no rate could be calculated. Unusual cash-flow patterns can yield multiple rates.
- Daily prices may be delayed. Check the price date above the cards. Only CSV dividends are included. Prices are cached for 15 minutes, with manual refresh and a warning if the app reuses an older cache after a failure. Missing quotes can prevent analysis, particularly for delisted tickers. Short sales, transfers, mergers, options and non-USD accounts are unsupported.
- The server listens on loopback. Imported CSV files are stored unencrypted in `.data/portfolios.sqlite3`. Market data and provider caches also live in `.data`. Keep this directory private. Yahoo Finance receives requests for tickers and date ranges. Trade quantities, amounts and the CSV stay local.

## Development

The uv lockfile pins dependencies. On this workspace use `.venv\Scripts\python.exe -m pytest -q` or use `uv run pytest -q` with a system uv installation. Tests use temporary storage and offline quote fixtures.
