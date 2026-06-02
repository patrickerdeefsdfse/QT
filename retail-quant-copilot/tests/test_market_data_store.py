import pandas as pd
import pytest

from src.data_layer.store import MarketDataStore, normalize_store_price_frame


def sample_price_frame():
    return pd.DataFrame(
        [
            {
                "date": "2024-01-02",
                "symbol": "1",
                "open": 10.0,
                "high": 10.5,
                "low": 9.8,
                "close": 10.2,
                "volume": 1000,
                "amount": 10000,
                "turnover_rate": 0.5,
                "market": "A_share",
                "adjust": "qfq",
                "source": "akshare.stock_zh_a_hist",
                "is_real_data": True,
            },
            {
                "date": "2024-01-03",
                "symbol": "1",
                "open": 10.2,
                "high": 10.8,
                "low": 10.1,
                "close": 10.6,
                "volume": 1200,
                "amount": 13000,
                "turnover_rate": 0.6,
                "market": "A_share",
                "adjust": "qfq",
                "source": "akshare.stock_zh_a_hist",
                "is_real_data": True,
            },
        ]
    )


def test_normalize_store_price_frame_contract():
    frame = normalize_store_price_frame(sample_price_frame())

    assert frame.iloc[0]["symbol"] == "000001"
    assert frame.iloc[0]["date"] == "2024-01-02"
    assert frame.iloc[0]["is_real_data"] == 1


def test_market_data_store_upserts_and_loads_prices(tmp_path):
    store = MarketDataStore(tmp_path / "market.sqlite3")

    inserted = store.upsert_prices(sample_price_frame())
    loaded = store.load_prices(symbols=["000001"], start_date="20240101", end_date="20240131")
    coverage = store.list_symbols()

    assert inserted == 2
    assert len(loaded) == 2
    assert coverage.iloc[0]["symbol"] == "000001"
    assert coverage.iloc[0]["rows"] == 2


def test_market_data_store_rejects_bad_prices(tmp_path):
    store = MarketDataStore(tmp_path / "market.sqlite3")
    frame = sample_price_frame()
    frame.loc[0, "close"] = -1

    with pytest.raises(ValueError, match="非正"):
        store.upsert_prices(frame)
