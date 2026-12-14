"""Local import storage and Yahoo Finance daily market data."""

import hashlib
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pandas as pd

from portfolio import Prices, today

ROOT = Path(__file__).resolve().parent
DATA = ROOT / ".data"
SAMPLE = ROOT / "sample_transactions.csv"
SNAPSHOT = ROOT / "sample_us_stocks_portfolio.csv"


def connect():
    DATA.mkdir(exist_ok=True)
    connection = sqlite3.connect(DATA / "portfolios.sqlite3")
    connection.execute(
        """CREATE TABLE IF NOT EXISTS imports (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, contents BLOB NOT NULL,
        adjusted INTEGER NOT NULL, UNIQUE (contents, adjusted))"""
    )
    return connection


def saved():
    with closing(connect()) as db:
        return dict(db.execute("SELECT id, name FROM imports ORDER BY id DESC"))


def save(name, contents, adjusted):
    with closing(connect()) as db, db:
        db.execute(
            "INSERT OR IGNORE INTO imports(name, contents, adjusted) VALUES(?,?,?)",
            (name, contents, adjusted),
        )
        return db.execute(
            "SELECT id FROM imports WHERE contents=? AND adjusted=?", (contents, adjusted)
        ).fetchone()[0]


def read(key):
    if key in ("sample", "snapshot"):
        return (SAMPLE if key == "sample" else SNAPSHOT).read_bytes(), False
    with closing(connect()) as db:
        return db.execute("SELECT contents, adjusted FROM imports WHERE id=?", (key,)).fetchone()


def csv_prices(book):
    quote = book.rows.set_index("symbol").sample_price_usd
    return Prices(pd.DataFrame([quote], index=[today()]), pd.DataFrame(), pd.Series(dtype=float))


def download(symbols, start):
    import yfinance as yf

    yf.set_tz_cache_location(str(DATA / "yahoo"))
    tickers = sorted(set(symbols) | {"SPY"})
    frame = yf.download(
        tickers,
        start=start.date().isoformat(),
        auto_adjust=False,
        actions=True,
        progress=False,
        threads=5,
        timeout=10,
        group_by="column",
        multi_level_index=True,
    )
    if frame is None or frame.empty or "Close" not in frame or "Stock Splits" not in frame:
        raise ValueError("Yahoo Finance returned no usable prices or split history.")
    frame.index = pd.to_datetime(frame.index).tz_localize(None).normalize()
    close = frame["Close"].reindex(columns=symbols)
    missing = close.columns[close.isna().all()]
    if len(missing):
        raise ValueError(
            "No Yahoo Finance history for "
            + ", ".join(missing)
            + ". Check the symbols or try again later."
        )
    result = close.add_prefix("close_")
    splits = frame["Stock Splits"].reindex(columns=symbols)
    if splits.isna().all().any():
        raise ValueError("Split history is incomplete. Please refresh prices.")
    result = result.join(splits.add_prefix("split_"))
    result["spy"] = frame.get(("Adj Close", "SPY"), float("nan"))
    return result.sort_index()


def market(book, refresh=False):
    """Reuse a complete local quote set for 15 minutes, retaining it on a failed refresh."""
    start = book.start - timedelta(days=7)
    key = (",".join(book.symbols) + str(start.date())).encode()
    DATA.mkdir(exist_ok=True)
    path = DATA / (hashlib.sha256(key).hexdigest() + ".parquet")
    stamp = path.stat().st_mtime if path.exists() else 0
    cached = None
    if stamp:
        try:
            cached = pd.read_parquet(path)
        except (ValueError, OSError):
            pass
    warning = ""
    if refresh or cached is None or datetime.now().timestamp() - stamp > 900:
        try:
            fresh = download(book.symbols, start)
        except Exception as exc:
            if cached is None:
                raise ValueError(f"Could not load Yahoo Finance data. {exc}") from exc
            warning = f"Refresh failed. Showing saved prices. {exc}"
        else:
            temp = path.with_suffix(f".{uuid4().hex}.tmp")
            fresh.to_parquet(temp)
            temp.replace(path)
            cached = fresh
            stamp = path.stat().st_mtime
    prices = Prices(
        cached.filter(regex="^close_").rename(columns=lambda c: c[6:]),
        cached.filter(regex="^split_").rename(columns=lambda c: c[6:]),
        cached["spy"],
        datetime.fromtimestamp(stamp, UTC),
    )
    return prices, warning
