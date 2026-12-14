"""Local portfolio dashboard. Run with uv run streamlit run app.py."""

from pathlib import Path

import pandas as pd
import streamlit as st

import charts
import data
from portfolio import analyze, parse_csv, today

st.set_page_config(page_title="Folio | Portfolio analyzer", page_icon="📈", layout="wide")
st.html(Path(__file__).with_name("style.css"))
PLOT = {"displayModeBar": False, "responsive": True}
TABS = ["Transactions", "Portfolio overview", "Historical performance"]


def money(v):
    return ("-$" if v < 0 else "$") + f"{abs(v):,.2f}"


def percent(v):
    return f"{v:+.2%}" if pd.notna(v) else "—"


def cards(items, key):
    for col, (label, value, signed, help_text) in zip(st.columns(len(items)), items):
        tone = "plain" if signed is None else ("positive" if signed >= 0 else "negative")
        with col.container(key=f"{tone}_{key}_{label.replace(' ', '_')}"):
            st.metric(label, value, border=True, help=help_text)


def price_status(result, prices, warning):
    if warning:
        st.warning(warning)
    if prices.fetched:
        checked = prices.fetched.astimezone().strftime("%b %d, %I:%M %p")
        st.caption(
            f"Yahoo Finance  ·  Prices as of {result.as_of:%b %d, %Y}  ·  Checked {checked} local time  ·  USD"
        )
        if (today() - result.as_of).days > 4:
            st.warning(
                "The newest quote is more than four days old. Refresh or check the listed symbols."
            )
    else:
        st.caption("CSV snapshot  ·  Prices supplied in the file  ·  USD")


def show_table(frame):
    frame = frame.copy()
    if "date" in frame:
        frame["date"] = frame.date.dt.date
    st.dataframe(
        frame.rename(columns=lambda c: c.replace("_", " ").title()),
        hide_index=True,
        width="stretch",
        height=min(430, 38 + 35 * len(frame)),
    )


def uploader():
    file = st.file_uploader(
        "Upload a transaction history or holdings snapshot",
        type=["csv"],
        key=f"upload{st.session_state.get('generation', 0)}",
    )
    if file is None:
        return
    raw = file.getvalue()
    try:
        incoming = parse_csv(raw)
    except ValueError as exc:
        st.error(str(exc))
        return
    st.write(f"**Preview** · {len(incoming.rows):,} rows · {len(incoming.symbols)} symbols")
    show_table(incoming.rows.head(8))
    adjusted = False
    if not incoming.snapshot:
        adjusted = st.checkbox("Trade prices and quantities already reflect all stock splits")
    if incoming.duplicates:
        st.warning(f"{incoming.duplicates} repeated row(s). Importing will count every row.")
        if not st.checkbox("Include repeated transactions"):
            return
    if st.button("Save and open portfolio", type="primary", icon=":material/save:"):
        try:
            if not incoming.snapshot:
                with st.spinner("Checking trade balances and market history…"):
                    prices, _ = data.market(incoming)
                    analyze(incoming, prices, adjusted)
            saved_id = data.save(file.name, raw, adjusted)
        except (OSError, ValueError) as exc:
            st.error(str(exc))
            return
        st.session_state.next_book = saved_id
        st.session_state.generation = st.session_state.get("generation", 0) + 1
        st.rerun()


def transactions(book, key, adjusted):
    with st.container(border=True, key="panel_import"):
        left, right = st.columns([1.55, 1], gap="large")
        with left:
            st.subheader("Import a portfolio")
            st.caption(
                "Each file opens as a separate portfolio. Existing imports are kept locally."
            )
            uploader()
        with right:
            st.subheader("CSV templates")
            st.caption("Use dated trades for lifetime returns or a snapshot for current holdings.")
            with st.container(horizontal=True):
                for name, path in [
                    ("Transactions CSV", data.SAMPLE),
                    ("Snapshot CSV", data.SNAPSHOT),
                ]:
                    st.download_button(
                        name,
                        path.read_bytes(),
                        path.name,
                        "text/csv",
                        icon=":material/download:",
                        on_click="ignore",
                    )
            with st.expander("Format and privacy"):
                st.write(
                    "Use YYYY-MM-DD, symbol, action (BUY, SELL, DIVIDEND), quantity and price. Fees, dividend and sector are optional columns. Enter dividends as total USD and leave price and quantity blank. Use trade-date share counts unless you select split-adjusted input."
                )
                st.write(
                    "Only market data requests for symbols and dates go to Yahoo Finance. Imported files are stored unencrypted on this computer in .data."
                )
    rows = book.rows
    if book.snapshot:
        st.subheader("Snapshot holdings")
        st.caption("Upload a dated transaction file to unlock historical performance.")
        show_table(rows)
        return
    st.subheader("Transaction history")
    a, b, c = st.columns([1, 1, 1.3])
    symbols = a.multiselect("Symbol", book.symbols, placeholder="All symbols", key=f"sym{key}")
    actions = b.multiselect(
        "Action", ["BUY", "SELL", "DIVIDEND"], placeholder="All actions", key=f"act{key}"
    )
    dates = c.date_input(
        "Period", value=(book.start.date(), rows.date.max().date()), key=f"dates{key}"
    )
    if symbols:
        rows = rows[rows.symbol.isin(symbols)]
    if actions:
        rows = rows[rows.action.isin(actions)]
    if len(dates) == 2:
        rows = rows[rows.date.dt.date.between(*dates)]
    st.caption(
        f"{len(rows)} of {len(book.rows)} entries  ·  {'Split-adjusted input' if adjusted else 'Trade-date quantities'}  ·  USD"
    )
    if len(rows):
        show_table(rows.sort_values("date", ascending=False, kind="stable"))
    else:
        st.info("No transactions match these filters.")


