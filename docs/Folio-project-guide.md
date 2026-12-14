# Folio stock portfolio analyzer

Folio turns a CSV of US stock trades into a view of what you own, how much you invested and how your portfolio changed over time. The app runs locally and values long positions in US dollars. It excludes uninvested cash.

![Portfolio overview with the sample selector, four summary cards, allocation by stock and returns by position](screenshots/overview.jpg)

*The demo uses 38 fictional transactions in 15 stocks and Yahoo Finance prices from December 11, 2026.*

### Start with the sample portfolio

Double-click `start.cmd` in the project folder. If Folio is already running, open `http://127.0.0.1:8501`. Select **Sample portfolio** in the upper right to explore all three tabs without importing a file.

### Read the portfolio overview

The sample holdings are worth **$63,756.30** against a remaining cost basis of **$42,548.57**. The difference is **$21,207.73** in unrealized gains, or **49.84%** of that cost basis.

Switch **Stock** to **Sector** to regroup the donut by market value. Microsoft has the largest individual weight at 13.8%. The chart groups smaller positions under **Remaining**. Use **Return** or **Gain ($)** to compare percentage returns or dollar gains.

Scroll to **Holdings** and search for AAPL. The sample owns 25 shares at an average cost of $161.21. At $338.65 per share, the position is worth $8,466.25. Click a column heading to sort the table.

## Import a transaction history

The **Transactions** tab combines the upload area, downloadable CSV templates and a filterable history. The example below shows the sample portfolio already selected.

![Transactions tab with the Upload button on the left, CSV templates on the right and the transaction history below](screenshots/transactions.jpg)

*Transactions. The sample contains 24 buys, 7 sales and 7 dividend payments. Filter the rows by symbol, action or period.*

### Upload the sample file

1. Choose **Upload** and select `sample_transactions.csv` from the project folder. The **Transactions CSV** button also downloads this example. Use a UTF-8 CSV up to 10 MB.
2. Check the preview of the first eight rows. The sample begins with 25 AAPL shares bought at $171.50 on January 10, 2022. Leave the split adjustment box unchecked for this file.
3. Resolve any row errors and review repeated transactions. Choose **Save and open portfolio** to validate the history, save it locally and open **Portfolio overview**.

### Prepare your own file

Include `date` (YYYY-MM-DD), `symbol`, `action`, `quantity` and `price`. Use BUY or SELL with positive quantities and unit prices. For DIVIDEND, put the gross USD payment in `dividend` and leave quantity and price blank. The `fees` and `sector` columns are optional.

Upload the full updated history each time. A distinct file creates a separate portfolio. Uploading the same file with the same split setting reopens the existing copy.

## Historical performance

The chart tracks daily stock value. The cards summarize the entire history, including proceeds from sales and dividends.

![Historical performance with lifetime totals, annualized XIRR, time ranges and the comparison with SPY](screenshots/history.jpg)

*The teal line shows stock value, the dotted line shows net investment and the purple line tracks SPY.*

### Reconcile the sample results

| Measure | Demo value | How Folio calculates it |
| --- | ---: | --- |
| Lifetime investment | $48,538.20 | Purchases including buy fees |
| Total sales | $7,639.80 | Sale amounts before fees |
| Lifetime proceeds | $7,765.52 | Sales plus dividends, less sale and dividend fees |
| Net investment | $40,772.68 | Lifetime investment less lifetime proceeds |
| Lifetime profit | $22,983.62 | Ending stock value less net investment |
| Annualized XIRR | 12.18% | Annual rate using dated cash flows and ending value |

The **49.84%** on the overview measures unrealized gains on open positions. The **12.18%** here accounts for when money entered or left the portfolio and expresses the result as an annual rate.

Select a range such as **1Y** to zoom the chart. The lifetime totals stay fixed. **Compare with S&P 500** models the same cash flows invested in SPY, an index fund, with distributions reinvested.

## How data moves through Folio

Folio combines the CSV with daily prices. Both analytical tabs use the same holdings and cash flows, so the last point on the value chart matches the portfolio total for the same quote date.

![Architecture showing how Streamlit combines local transactions and Yahoo Finance prices for both analytical views](../system%20design/stock-portfolio-architecture.png)

*Project architecture. The diagram shows the original design. The implemented app uses SQLite when you save an import.*

### Two ways to supply holdings

**Dated history.** Folio processes trades in date order and preserves file order within a day. A purchase increases shares and cost basis. A sale removes shares at their weighted average cost. A dividend adds a cash flow without changing the share count.

**Holdings snapshot.** Choose **Sample snapshot** or upload `sample_us_stocks_portfolio.csv`. Folio multiplies shares by the supplied prices for an offline overview. Turn off **Use prices from the CSV** to request market prices. Without dated transactions, the app cannot reconstruct lifetime returns.

### Storage and privacy

Folio stores saved CSVs unencrypted in `.data/portfolios.sqlite3`. Keep that folder private. Yahoo Finance receives ticker and date requests. Your CSV, quantities and transaction amounts remain on your computer.

## Tools and code structure

Folio runs on Python 3.12. Streamlit handles the interface, and uv manages dependencies. Separate modules read files, fetch quotes, calculate results and draw charts.

### Where to find each feature

| Project file | Tools | Responsibility |
| --- | --- | --- |
| `app.py` | Streamlit | Routes the three tabs, previews uploads and displays the selected portfolio. |
| `data.py` | SQLite, yfinance, Parquet | Saves and retrieves imports. Downloads and caches daily prices, splits and the SPY series. |
| `portfolio.py` | pandas, NumPy, PyXIRR | Validates rows, tracks shares and cost basis, and computes daily values, gains and XIRR. |
| `charts.py` | Plotly | Builds the allocation donut, position bars and portfolio history chart. |
| `style.css` and `.streamlit/config.toml` | CSS, Streamlit | Set the typography, colors, spacing, local server address and upload limit. |
| `pyproject.toml` and `uv.lock` | uv | Declare the Python requirements and record the resolved dependency versions. |
| `tests/` | pytest, Streamlit AppTest | Check accounting examples, invalid rows, cached prices, imports and reopening a saved portfolio. |

### Follow a transaction through the code

**1. Validate the input.** The uploader calls `parse_csv()` to identify the file type and check dates, tickers and amounts. The ledger rejects a sale that exceeds available shares.

**2. Match trades to prices.** The `market()` function reuses quotes for 15 minutes. **Refresh prices** requests a fresh set. If a request fails and a cached set exists, Folio displays a warning and the last saved quotes. Check the price date above the cards.

**3. Calculate and display results.** The `ledger()` function adjusts trade quantities for subsequent stock splits unless you marked the import as already adjusted. Then `analyze()` combines daily balances and prices. Only dividends entered in the CSV count toward portfolio proceeds.

### Run the project checks

From a terminal with uv installed, run `uv sync --locked`, then `uv run pytest -q`. The tests use temporary storage and offline prices. Run `uv run streamlit run app.py` to launch the dashboard.

The accounting model covers long-only stocks. Short sales, transfers, mergers, options, non-USD accounts and tax-lot reporting fall outside its scope.
