import pandas as pd
import pytest

import data
from portfolio import Prices, analyze, parse_csv

HEADER = "date,symbol,action,quantity,price,fees,dividend\n"


def book(lines):
    return parse_csv((HEADER + lines).encode())


def quotes():
    index = pd.to_datetime(["2023-01-03", "2023-06-01", "2024-01-03"])
    return Prices(
        pd.DataFrame({"AAPL": [100.0, 105.0, 110.0]}, index=index),
        pd.DataFrame(),
        pd.Series([10.0, 11.0, 12.0], index=index),
    )


def test_snapshot():
    p = parse_csv(data.SNAPSHOT.read_bytes())
    a = analyze(p, data.csv_prices(p))
    assert p.snapshot and a.history.empty and not a.totals
    assert a.holdings.value.sum() == 16997
    assert a.holdings.basis.sum() == 15936
    assert a.holdings.gain.sum() == 1061
    assert a.holdings.weight.sum() == pytest.approx(1)


def test_irr_and_benchmark():
    a = analyze(book("2023-01-03,AAPL,BUY,2.5,100,0,0"), quotes())
    assert a.totals["irr"] == pytest.approx(0.10)
    assert a.history["S&P 500 (SPY)"].tolist() == [250, 275, 300]
    assert a.history["Portfolio value"].tolist() == [250, 262.5, 275]
    assert a.totals["profit"] == 25


def test_partial_sales_same_day_order_fees_and_dividend():
    p = book(
        "2023-06-01,AAPL,BUY,5,110,1,0\n"
        "2023-06-01,AAPL,SELL,6,120,2,0\n"
        "2023-01-03,aapl,buy,10,95,2,0\n"
        "2024-01-03,AAPL,DIVIDEND,,,1,15"
    )
    a = analyze(p, quotes())
    assert a.holdings.loc["AAPL", "shares"] == 9
    assert a.holdings.loc["AAPL", "avg"] == pytest.approx(100.2)
    assert a.totals["realized"] == pytest.approx(116.8)
    assert a.totals["sales"] == 720
    assert a.totals["investment"] == 1503
    assert a.totals["proceeds"] == 732
    assert a.totals["profit"] == 219
    assert a.history["Net investment"].tolist() == [952, 785, 771]
    assert a.history["Portfolio value"].tolist() == [1000, 945, 990]


def test_full_sale():
    p = book("2023-01-03,AAPL,BUY,10,100,0,0\n2024-01-03,AAPL,SELL,10,110,0,0")
    a = analyze(p, quotes())
    assert a.holdings.empty
    assert a.history["Portfolio value"].iloc[-1] == 0
    assert a.totals["profit"] == 100
    assert a.totals["irr"] == pytest.approx(0.1)


def test_split_and_pre_adjusted():
    q = quotes()
    q.splits = pd.DataFrame({"AAPL": [0.0, 2.0, 0.0]}, index=q.close.index)
    raw = book("2023-01-03,AAPL,BUY,5,200,0,0\n2023-06-01,AAPL,SELL,6,105,0,0")
    adjusted = book("2023-01-03,AAPL,BUY,10,100,0,0\n2023-06-01,AAPL,SELL,6,105,0,0")
    a = analyze(raw, q)
    b = analyze(adjusted, q, True)
    assert a.holdings.loc["AAPL", "shares"] == 4
    assert a.history["Portfolio value"].tolist() == [1000, 420, 440]
    pd.testing.assert_frame_equal(a.holdings, b.holdings)
    pd.testing.assert_frame_equal(a.history, b.history)


@pytest.mark.parametrize(
    "row",
    [
        "2023-01-03,AAPL,BUY,1,-1,,",
        "bad,AAPL,BUY,1,1,,",
        "2023-01-03,AAPL,BUY,nan,1,,",
        "2023-01-03,AAPL,OTHER,1,2,,",
        "2023-01-03,AAPL,DIVIDEND,1,0,0,10",
        "2023-01-03,,BUY,1,2,,",
    ],
)
def test_invalid_rows(row):
    with pytest.raises(ValueError, match="Row 2"):
        book(row)


def test_oversell():
    with pytest.raises(ValueError, match="exceeds"):
        analyze(book("2023-01-03,AAPL,BUY,1,100,,\n2023-06-01,AAPL,SELL,2,100,,"), quotes())


def test_missing_price():
    q = quotes()
    q.close.iloc[0, 0] = float("nan")
    with pytest.raises(ValueError, match="Missing historical"):
        analyze(book("2023-01-03,AAPL,BUY,1,100,,"), q)


def test_duplicate_and_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA", tmp_path)
    raw = (HEADER + "2023-01-03,AAPL,BUY,1,100,,\n" * 2).encode()
    assert parse_csv(raw).duplicates == 1
    key = data.save("test", raw, False)
    assert data.save("other", raw, False) == key
    assert data.read(key) == (raw, False)
    assert data.saved() == {key: "test"}


def test_price_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA", tmp_path)
    q = quotes()
    frame = q.close.add_prefix("close_").assign(split_AAPL=0, spy=q.spy)
    monkeypatch.setattr(data, "download", lambda *_: frame)
    p = book("2023-01-03,AAPL,BUY,2,100,,")
    data.market(p)

    def fail(*_):
        raise OSError("Offline")

    monkeypatch.setattr(data, "download", fail)
    assert not data.market(p)[1]
    cached, warning = data.market(p, True)
    assert "Offline" in warning
    assert analyze(p, cached).totals["profit"] == 20
