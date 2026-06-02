"""SQLite market-data store for cached external research data."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

import pandas as pd

from config.settings import EXTERNAL_DATA_DIR


PRICE_COLUMNS = [
    "date",
    "symbol",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "amount",
    "turnover_rate",
    "market",
    "adjust",
    "source",
    "is_real_data",
]


class MarketDataStore:
    """A small SQLite store for normalized price data."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or EXTERNAL_DATA_DIR / "market_data.sqlite3"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        """Open a SQLite connection."""
        return sqlite3.connect(self.db_path)

    def initialize(self) -> None:
        """Create tables and indexes if they do not exist."""
        with self.connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS prices (
                    date TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    open REAL NOT NULL,
                    high REAL NOT NULL,
                    low REAL NOT NULL,
                    close REAL NOT NULL,
                    volume REAL,
                    amount REAL,
                    turnover_rate REAL,
                    market TEXT DEFAULT 'A_share',
                    adjust TEXT DEFAULT '',
                    source TEXT NOT NULL,
                    is_real_data INTEGER DEFAULT 1,
                    PRIMARY KEY (symbol, date, source, adjust)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_prices_date_symbol ON prices(date, symbol)"
            )

    def upsert_prices(self, frame: pd.DataFrame) -> int:
        """Insert or replace normalized price rows."""
        if frame.empty:
            return 0

        normalized = normalize_store_price_frame(frame)
        rows = [
            tuple(row[column] for column in PRICE_COLUMNS)
            for row in normalized[PRICE_COLUMNS].to_dict("records")
        ]
        placeholders = ", ".join(["?"] * len(PRICE_COLUMNS))
        columns = ", ".join(PRICE_COLUMNS)
        with self.connect() as conn:
            conn.executemany(
                f"""
                INSERT OR REPLACE INTO prices ({columns})
                VALUES ({placeholders})
                """,
                rows,
            )
        return len(rows)

    def load_prices(
        self,
        *,
        symbols: Iterable[str] | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        source: str | None = None,
        adjust: str | None = None,
    ) -> pd.DataFrame:
        """Load price rows with optional filters."""
        query = "SELECT * FROM prices WHERE 1=1"
        params: list[object] = []
        if symbols:
            normalized_symbols = [symbol.strip().zfill(6) for symbol in symbols]
            placeholders = ", ".join(["?"] * len(normalized_symbols))
            query += f" AND symbol IN ({placeholders})"
            params.extend(normalized_symbols)
        if start_date:
            query += " AND date >= ?"
            params.append(_normalize_date(start_date))
        if end_date:
            query += " AND date <= ?"
            params.append(_normalize_date(end_date))
        if source:
            query += " AND source = ?"
            params.append(source)
        if adjust is not None:
            query += " AND adjust = ?"
            params.append(adjust)
        query += " ORDER BY date, symbol"
        with self.connect() as conn:
            return pd.read_sql_query(query, conn, params=params)

    def list_symbols(self) -> pd.DataFrame:
        """Return per-symbol coverage information."""
        with self.connect() as conn:
            return pd.read_sql_query(
                """
                SELECT
                    symbol,
                    MIN(date) AS start_date,
                    MAX(date) AS end_date,
                    COUNT(*) AS rows,
                    MAX(source) AS source,
                    MAX(adjust) AS adjust
                FROM prices
                GROUP BY symbol
                ORDER BY symbol
                """,
                conn,
            )


def _normalize_date(value: str) -> str:
    """Normalize YYYYMMDD or ISO-like strings into YYYY-MM-DD."""
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"无法解析日期：{value}")
    return parsed.date().isoformat()


def normalize_store_price_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Normalize a price frame for storage."""
    required = {"date", "symbol", "open", "high", "low", "close", "source"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"价格数据缺少字段：{', '.join(sorted(missing))}")

    normalized = frame.copy()
    normalized["date"] = pd.to_datetime(normalized["date"], errors="coerce").dt.date.astype(str)
    normalized["symbol"] = normalized["symbol"].astype(str).str.strip().str.zfill(6)
    for column in ["open", "high", "low", "close", "volume", "amount", "turnover_rate"]:
        if column not in normalized.columns:
            normalized[column] = 0.0
        normalized[column] = pd.to_numeric(normalized[column], errors="coerce").fillna(0.0)
    normalized["market"] = normalized.get("market", "A_share")
    normalized["adjust"] = normalized.get("adjust", "")
    normalized["source"] = normalized["source"].astype(str)
    normalized["is_real_data"] = normalized.get("is_real_data", True).astype(bool).astype(int)

    if normalized[["date", "symbol"]].isna().any().any():
        raise ValueError("价格数据包含无法解析的日期或代码。")
    if (normalized[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("价格数据包含非正 OHLC。")

    return normalized[PRICE_COLUMNS].copy()
