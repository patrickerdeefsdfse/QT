"""A-share local candidate-pool maintenance helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import pandas as pd

from src.data_layer.providers.akshare_provider import AkShareDataProvider
from src.data_layer.store import MarketDataStore


@dataclass
class UniverseRefreshRow:
    """One symbol refresh result."""

    symbol: str
    status: str
    rows: int = 0
    inserted: int = 0
    start_date: str = ""
    end_date: str = ""
    source: str = ""
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Return a table-friendly dict."""
        return {
            "symbol": self.symbol,
            "status": self.status,
            "rows": self.rows,
            "inserted": self.inserted,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "source": self.source,
            "message": self.message,
        }


@dataclass
class UniverseRefreshResult:
    """Batch refresh result."""

    rows: list[UniverseRefreshRow]

    @property
    def success_count(self) -> int:
        """Return number of successful symbols."""
        return sum(row.status == "success" for row in self.rows)

    @property
    def failed_count(self) -> int:
        """Return number of failed symbols."""
        return sum(row.status == "failed" for row in self.rows)

    @property
    def inserted_rows(self) -> int:
        """Return total rows inserted into the local store."""
        return sum(row.inserted for row in self.rows)

    def to_frame(self) -> pd.DataFrame:
        """Return a table-friendly DataFrame."""
        if not self.rows:
            return pd.DataFrame(
                columns=[
                    "symbol",
                    "status",
                    "rows",
                    "inserted",
                    "start_date",
                    "end_date",
                    "source",
                    "message",
                ]
            )
        return pd.DataFrame([row.to_dict() for row in self.rows])


def parse_symbol_text(text: str, *, limit: int = 100) -> list[str]:
    """Parse user pasted A-share codes into unique six-digit symbols."""
    candidates = re.findall(r"\d{6}", text or "")
    symbols: list[str] = []
    for candidate in candidates:
        normalized = candidate.zfill(6)
        if normalized not in symbols:
            symbols.append(normalized)
        if len(symbols) >= limit:
            break
    return symbols


def _date_range_from_frame(frame: pd.DataFrame) -> tuple[str, str]:
    """Return min/max date from a normalized history frame."""
    if frame.empty or "date" not in frame.columns:
        return "", ""
    dates = pd.to_datetime(frame["date"], errors="coerce").dropna()
    if dates.empty:
        return "", ""
    return dates.min().date().isoformat(), dates.max().date().isoformat()


def _source_from_frame(frame: pd.DataFrame) -> str:
    """Return source from a normalized frame."""
    if frame.empty or "source" not in frame.columns:
        return ""
    sources = frame["source"].dropna().astype(str)
    return str(sources.iloc[0]) if not sources.empty else ""


def refresh_a_share_price_universe(
    symbols: list[str],
    *,
    provider: AkShareDataProvider | None = None,
    store: MarketDataStore | None = None,
    start_date: str,
    end_date: str,
    adjust: str = "qfq",
    refresh: bool = False,
) -> UniverseRefreshResult:
    """Fetch and store historical prices for a local A-share candidate pool."""
    data_provider = provider or AkShareDataProvider()
    market_store = store or MarketDataStore()
    rows: list[UniverseRefreshRow] = []

    for symbol in symbols:
        normalized = symbol.strip().zfill(6)
        try:
            history = data_provider.stock_history(
                normalized,
                start_date=start_date,
                end_date=end_date,
                adjust=adjust,
                refresh=refresh,
            )
            inserted = market_store.upsert_prices(history)
            start, end = _date_range_from_frame(history)
            rows.append(
                UniverseRefreshRow(
                    symbol=normalized,
                    status="success",
                    rows=int(len(history)),
                    inserted=int(inserted),
                    start_date=start,
                    end_date=end,
                    source=_source_from_frame(history),
                    message="已写入本地行情库，可用于策略信号扫描。",
                )
            )
        except Exception as exc:  # pragma: no cover - external failures are surfaced in UI
            rows.append(
                UniverseRefreshRow(
                    symbol=normalized,
                    status="failed",
                    message=str(exc),
                )
            )

    return UniverseRefreshResult(rows=rows)

