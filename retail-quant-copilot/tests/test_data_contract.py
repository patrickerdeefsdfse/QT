from src.data_layer.loaders import load_fundamentals, load_news, load_prices, load_trades


def test_price_data_v04_contract():
    prices = load_prices()

    assert {"open", "high", "low", "close", "volume", "industry", "is_etf"}.issubset(prices.columns)
    assert prices.loc[~prices["is_etf"], "symbol"].nunique() >= 8
    assert prices.loc[prices["is_etf"], "symbol"].nunique() >= 3
    assert (prices[["open", "high", "low", "close"]] > 0).all().all()


def test_fundamentals_use_available_date_contract():
    fundamentals = load_fundamentals()

    assert {"available_date", "period_end", "operating_cashflow_positive", "asset_liability_ratio"}.issubset(
        fundamentals.columns
    )
    assert (fundamentals["available_date"] >= fundamentals["period_end"]).all()


def test_news_and_trades_demo_flags():
    news = load_news()
    trades = load_trades()

    assert "is_demo" in news.columns
    assert "is_paper" in trades.columns
