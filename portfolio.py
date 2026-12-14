"""CSV ingestion and long-only portfolio accounting, independent of Streamlit."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyxirr


def today():
    return pd.Timestamp(datetime.now(ZoneInfo("America/New_York")).date())


@dataclass
class Portfolio:
    rows: pd.DataFrame
    snapshot: bool

    @property
    def symbols(self):
        return sorted(self.rows.symbol.unique())

    @property
    def start(self):
        return today() - timedelta(days=14) if self.snapshot else self.rows.date.min()

    @property
    def duplicates(self):
        return int(self.rows.drop(columns="sector").duplicated().sum())


def check(invalid, message):
    if invalid.any():
        raise ValueError(f"Row {invalid[invalid].index[0] + 2}: {message}")


def parse_csv(raw: bytes) -> Portfolio:
    try:
        frame = pd.read_csv(BytesIO(raw), dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except (UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise ValueError("Use a comma-separated UTF-8 file with a header row.") from exc
    frame.columns = frame.columns.str.strip().str.lower()
    if (
        frame.empty
        or not isinstance(frame.index, pd.RangeIndex)
        or frame.columns.duplicated().any()
    ):
        raise ValueError("Check that your file has data and the columns match the header.")
    snapshot = {"shares", "average_cost_usd"} <= set(frame) and "action" not in frame
    required = (
        {"symbol", "shares", "average_cost_usd"}
        if snapshot
        else {"date", "symbol", "action", "quantity", "price"}
    )
    missing = required - set(frame)
    if missing:
        raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
    frame["symbol"] = frame.symbol.str.strip().str.upper()
    check(~frame.symbol.str.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}"), "invalid US ticker symbol.")
    frame["symbol"] = frame.symbol.str.replace(".", "-", regex=False)
    if "sector" not in frame:
        frame["sector"] = ""
    frame["sector"] = frame.sector.str.strip()
    numeric = (
        ["shares", "average_cost_usd"] if snapshot else ["quantity", "price", "fees", "dividend"]
    )
    if snapshot and "sample_price_usd" in frame:
        numeric.append("sample_price_usd")
    for col in numeric:
        if col not in frame:
            frame[col] = "0"
        vals = frame[col].str.strip()
        if not snapshot:
            vals = vals.replace("", "0")
        vals = pd.to_numeric(vals, errors="coerce").astype(float)
        check(~np.isfinite(vals) | (vals < 0) | (vals > 1e12), f"check the amount in {col}.")
        frame[col] = vals
    if snapshot:
        check(frame.symbol.duplicated(), "use one row per symbol in a holdings snapshot.")
        check(frame.shares <= 0, "shares must be positive.")
        if "sample_price_usd" in frame:
            check(frame.sample_price_usd <= 0, "sample price must be positive.")
        return Portfolio(frame[["symbol", "sector", *numeric]], True)
    frame["date"] = pd.to_datetime(frame.date.str.strip(), format="%Y-%m-%d", errors="coerce")
    check(
        frame.date.isna() | (frame.date > today()) | (frame.date.dt.year < 1900),
        "enter a valid date through today in YYYY-MM-DD format.",
    )
    frame["action"] = frame.action.str.strip().str.upper()
    check(~frame.action.isin(["BUY", "SELL", "DIVIDEND"]), "use BUY, SELL or DIVIDEND.")
    div = frame.action == "DIVIDEND"
    check(
        div & ((frame.dividend <= 0) | (frame.quantity != 0) | (frame.price != 0)),
        "enter the total dividend and leave quantity and price at zero.",
    )
    check(
        ~div & ((frame.quantity <= 0) | (frame.price <= 0) | (frame.dividend != 0)),
        "trades require positive quantity and price, with dividend set to zero.",
    )
    if not (frame.action == "BUY").any():
        raise ValueError("Include the original purchases in your transaction history.")
    return Portfolio(
        frame[["date", "symbol", "action", *numeric, "sector"]].sort_values("date", kind="stable"),
        False,
    )


@dataclass
class Prices:
    close: pd.DataFrame
    splits: pd.DataFrame
    spy: pd.Series
    fetched: datetime | None = None


@dataclass
class Analysis:
    holdings: pd.DataFrame
    history: pd.DataFrame
    totals: dict
    as_of: pd.Timestamp


def ledger(rows, splits):
    """Convert trade quantities to current share units to match Yahoo's split-adjusted Close."""
    events = []
    balances = {}
    realized = 0.0
    factors = {}
    for symbol in splits:
        ratios = splits[symbol].dropna()
        ratios = ratios[ratios > 0].sort_index()
        if not ratios.empty:
            factors[symbol] = ratios
    for row in rows.itertuples():
        shares, basis = balances.get(row.symbol, (0.0, 0.0))
        ratios = factors.get(row.symbol)
        factor = 1 if ratios is None else ratios[ratios.index > row.date].prod()
        qty = row.quantity * factor
        gross = row.price * row.quantity
        if row.action == "BUY":
            shares += qty
            basis += gross + row.fees
            flow = -(gross + row.fees)
        elif row.action == "SELL":
            if shares <= 0 or qty - shares > max(1e-10, shares * 1e-12):
                raise ValueError(
                    f"Row {row.Index + 2}: sale exceeds available {row.symbol} shares on {row.date.date()}. Check purchases and splits."
                )
            removed = min(qty / shares, 1) * basis
            shares -= qty
            basis -= removed
            if shares < 1e-10:
                shares = basis = 0.0
            flow = gross - row.fees
            realized += flow - removed
        else:
            flow = row.dividend - row.fees
        events.append((row.date, row.symbol, shares, flow))
        balances[row.symbol] = shares, basis
    positions = pd.DataFrame.from_dict(balances, orient="index", columns=["shares", "basis"])
    events = pd.DataFrame(events, columns=["date", "symbol", "shares", "flow"])
    return positions[positions.shares > 0].copy(), events, realized


