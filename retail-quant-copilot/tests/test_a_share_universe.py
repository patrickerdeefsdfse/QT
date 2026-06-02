import pandas as pd

from src.data_layer.store import MarketDataStore
from src.workflow.a_share_universe import parse_symbol_text, refresh_a_share_price_universe


class FakeHistoryProvider:
    def stock_history(self, symbol, *, start_date, end_date, adjust, refresh):
        if symbol == "000002":
            raise ConnectionError("temporary failure")
        return pd.DataFrame(
            [
                {
                    "date": "2024-01-02",
                    "symbol": symbol,
                    "open": 10.0,
                    "high": 10.5,
                    "low": 9.8,
                    "close": 10.2,
                    "volume": 1000,
                    "amount": 10000,
                    "turnover_rate": 0.5,
                    "market": "A_share",
                    "adjust": adjust,
                    "source": "fake.history",
                    "is_real_data": True,
                }
            ]
        )


def test_parse_symbol_text_deduplicates_codes():
    assert parse_symbol_text("600519, 000001 600519 sz002851") == [
        "600519",
        "000001",
        "002851",
    ]


def test_refresh_a_share_price_universe_records_success_and_failure(tmp_path):
    store = MarketDataStore(tmp_path / "market.sqlite3")

    result = refresh_a_share_price_universe(
        ["000001", "000002"],
        provider=FakeHistoryProvider(),
        store=store,
        start_date="20240101",
        end_date="20240131",
        adjust="qfq",
        refresh=True,
    )

    frame = result.to_frame()
    coverage = store.list_symbols()

    assert result.success_count == 1
    assert result.failed_count == 1
    assert result.inserted_rows == 1
    assert frame.loc[frame["symbol"] == "000001", "status"].iloc[0] == "success"
    assert "temporary failure" in frame.loc[frame["symbol"] == "000002", "message"].iloc[0]
    assert coverage.iloc[0]["symbol"] == "000001"

