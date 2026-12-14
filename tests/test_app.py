import pandas as pd
from streamlit.testing.v1 import AppTest

import data
from portfolio import Prices


def test_app_upload_and_views(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA", tmp_path)

    def fake(book, refresh=False):
        close = pd.DataFrame(
            150.0, index=pd.date_range(book.start, "2026-12-01", freq="B"), columns=book.symbols
        )
        return Prices(close, pd.DataFrame(), close.iloc[:, 0]), ""

    monkeypatch.setattr(data, "market", fake)
    app = AppTest.from_file(str(data.ROOT / "app.py"), default_timeout=25).run()
    assert not app.exception and len(app.tabs) == 3
    assert len(app.metric) == 4
    app.session_state["view"] = "Historical performance"
    app.run()
    assert not app.exception and len(app.metric) == 8
    app.session_state["view"] = "Transactions"
    app.run()
    assert not app.exception
    app.file_uploader[0].upload("original.csv", data.SNAPSHOT.read_bytes(), "text/csv").run()
    assert not app.exception
    next(b for b in app.button if b.label == "Save and open portfolio").click().run()
    assert not app.exception and data.saved() == {1: "original.csv"}
    assert app.metric[0].value == "$16,997.00"
    app.session_state["view"] = "Historical performance"
    app.run()
    assert app.info and not app.metric
    app.session_state["view"] = "Transactions"
    app.run()
    trades = b"date,symbol,action,quantity,price\n2025-12-01,AAPL,BUY,2,100\n"
    app.file_uploader[0].upload("trades.csv", trades, "text/csv").run()
    next(b for b in app.button if b.label == "Save and open portfolio").click().run()
    assert not app.exception and app.metric[0].value == "$300.00"
    assert data.saved() == {1: "original.csv", 2: "trades.csv"}
    reopened = AppTest.from_file(str(data.ROOT / "app.py"), default_timeout=25).run()
    assert reopened.metric[0].value == "$300.00"
    reopened.session_state["view"] = "Historical performance"
    reopened.run()
    assert not reopened.exception and reopened.metric[3].value == "+50.00%"
