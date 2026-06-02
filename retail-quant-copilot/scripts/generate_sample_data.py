"""Generate local v0.4 demo data for Retail Quant Copilot.

The generated CSV files are fully synthetic and must not be interpreted as real
securities, market data, or investment opportunities.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"

STOCK_SYMBOLS = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"]
ETF_SYMBOLS = ["ETF_DEMO_300", "ETF_DEMO_TECH", "ETF_DEMO_VALUE"]
SYMBOLS = [*STOCK_SYMBOLS, *ETF_SYMBOLS]

INDUSTRIES = {
    "AAA": "Finance",
    "BBB": "Energy",
    "CCC": "Consumer",
    "DDD": "Tech",
    "EEE": "Finance",
    "FFF": "Energy",
    "GGG": "Consumer",
    "HHH": "Tech",
    "ETF_DEMO_300": "BroadIndex",
    "ETF_DEMO_TECH": "BroadIndex",
    "ETF_DEMO_VALUE": "BroadIndex",
}


def generate_prices(seed: int = 42) -> pd.DataFrame:
    """Generate two years of synthetic OHLCV data for stocks and demo ETFs."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2023-01-03", "2024-12-31")
    rows: list[dict] = []

    for index, symbol in enumerate(SYMBOLS):
        is_etf = symbol in ETF_SYMBOLS
        price = (3.0 + index * 0.5) if is_etf else (8.0 + index * 3.5)
        drift = 0.00015 if is_etf else 0.0002 + index * 0.00003
        volatility = 0.006 + index * 0.0003 if is_etf else 0.012 + index * 0.001

        for date in dates:
            previous_close = price
            daily_return = rng.normal(drift, volatility)
            close = max(previous_close * (1 + daily_return), 0.5)
            open_price = max(previous_close * (1 + rng.normal(0, volatility / 3)), 0.5)
            intraday_high = max(open_price, close) * (1 + abs(rng.normal(0, volatility / 2)))
            intraday_low = min(open_price, close) * (1 - abs(rng.normal(0, volatility / 2)))
            volume_low, volume_high = (3_000_000, 8_000_000) if is_etf else (600_000, 2_500_000)
            volume = int(rng.integers(volume_low, volume_high))
            price = close

            rows.append(
                {
                    "date": date.date().isoformat(),
                    "symbol": symbol,
                    "close": round(close, 4),
                    "open": round(open_price, 4),
                    "high": round(max(intraday_high, close, open_price), 4),
                    "low": round(max(min(intraday_low, close, open_price), 0.01), 4),
                    "volume": volume,
                    "industry": INDUSTRIES[symbol],
                    "is_etf": bool(is_etf),
                }
            )

    return pd.DataFrame(rows)


def generate_fundamentals(seed: int = 7) -> pd.DataFrame:
    """Generate quarterly synthetic fundamentals with explicit availability dates."""
    rng = np.random.default_rng(seed)
    period_ends = pd.date_range("2022-12-31", "2024-09-30", freq="QE")
    rows: list[dict] = []

    for symbol in STOCK_SYMBOLS:
        industry_shift = {
            "Finance": -1.5,
            "Energy": 0.5,
            "Consumer": 1.0,
            "Tech": 4.0,
        }[INDUSTRIES[symbol]]
        for period_end in period_ends:
            available_date = period_end + pd.Timedelta(days=int(rng.integers(28, 56)))
            pe = max(rng.normal(13 + industry_shift, 3), 4)
            pb = max(rng.normal(1.5 + industry_shift / 10, 0.35), 0.4)
            roe = min(max(rng.normal(0.12, 0.04), 0.01), 0.30)
            dividend_yield = min(max(rng.normal(0.035, 0.015), 0.0), 0.09)
            rows.append(
                {
                    "available_date": available_date.date().isoformat(),
                    "period_end": period_end.date().isoformat(),
                    "symbol": symbol,
                    "pe": round(pe, 2),
                    "pb": round(pb, 2),
                    "roe": round(roe, 4),
                    "dividend_yield": round(dividend_yield, 4),
                    "net_profit_positive_years": int(rng.integers(1, 6)),
                    "operating_cashflow_positive": bool(rng.random() > 0.18),
                    "asset_liability_ratio": round(float(rng.uniform(0.25, 0.78)), 4),
                    "volatility_60d": round(float(rng.uniform(0.12, 0.38)), 4),
                    "industry": INDUSTRIES[symbol],
                }
            )

    return pd.DataFrame(rows)


def generate_news() -> pd.DataFrame:
    """Generate synthetic public-news style records."""
    rows = []
    templates = [
        ("发布年度业绩预告", "公司发布模拟年度业绩预告，提醒用户该内容仅为 demo 数据。"),
        ("披露行业景气观察", "行业需求出现阶段性变化，信息仅用于演示公开信息整理。"),
        ("公告现金分红方案", "公司披露模拟现金分红方案，实际投资需查看真实公告。"),
        ("更新经营情况说明", "公司发布经营情况说明，提醒历史信息不代表未来表现。"),
    ]
    dates = pd.date_range("2023-02-01", periods=20, freq="40D")
    for idx, date in enumerate(dates):
        symbol = SYMBOLS[idx % len(SYMBOLS)]
        title, content = templates[idx % len(templates)]
        rows.append(
            {
                "date": date.date().isoformat(),
                "symbol": symbol,
                "title": f"{symbol}{title}",
                "content": content,
                "source": "demo",
                "is_demo": True,
            }
        )
    return pd.DataFrame(rows)


def generate_trades() -> pd.DataFrame:
    """Generate a few paper-trading sample records."""
    rows = [
        {
            "date": "2024-01-05",
            "symbol": "AAA",
            "side": "buy",
            "quantity": 100,
            "price": 10.50,
            "note": "模拟买入，非真实交易",
            "is_paper": True,
        },
        {
            "date": "2024-02-08",
            "symbol": "ETF_DEMO_300",
            "side": "buy",
            "quantity": 300,
            "price": 3.20,
            "note": "模拟配置宽基 ETF",
            "is_paper": True,
        },
        {
            "date": "2024-03-15",
            "symbol": "AAA",
            "side": "sell",
            "quantity": 30,
            "price": 11.20,
            "note": "模拟降低单一持仓",
            "is_paper": True,
        },
    ]
    return pd.DataFrame(rows)


def main() -> None:
    """Write all synthetic CSV files to the data directory."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    generate_prices().to_csv(DATA_DIR / "sample_prices.csv", index=False, encoding="utf-8")
    generate_fundamentals().to_csv(
        DATA_DIR / "sample_fundamentals.csv", index=False, encoding="utf-8"
    )
    generate_news().to_csv(DATA_DIR / "sample_news.csv", index=False, encoding="utf-8")
    generate_trades().to_csv(DATA_DIR / "sample_trades.csv", index=False, encoding="utf-8")
    print(f"Demo data written to: {DATA_DIR}")


if __name__ == "__main__":
    main()