def overview(result):
    h = result.holdings
    if h.empty:
        st.info("All positions are closed. See Historical performance for realized gains.")
        return
    value, cost, gain = h.value.sum(), h.basis.sum(), h.gain.sum()
    cards(
        [
            (
                "Portfolio value",
                money(value),
                None,
                "Market value of open positions, excluding cash.",
            ),
            (
                "Cost basis",
                money(cost),
                None,
                "Remaining weighted average cost including purchase fees.",
            ),
            ("Unrealized gain", money(gain), gain, "Market value less cost basis."),
            (
                "Unrealized return",
                percent(gain / cost if cost else None),
                gain,
                "Unrealized gain divided by open cost basis.",
            ),
        ],
        "overview",
    )
    left, right = st.columns(2)
    with left.container(border=True, key="panel_allocation"):
        title, ctrl = st.columns([1, 1], vertical_alignment="center")
        title.subheader("Allocation")
        with ctrl.container(horizontal=True, horizontal_alignment="right"):
            mode = st.segmented_control(
                "Allocation grouping",
                ["Stock", "Sector"],
                default="Stock",
                label_visibility="collapsed",
                required=True,
            )
        st.plotly_chart(
            charts.allocation(h, "symbol" if mode == "Stock" else "sector"),
            config=PLOT,
            key="allocation",
        )
    with right.container(border=True, key="panel_performance"):
        title, ctrl = st.columns([1.1, 1], vertical_alignment="center")
        title.subheader("Position performance")
        with ctrl.container(horizontal=True, horizontal_alignment="right"):
            mode = st.segmented_control(
                "Performance metric",
                ["Return", "Gain ($)"],
                default="Return",
                label_visibility="collapsed",
                required=True,
            )
        st.plotly_chart(charts.performance_bars(h, mode), config=PLOT, key="bars")
        if len(h) > 16:
            st.caption("Showing the eight highest and eight lowest positions.")
    title, search = st.columns([3, 1], vertical_alignment="center")
    title.subheader(f"Holdings  ·  {len(h)}")
    query = search.text_input(
        "Search holdings",
        placeholder="Search ticker",
        label_visibility="collapsed",
        icon=":material/search:",
    )
    h = h[h.index.str.contains(query.strip().upper(), regex=False)]
    labels = {
        "symbol": "Symbol",
        "shares": "Quantity",
        "avg": "Avg. cost",
        "basis": "Cost basis",
        "price": "Price",
        "value": "Market value",
        "gain": "Gain / loss",
        "return": "Return",
        "weight": "Weight",
        "sector": "Sector",
    }
    table = h.reset_index()[list(labels)].rename(columns=labels)
    for c in ["Return", "Weight"]:
        table[c] = table[c] * 100
    config = {
        c: st.column_config.NumberColumn(format="dollar")
        for c in ["Avg. cost", "Cost basis", "Price", "Market value", "Gain / loss"]
    }
    config["Quantity"] = st.column_config.NumberColumn(format="plain")
    for c in ["Return", "Weight"]:
        config[c] = st.column_config.NumberColumn(format="%.2f%%")

    def color(v):
        return "color: #23b59b" if v >= 0 else "color: #f27886"

    st.dataframe(
        table.style.map(color, subset=["Gain / loss", "Return"]),
        hide_index=True,
        column_config=config,
        width="stretch",
        height="auto",
    )