def benchmark(spy, net, calendar):
    """Invest the same net contributions in a dividend-adjusted S&P 500 ETF."""
    quote = spy.dropna().reindex(calendar, method="ffill")
    if quote.isna().any() or (quote <= 0).any():
        return None
    units = (net / quote).cumsum()
    if units.min() < -1e-9:
        return None
    return units * quote


def analyze(book: Portfolio, prices: Prices, adjusted=False) -> Analysis:
    rows = book.rows
    close = prices.close.sort_index().reindex(columns=book.symbols)
    close = close.where((close > 0) & np.isfinite(close)).dropna(how="all")
    if close.empty:
        raise ValueError("Market prices are unavailable. Check ticker symbols and refresh.")
    as_of = close.index[-1]
    history = pd.DataFrame()
    totals = {}
    if book.snapshot:
        positions = rows.set_index("symbol")[["shares"]].copy()
        positions["basis"] = positions.shares * rows.set_index("symbol").average_cost_usd
    else:
        positions, events, realized = ledger(rows, pd.DataFrame() if adjusted else prices.splits)
        if rows.date.max() > as_of:
            raise ValueError(
                "The latest transaction is newer than the available quotes. Refresh after the next market update."
            )
        calendar = close.index.union(pd.DatetimeIndex(events.date.unique())).sort_values()
        calendar = calendar[calendar >= book.start]
        qty = events.pivot_table(index="date", columns="symbol", values="shares", aggfunc="last")
        qty = qty.reindex(calendar).ffill().fillna(0)
        daily = close.reindex(calendar, method="ffill").ffill(limit=5)
        gaps = (qty > 0) & daily.isna()
        if gaps.any().any():
            raise ValueError(
                "Missing historical prices while held: "
                + ", ".join(gaps.columns[gaps.any()])
                + ". Check symbols and dates or refresh prices."
            )
        flows = events.groupby("date").flow.sum()
        net = -flows.reindex(calendar, fill_value=0)
        history["Portfolio value"] = (qty * daily).sum(axis=1)
        history["Net investment"] = net.cumsum()
        comparison = benchmark(prices.spy, net, calendar)
        if comparison is not None:
            history["S&P 500 (SPY)"] = comparison
        cash = -net.copy()
        cash.iloc[-1] += history["Portfolio value"].iloc[-1]
        cash = cash[cash != 0]
        irr = None
        if len(cash) > 1 and cash.min() < 0 < cash.max():
            irr = pyxirr.xirr(cash.index.date, cash.values, silent=True)
        buys = rows.action == "BUY"
        sells = rows.action == "SELL"
        gross = rows.price * rows.quantity
        investment = (gross + rows.fees)[buys].sum()
        proceeds = gross[sells].sum() + rows.dividend.sum() - rows.fees[~buys].sum()
        totals = {
            "investment": investment,
            "sales": gross[sells].sum(),
            "proceeds": proceeds,
            "dividends": rows.dividend.sum(),
            "realized": realized,
            "irr": irr,
            "profit": history["Portfolio value"].iloc[-1] + proceeds - investment,
        }
    latest = close.iloc[-1].reindex(positions.index)
    if latest.isna().any():
        raise ValueError(
            "No current price for "
            + ", ".join(latest.index[latest.isna()])
            + ". Check tickers or refresh."
        )
    positions["price"] = latest
    positions["avg"] = positions.basis / positions.shares
    positions["value"] = positions.price * positions.shares
    positions["gain"] = positions.value - positions.basis
    positions["return"] = positions.gain / positions.basis.replace(0, np.nan)
    positions["weight"] = positions.value / positions.value.sum()
    sectors = rows[rows.sector != ""].groupby("symbol").sector.last()
    positions["sector"] = sectors.reindex(positions.index).fillna("Other")
    positions.index.name = "symbol"
    return Analysis(positions.sort_values("value", ascending=False), history, totals, as_of)