def historical(result):
    t = result.totals
    history = result.history
    cards(
        [
            (
                "Lifetime investment",
                money(t["investment"]),
                None,
                "All purchases including buy fees.",
            ),
            ("Total sales", money(t["sales"]), None, "Gross sale amounts before fees."),
            (
                "Lifetime proceeds",
                money(t["proceeds"]),
                None,
                "Sales and dividends less their fees.",
            ),
            (
                "Annualized XIRR",
                percent(t["irr"]),
                t["irr"],
                "Money-weighted annual return using dated cash flows and the remaining market value.",
            ),
        ],
        "flows",
    )
    with st.container(border=True, key="panel_history"):
        title, toggle = st.columns([2, 1], vertical_alignment="center")
        title.subheader("Portfolio value over time")
        available = "S&P 500 (SPY)" in history
        with toggle.container(horizontal=True, horizontal_alignment="right"):
            spy = st.toggle("Compare with S&P 500", value=available, disabled=not available)
        end = history.index[-1]
        ranges = {f"{n}M": end - pd.DateOffset(months=n) for n in [1, 3, 6]}
        ranges["YTD"] = end.replace(day=1, month=1)
        ranges.update({f"{n}Y": end - pd.DateOffset(years=n) for n in [1, 3, 5]})
        ranges["All"] = history.index[0]
        choice = st.segmented_control(
            "Chart range", list(ranges), default="All", required=True, label_visibility="collapsed"
        )
        st.plotly_chart(
            charts.trend(history.loc[ranges[choice] :], spy),
            config=PLOT,
            key="trend",
        )
        st.caption(
            "Net investment subtracts sales and dividends after fees from purchases. Range changes apply to the chart only."
        )
        if spy and available:
            st.caption(
                "SPY models the same cash flows invested in an S&P 500 ETF with distributions reinvested."
            )
        if not available:
            st.caption(
                "Comparison unavailable for missing SPY prices or withdrawals above the simulated balance."
            )
    unreal = result.holdings.gain.sum()
    cards(
        [
            (
                "Lifetime profit",
                money(t["profit"]),
                t["profit"],
                "Current value plus proceeds less all purchases.",
            ),
            (
                "Realized gain",
                money(t["realized"]),
                t["realized"],
                "Net sales less the weighted average cost of shares sold.",
            ),
            ("Unrealized gain", money(unreal), unreal, None),
            ("Dividends", money(t["dividends"]), None, "Gross payouts entered in the file."),
        ],
        "returns",
    )
    if t["irr"] is None:
        st.caption(
            "XIRR is unavailable when the dated cash flows do not yield a valid annualized rate."
        )


def main():
    saved = data.saved()
    choices = {
        **{i: f"{name} · #{i}" for i, name in saved.items()},
        "sample": "Sample portfolio",
        "snapshot": "Sample snapshot",
    }
    if "next_book" in st.session_state:
        st.session_state.book = st.session_state.pop("next_book")
        st.session_state.view = TABS[1]
        st.toast("Portfolio saved locally", icon=":material/check_circle:")
    logo, select, refresh_col = st.columns([2.6, 1.35, 1], vertical_alignment="center")
    logo.html(
        """<div class="brand"><div class="mark"><i></i><i></i><i></i></div>
        <div><strong>Folio</strong><small>US stock portfolio analyzer</small></div></div>"""
    )
    key = select.selectbox(
        "Active portfolio",
        list(choices),
        format_func=choices.get,
        key="book",
        label_visibility="collapsed",
    )
    raw, adjusted = data.read(key)
    book = parse_csv(raw)
    has_csv_price = book.snapshot and "sample_price_usd" in book.rows
    use_csv = has_csv_price and st.session_state.get(f"csv{key}", True)
    tx, ov, hist = st.tabs(TABS, default=TABS[1], key="view", on_change="rerun")
    refresh = refresh_col.button(
        "Refresh prices",
        icon=":material/refresh:",
        width="stretch",
        disabled=use_csv or tx.open or (hist.open and book.snapshot),
    )
    if tx.open:
        with tx:
            transactions(book, key, adjusted)
        return
    if hist.open and book.snapshot:
        with hist:
            st.info(
                "This snapshot has no transaction dates. Upload a dated CSV in Transactions or select Sample portfolio to see this view."
            )
        return
    with ov if ov.open else hist:
        if has_csv_price:
            use_csv = st.toggle("Use prices from the CSV", value=True, key=f"csv{key}")
        try:
            if use_csv:
                prices, warning = data.csv_prices(book), ""
            else:
                with st.spinner("Loading Yahoo Finance prices…"):
                    prices, warning = data.market(book, refresh)
            result = analyze(book, prices, adjusted)
        except (ValueError, OSError) as exc:
            st.error(str(exc))
            st.info("Retry with Refresh prices. For an offline example, choose Sample snapshot.")
            return
        price_status(result, prices, warning)
        if ov.open:
            overview(result)
        elif hist.open:
            historical(result)


if __name__ == "__main__":
    main()
