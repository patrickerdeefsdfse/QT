"""Optional read-only AkShare provider for A-share research data."""

from __future__ import annotations

import sys
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from config.settings import EXTERNAL_DATA_DIR
from src.data_layer.cache import CacheMetadata, CsvDataCache, utc_now_iso
from src.data_layer.providers.base import DataProvider


class AkShareProviderNotConfigured(RuntimeError):
    """Raised when AkShare is not installed or not explicitly enabled."""


class AkShareDataFetchError(RuntimeError):
    """Raised when all configured AkShare endpoints fail."""


def _to_numeric(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Convert optional columns to numeric values."""
    for column in columns:
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame


def _empty_frame(columns: list[str]) -> pd.DataFrame:
    """Return an empty frame with stable columns."""
    return pd.DataFrame(columns=columns)


def _normalize_symbol_column(frame: pd.DataFrame) -> pd.DataFrame:
    """Keep stock codes as six-character strings after CSV cache reads."""
    if "symbol" in frame.columns:
        frame = frame.copy()
        frame["symbol"] = frame["symbol"].astype(str).str.replace(",", "", regex=False).str.zfill(6)
    return frame


def _market_prefixed_symbol(symbol: str) -> str:
    """Return an A-share symbol with exchange prefix for Sina/Tencent endpoints."""
    normalized = symbol.strip().zfill(6)
    if normalized.startswith(("5", "6", "9")):
        return f"sh{normalized}"
    return f"sz{normalized}"


def _eastmoney_prefixed_symbol(symbol: str) -> str:
    """Return the uppercase exchange-prefixed code expected by Eastmoney F10 endpoints."""
    normalized = symbol.strip().zfill(6)
    if normalized.startswith(("5", "6", "9")):
        return f"SH{normalized}"
    return f"SZ{normalized}"


class AkShareDataProvider(DataProvider):
    """Read-only AkShare adapter with local CSV caching.

    The adapter deliberately exposes market data as research inputs only. It
    does not place orders, connect to brokers, or make security recommendations.
    """

    name = "akshare"

    def __init__(
        self,
        *,
        cache_dir: Path | None = None,
        cache_ttl_hours: int = 24,
        ak_module: Any | None = None,
    ) -> None:
        self.cache = CsvDataCache(cache_dir or EXTERNAL_DATA_DIR / "akshare")
        self.cache_ttl = timedelta(hours=cache_ttl_hours)
        self._ak_module = ak_module

    def _ak(self) -> Any:
        """Import AkShare lazily so the MVP can run without it installed."""
        if self._ak_module is not None:
            return self._ak_module
        local_dependency_dir = EXTERNAL_DATA_DIR / "python_deps"
        if local_dependency_dir.exists() and str(local_dependency_dir) not in sys.path:
            sys.path.append(str(local_dependency_dir))
        os.environ.setdefault("NO_PROXY", "*")
        os.environ.setdefault("no_proxy", "*")
        try:
            import akshare as ak  # type: ignore[import-not-found]
        except ImportError as exc:
            raise AkShareProviderNotConfigured(
                "AkShare 未安装。请先运行：pip install -r requirements-data.txt"
            ) from exc
        self._ak_module = ak
        return ak

    def stock_spot(self, *, refresh: bool = False) -> pd.DataFrame:
        """Fetch or load A-share spot data from AkShare Eastmoney endpoint."""
        key = "stock_zh_a_spot_em"
        if not refresh and self.cache.is_fresh(key, self.cache_ttl):
            return _normalize_symbol_column(self.cache.load(key))

        try:
            raw = self._ak().stock_zh_a_spot_em()
            frame = normalize_akshare_spot(raw)
            source = "akshare.stock_zh_a_spot_em"
            note = "A 股实时/近实时快照，仅用于研究展示，不构成投资建议。"
        except Exception:
            raw = self._call_optional("stock_info_a_code_name")
            frame = normalize_akshare_code_name(raw)
            source = "akshare.stock_info_a_code_name"
            note = "A 股代码名称股票池。实时行情快照接口不可用时作为降级股票池。"
            if frame.empty:
                raise
        self.cache.save(
            key,
            frame,
            CacheMetadata(
                provider=self.name,
                dataset=key,
                fetched_at=utc_now_iso(),
                source=source,
                rows=len(frame),
                note=note,
            ),
        )
        return frame

    def stock_history(
        self,
        symbol: str,
        *,
        start_date: str,
        end_date: str,
        adjust: str = "qfq",
        refresh: bool = False,
    ) -> pd.DataFrame:
        """Fetch or load one A-share symbol's daily history."""
        normalized_symbol = symbol.strip().zfill(6)
        key = f"stock_zh_a_hist_{normalized_symbol}_{start_date}_{end_date}_{adjust}"
        if not refresh and self.cache.is_fresh(key, self.cache_ttl):
            return _normalize_symbol_column(self.cache.load(key))

        frame, source, errors = self._fetch_stock_history_with_fallbacks(
            normalized_symbol,
            start_date=start_date,
            end_date=end_date,
            adjust=adjust,
        )
        if frame.empty:
            if self.cache.exists(key):
                return _normalize_symbol_column(self.cache.load(key))
            joined_errors = "；".join(errors[-4:]) if errors else "未返回数据"
            raise AkShareDataFetchError(
                "A 股历史行情接口暂不可用，且本地区间缓存不存在。"
                f"可稍后重试，或先缩短日期区间。接口详情：{joined_errors}"
            )
        self.cache.save(
            key,
            frame,
            CacheMetadata(
                provider=self.name,
                dataset=key,
                fetched_at=utc_now_iso(),
                source=source,
                rows=len(frame),
                note=f"A 股历史行情，仅用于研究和回测。复权口径由 adjust 字段记录。实际来源：{source}。",
            ),
        )
        return frame

    def _fetch_stock_history_with_fallbacks(
        self,
        symbol: str,
        *,
        start_date: str,
        end_date: str,
        adjust: str,
    ) -> tuple[pd.DataFrame, str, list[str]]:
        """Try multiple public history endpoints because any single endpoint can be flaky."""
        ak = self._ak()
        prefixed_symbol = _market_prefixed_symbol(symbol)
        attempts: list[tuple[str, Any, int]] = [
            (
                "akshare.stock_zh_a_hist",
                lambda: ak.stock_zh_a_hist(
                    symbol=symbol,
                    period="daily",
                    start_date=start_date,
                    end_date=end_date,
                    adjust=adjust,
                ),
                2,
            ),
            (
                "akshare.stock_zh_a_daily",
                lambda: ak.stock_zh_a_daily(
                    symbol=prefixed_symbol,
                    start_date=start_date,
                    end_date=end_date,
                    adjust=adjust,
                ),
                1,
            ),
            (
                "akshare.stock_zh_a_hist_tx",
                lambda: ak.stock_zh_a_hist_tx(
                    symbol=prefixed_symbol,
                    start_date=start_date,
                    end_date=end_date,
                    adjust=adjust,
                ),
                1,
            ),
        ]
        errors: list[str] = []
        for source, fetcher, max_attempts in attempts:
            for attempt in range(1, max_attempts + 1):
                try:
                    raw = fetcher()
                    frame = normalize_akshare_history(
                        raw if isinstance(raw, pd.DataFrame) else pd.DataFrame(raw),
                        symbol,
                        adjust=adjust,
                        source=source,
                    )
                    if not frame.empty:
                        return frame, source, errors
                    errors.append(f"{source} 第 {attempt} 次返回空数据")
                except Exception as exc:
                    errors.append(f"{source} 第 {attempt} 次失败：{exc}")
                    if attempt < max_attempts:
                        time.sleep(0.8)
        return pd.DataFrame(), "", errors

    def history_cache_candidates(self, symbol: str, *, adjust: str = "qfq") -> list[dict[str, Any]]:
        """List locally cached history files for a symbol and adjustment mode."""
        normalized_symbol = symbol.strip().zfill(6)
        candidates: list[dict[str, Any]] = []
        pattern = f"stock_zh_a_hist_{normalized_symbol}_*_{adjust}.csv"
        if not self.cache.base_dir.exists():
            return candidates
        for path in sorted(self.cache.base_dir.glob(pattern), key=lambda item: item.stat().st_mtime, reverse=True):
            key = path.stem
            frame = _normalize_symbol_column(self.cache.load(key))
            metadata = self.cache.load_metadata(key)
            dates = pd.to_datetime(frame.get("date", pd.Series(dtype=str)), errors="coerce").dropna()
            candidates.append(
                {
                    "key": key,
                    "rows": int(len(frame)),
                    "start_date": dates.min().date().isoformat() if not dates.empty else None,
                    "end_date": dates.max().date().isoformat() if not dates.empty else None,
                    "source": metadata.source
                    if metadata
                    else frame.get("source", pd.Series([""])).iloc[0],
                    "fetched_at": metadata.fetched_at if metadata else None,
                }
            )
        return candidates

    def stock_individual_info(self, symbol: str, *, refresh: bool = False) -> pd.DataFrame:
        """Fetch one A-share company's public profile fields."""
        normalized_symbol = symbol.strip().zfill(6)
        key = f"stock_individual_info_em_{normalized_symbol}"
        if not refresh and self.cache.is_fresh(key, self.cache_ttl):
            return _normalize_symbol_column(self.cache.load(key))

        raw = self._call_optional("stock_individual_info_em", symbol=normalized_symbol)
        frame = normalize_akshare_company_info(raw, normalized_symbol)
        source = "akshare.stock_individual_info_em"
        if frame.empty:
            raw = self._call_optional("stock_profile_cninfo", symbol=normalized_symbol)
            frame = normalize_cninfo_company_profile(raw, normalized_symbol)
            source = "akshare.stock_profile_cninfo"
        self._save_optional_frame(
            key,
            frame,
            source=source,
            note=f"A 股公司公开基础资料，仅用于研究展示。实际来源：{source}。",
        )
        return frame

    def stock_financial_indicators(self, symbol: str, *, refresh: bool = False) -> pd.DataFrame:
        """Fetch one A-share company's public financial indicator table."""
        normalized_symbol = symbol.strip().zfill(6)
        key = f"stock_financial_analysis_indicator_{normalized_symbol}"
        if not refresh and self.cache.is_fresh(key, self.cache_ttl):
            return _normalize_symbol_column(self.cache.load(key))

        raw = self._call_optional(
            "stock_financial_analysis_indicator",
            symbol=normalized_symbol,
            start_year="2020",
        )
        if raw.empty:
            raw = self._call_optional("stock_financial_analysis_indicator", symbol=normalized_symbol)
        frame = normalize_akshare_financial_indicators(raw, normalized_symbol)
        self._save_optional_frame(
            key,
            frame,
            source="akshare.stock_financial_analysis_indicator",
            note="A 股财务指标公开数据，仅用于研究展示。",
        )
        return frame

    def stock_news(self, symbol: str, *, refresh: bool = False) -> pd.DataFrame:
        """Fetch recent public news for one A-share symbol when the endpoint is available."""
        normalized_symbol = symbol.strip().zfill(6)
        key = f"stock_news_em_{normalized_symbol}"
        if not refresh and self.cache.is_fresh(key, self.cache_ttl):
            return _normalize_symbol_column(self.cache.load(key))

        raw = self._call_optional("stock_news_em", symbol=normalized_symbol)
        frame = normalize_akshare_stock_news(raw, normalized_symbol)
        self._save_optional_frame(
            key,
            frame,
            source="akshare.stock_news_em",
            note="A 股个股新闻公开数据，仅用于研究展示。",
        )
        return frame

    def stock_announcements(self, symbol: str, *, refresh: bool = False) -> pd.DataFrame:
        """Fetch recent public announcements for one A-share symbol when available."""
        normalized_symbol = symbol.strip().zfill(6)
        key = f"stock_notice_report_{normalized_symbol}"
        if not refresh and self.cache.is_fresh(key, self.cache_ttl):
            return _normalize_symbol_column(self.cache.load(key))

        today = datetime.today()
        start_date = (today - timedelta(days=540)).strftime("%Y%m%d")
        end_date = today.strftime("%Y%m%d")
        raw = self._call_optional(
            "stock_zh_a_disclosure_report_cninfo",
            symbol=normalized_symbol,
            start_date=start_date,
            end_date=end_date,
        )
        frame = normalize_akshare_announcements(
            raw,
            normalized_symbol,
            source="akshare.stock_zh_a_disclosure_report_cninfo",
        )
        source = "akshare.stock_zh_a_disclosure_report_cninfo"
        if frame.empty:
            raw = self._call_optional("stock_notice_report", symbol="全部", date=today.strftime("%Y%m%d"))
            frame = normalize_akshare_announcements(raw, normalized_symbol)
            source = "akshare.stock_notice_report"
        self._save_optional_frame(
            key,
            frame,
            source=source,
            note=f"A 股公告公开数据，仅用于研究展示。实际来源：{source}。",
        )
        return frame

    def industry_peers(
        self,
        industry_name: str,
        *,
        refresh: bool = False,
    ) -> pd.DataFrame:
        """Fetch public same-industry constituents when an industry board name is known."""
        normalized_name = str(industry_name).strip()
        if not normalized_name:
            return normalize_akshare_industry_peers(pd.DataFrame())
        safe_name = "".join(ch if ch.isalnum() else "_" for ch in normalized_name)
        key = f"stock_board_industry_cons_em_{safe_name}"
        if not refresh and self.cache.is_fresh(key, self.cache_ttl):
            return _normalize_symbol_column(self.cache.load(key))

        raw = self._call_optional("stock_board_industry_cons_em", symbol=normalized_name)
        frame = normalize_akshare_industry_peers(raw)
        self._save_optional_frame(
            key,
            frame,
            source="akshare.stock_board_industry_cons_em",
            note="A 股行业成份公开数据，仅用于同业对比。",
        )
        return frame

    def stock_peer_comparison(self, symbol: str, *, refresh: bool = False) -> pd.DataFrame:
        """Fetch same-industry comparison data from Eastmoney F10 peer tables."""
        normalized_symbol = symbol.strip().zfill(6)
        prefixed_symbol = _eastmoney_prefixed_symbol(normalized_symbol)
        key = f"stock_zh_peer_comparison_em_{normalized_symbol}"
        if not refresh and self.cache.is_fresh(key, self.cache_ttl):
            return _normalize_symbol_column(self.cache.load(key))

        valuation = self._call_optional("stock_zh_valuation_comparison_em", symbol=prefixed_symbol)
        scale = self._call_optional("stock_zh_scale_comparison_em", symbol=prefixed_symbol)
        growth = self._call_optional("stock_zh_growth_comparison_em", symbol=prefixed_symbol)
        dupont = self._call_optional("stock_zh_dupont_comparison_em", symbol=prefixed_symbol)
        frame = normalize_akshare_peer_comparison(
            valuation=valuation,
            scale=scale,
            growth=growth,
            dupont=dupont,
        )
        self._save_optional_frame(
            key,
            frame,
            source="akshare.stock_zh_valuation_comparison_em",
            note="东方财富 F10 同行比较公开数据，仅用于同业横向观察。",
        )
        return frame

    def prices(self) -> pd.DataFrame:
        """Return current A-share spot prices."""
        return self.stock_spot()

    def fundamentals(self) -> pd.DataFrame:
        """Return a lightweight valuation snapshot from spot data when available."""
        spot = self.stock_spot()
        columns = [
            "as_of_date",
            "symbol",
            "name",
            "pe_ttm",
            "pb",
            "market_cap",
            "float_market_cap",
            "source",
            "is_real_data",
        ]
        return spot[[column for column in columns if column in spot.columns]].copy()

    def news(self) -> pd.DataFrame:
        """AkShare news integration is intentionally left for a later RAG phase."""
        return pd.DataFrame(
            columns=["date", "symbol", "title", "content", "source", "is_demo", "is_real_data"]
        )

    def _call_optional(self, function_name: str, **kwargs: Any) -> pd.DataFrame:
        """Call an optional AkShare endpoint and return an empty frame on endpoint mismatch."""
        function = getattr(self._ak(), function_name, None)
        if not callable(function):
            return pd.DataFrame()
        try:
            raw = function(**kwargs)
        except Exception:
            return pd.DataFrame()
        if raw is None:
            return pd.DataFrame()
        return raw if isinstance(raw, pd.DataFrame) else pd.DataFrame(raw)

    def _save_optional_frame(
        self,
        key: str,
        frame: pd.DataFrame,
        *,
        source: str,
        note: str,
    ) -> None:
        """Cache optional research endpoint results with metadata."""
        self.cache.save(
            key,
            frame,
            CacheMetadata(
                provider=self.name,
                dataset=key,
                fetched_at=utc_now_iso(),
                source=source,
                rows=len(frame),
                note=note,
            ),
        )


def normalize_akshare_spot(raw: pd.DataFrame) -> pd.DataFrame:
    """Normalize AkShare A-share spot columns into the project contract."""
    column_map = {
        "代码": "symbol",
        "名称": "name",
        "最新价": "close",
        "涨跌幅": "change_pct",
        "涨跌额": "change_amount",
        "成交量": "volume",
        "成交额": "amount",
        "振幅": "amplitude",
        "最高": "high",
        "最低": "low",
        "今开": "open",
        "昨收": "previous_close",
        "换手率": "turnover_rate",
        "市盈率-动态": "pe_ttm",
        "市净率": "pb",
        "总市值": "market_cap",
        "流通市值": "float_market_cap",
    }
    frame = raw.rename(columns=column_map).copy()
    keep_columns = [
        "symbol",
        "name",
        "open",
        "high",
        "low",
        "close",
        "previous_close",
        "volume",
        "amount",
        "change_pct",
        "change_amount",
        "amplitude",
        "turnover_rate",
        "pe_ttm",
        "pb",
        "market_cap",
        "float_market_cap",
    ]
    frame = frame[[column for column in keep_columns if column in frame.columns]].copy()
    if "symbol" in frame.columns:
        frame["symbol"] = frame["symbol"].astype(str).str.zfill(6)
    frame = _to_numeric(
        frame,
        [
            "open",
            "high",
            "low",
            "close",
            "previous_close",
            "volume",
            "amount",
            "change_pct",
            "change_amount",
            "amplitude",
            "turnover_rate",
            "pe_ttm",
            "pb",
            "market_cap",
            "float_market_cap",
        ],
    )
    frame.insert(0, "as_of_date", pd.Timestamp.today().date().isoformat())
    frame["market"] = "A_share"
    frame["source"] = "akshare.stock_zh_a_spot_em"
    frame["is_real_data"] = True
    return frame


def normalize_akshare_code_name(raw: pd.DataFrame) -> pd.DataFrame:
    """Normalize an A-share code/name universe fallback."""
    column_map = {
        "code": "symbol",
        "代码": "symbol",
        "name": "name",
        "名称": "name",
    }
    columns = [
        "as_of_date",
        "symbol",
        "name",
        "open",
        "high",
        "low",
        "close",
        "previous_close",
        "volume",
        "amount",
        "change_pct",
        "change_amount",
        "amplitude",
        "turnover_rate",
        "pe_ttm",
        "pb",
        "market_cap",
        "float_market_cap",
        "market",
        "source",
        "is_real_data",
        "is_realtime_snapshot",
    ]
    if raw.empty:
        return pd.DataFrame(columns=columns)
    frame = raw.rename(columns=column_map).copy()
    if not {"symbol", "name"}.issubset(frame.columns):
        return pd.DataFrame(columns=columns)
    frame["symbol"] = frame["symbol"].astype(str).str.zfill(6)
    frame["name"] = frame["name"].astype(str)
    for column in columns:
        if column not in frame.columns:
            frame[column] = pd.NA
    frame["as_of_date"] = pd.Timestamp.today().date().isoformat()
    frame["market"] = "A_share"
    frame["source"] = "akshare.stock_info_a_code_name"
    frame["is_real_data"] = True
    frame["is_realtime_snapshot"] = False
    return frame[columns]


def normalize_akshare_history(
    raw: pd.DataFrame,
    symbol: str,
    *,
    adjust: str,
    source: str = "akshare.stock_zh_a_hist",
) -> pd.DataFrame:
    """Normalize AkShare historical OHLCV columns into the project contract."""
    columns = [
        "date",
        "symbol",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "amount",
        "amplitude",
        "change_pct",
        "change_amount",
        "turnover_rate",
        "market",
        "adjust",
        "source",
        "is_real_data",
    ]
    if raw.empty:
        return _empty_frame(columns)

    column_map = {
        "日期": "date",
        "开盘": "open",
        "收盘": "close",
        "最高": "high",
        "最低": "low",
        "成交量": "volume",
        "成交额": "amount",
        "振幅": "amplitude",
        "涨跌幅": "change_pct",
        "涨跌额": "change_amount",
        "换手率": "turnover_rate",
        "turnover": "turnover_rate",
    }
    frame = raw.rename(columns=column_map).copy()
    if "date" not in frame.columns:
        return _empty_frame(columns)
    frame["symbol"] = symbol.strip().zfill(6)
    keep_columns = [
        "date",
        "symbol",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "amount",
        "amplitude",
        "change_pct",
        "change_amount",
        "turnover_rate",
    ]
    frame = frame[[column for column in keep_columns if column in frame.columns]].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame.dropna(subset=["date"]).sort_values("date")
    frame["date"] = frame["date"].dt.date.astype(str)
    frame = _to_numeric(
        frame,
        [
            "open",
            "high",
            "low",
            "close",
            "volume",
            "amount",
            "amplitude",
            "change_pct",
            "change_amount",
            "turnover_rate",
        ],
    )
    frame["market"] = "A_share"
    frame["adjust"] = adjust
    frame["source"] = source
    frame["is_real_data"] = True
    return frame


def normalize_akshare_company_info(raw: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Normalize public company profile fields into item/value rows."""
    columns = ["symbol", "item", "value", "source", "is_real_data"]
    if raw.empty:
        return _empty_frame(columns)

    frame = raw.rename(columns={"项目": "item", "指标": "item", "值": "value"}).copy()
    if not {"item", "value"}.issubset(frame.columns) and len(frame.columns) >= 2:
        frame = frame.rename(columns={frame.columns[0]: "item", frame.columns[1]: "value"})
    if not {"item", "value"}.issubset(frame.columns):
        return _empty_frame(columns)

    frame = frame[["item", "value"]].dropna(how="all").copy()
    frame.insert(0, "symbol", symbol.strip().zfill(6))
    frame["item"] = frame["item"].astype(str)
    frame["value"] = frame["value"].astype(str)
    frame["source"] = "akshare.stock_individual_info_em"
    frame["is_real_data"] = True
    return frame[columns]


def normalize_cninfo_company_profile(raw: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Normalize CNInfo company profile wide rows into item/value rows."""
    columns = ["symbol", "item", "value", "source", "is_real_data"]
    if raw.empty:
        return _empty_frame(columns)

    records: list[dict[str, Any]] = []
    first = raw.iloc[0]
    for item, value in first.items():
        if pd.isna(value):
            continue
        text = str(value).strip()
        if not text or text.lower() == "none":
            continue
        records.append(
            {
                "symbol": symbol.strip().zfill(6),
                "item": str(item),
                "value": text,
                "source": "akshare.stock_profile_cninfo",
                "is_real_data": True,
            }
        )
    return pd.DataFrame(records, columns=columns) if records else _empty_frame(columns)


def normalize_akshare_financial_indicators(raw: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Normalize public financial indicators while preserving source columns."""
    base_columns = ["symbol", "report_date", "source", "is_real_data"]
    if raw.empty:
        return _empty_frame(base_columns)

    frame = raw.rename(columns={"日期": "report_date", "报告期": "report_date"}).copy()
    if "report_date" not in frame.columns and len(frame.columns) > 0:
        frame = frame.rename(columns={frame.columns[0]: "report_date"})
    frame.insert(0, "symbol", symbol.strip().zfill(6))
    if "report_date" in frame.columns:
        frame["report_date"] = frame["report_date"].astype(str)
        frame = frame.sort_values("report_date", ascending=False)
    frame = _to_numeric(
        frame,
        [
            "净资产收益率(%)",
            "资产负债率(%)",
            "销售毛利率(%)",
            "营业收入同比增长率(%)",
            "净利润同比增长率(%)",
            "每股经营性现金流(元)",
            "摊薄每股收益(元)",
        ],
    )
    frame["source"] = "akshare.stock_financial_analysis_indicator"
    frame["is_real_data"] = True
    return frame


def normalize_akshare_stock_news(raw: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Normalize public stock news fields."""
    columns = ["date", "symbol", "title", "content", "source_name", "url", "source", "is_real_data"]
    if raw.empty:
        return _empty_frame(columns)

    frame = raw.rename(
        columns={
            "发布时间": "date",
            "新闻标题": "title",
            "新闻内容": "content",
            "文章来源": "source_name",
            "新闻链接": "url",
            "链接": "url",
        }
    ).copy()
    for column in ["date", "title", "content", "source_name", "url"]:
        if column not in frame.columns:
            frame[column] = ""
    frame["symbol"] = symbol.strip().zfill(6)
    frame["date"] = frame["date"].astype(str)
    frame["title"] = frame["title"].astype(str)
    frame["content"] = frame["content"].astype(str)
    frame["source_name"] = frame["source_name"].astype(str)
    frame["url"] = frame["url"].astype(str)
    frame["source"] = "akshare.stock_news_em"
    frame["is_real_data"] = True
    return frame[columns].sort_values("date", ascending=False)


def normalize_akshare_announcements(
    raw: pd.DataFrame,
    symbol: str,
    *,
    source: str = "akshare.stock_notice_report",
) -> pd.DataFrame:
    """Normalize public announcement fields and filter by symbol when possible."""
    columns = ["date", "symbol", "name", "title", "category", "url", "source", "is_real_data"]
    normalized_symbol = symbol.strip().zfill(6)
    if raw.empty:
        return _empty_frame(columns)

    frame = raw.rename(
        columns={
            "公告日期": "date",
            "公告时间": "date",
            "代码": "symbol",
            "名称": "name",
            "简称": "name",
            "公告标题": "title",
            "公告类型": "category",
            "网址": "url",
            "公告链接": "url",
        }
    ).copy()
    if "symbol" in frame.columns:
        frame["symbol"] = frame["symbol"].astype(str).str.zfill(6)
        frame = frame[frame["symbol"] == normalized_symbol]
    else:
        frame["symbol"] = normalized_symbol
    for column in ["date", "name", "title", "category", "url"]:
        if column not in frame.columns:
            frame[column] = ""
        frame[column] = frame[column].astype(str)
    frame["source"] = source
    frame["is_real_data"] = True
    return frame[columns].sort_values("date", ascending=False)


def normalize_akshare_industry_peers(raw: pd.DataFrame) -> pd.DataFrame:
    """Normalize public industry constituent fields."""
    columns = [
        "symbol",
        "name",
        "close",
        "change_pct",
        "pe_ttm",
        "pb",
        "market_cap",
        "source",
        "is_real_data",
    ]
    if raw.empty:
        return _empty_frame(columns)

    frame = raw.rename(
        columns={
            "代码": "symbol",
            "名称": "name",
            "最新价": "close",
            "涨跌幅": "change_pct",
            "市盈率-动态": "pe_ttm",
            "市净率": "pb",
            "总市值": "market_cap",
        }
    ).copy()
    for column in ["symbol", "name", "close", "change_pct", "pe_ttm", "pb", "market_cap"]:
        if column not in frame.columns:
            frame[column] = pd.NA
    frame["symbol"] = frame["symbol"].astype(str).str.zfill(6)
    frame = _to_numeric(frame, ["close", "change_pct", "pe_ttm", "pb", "market_cap"])
    frame["source"] = "akshare.stock_board_industry_cons_em"
    frame["is_real_data"] = True
    return frame[columns]


def normalize_akshare_peer_comparison(
    *,
    valuation: pd.DataFrame,
    scale: pd.DataFrame,
    growth: pd.DataFrame,
    dupont: pd.DataFrame,
) -> pd.DataFrame:
    """Normalize Eastmoney F10 peer comparison tables into peer rows."""
    columns = [
        "symbol",
        "name",
        "close",
        "change_pct",
        "pe_ttm",
        "pb",
        "market_cap",
        "revenue_growth_ttm",
        "profit_growth_ttm",
        "roe_3y_average",
        "source",
        "is_real_data",
    ]
    frames: list[pd.DataFrame] = []

    if not valuation.empty:
        value_frame = valuation.rename(
            columns={
                "代码": "symbol",
                "简称": "name",
                "市盈率-TTM": "pe_ttm",
                "市净率-MRQ": "pb",
                "市净率-24A": "pb_annual",
            }
        ).copy()
        if "pb" not in value_frame.columns and "pb_annual" in value_frame.columns:
            value_frame["pb"] = value_frame["pb_annual"]
        frames.append(value_frame[[column for column in ["symbol", "name", "pe_ttm", "pb"] if column in value_frame]])

    if not scale.empty:
        scale_frame = scale.rename(
            columns={
                "代码": "symbol",
                "简称": "name",
                "总市值": "market_cap",
            }
        ).copy()
        frames.append(scale_frame[[column for column in ["symbol", "name", "market_cap"] if column in scale_frame]])

    if not growth.empty:
        growth_frame = growth.rename(
            columns={
                "代码": "symbol",
                "简称": "name",
                "营业收入增长率-TTM": "revenue_growth_ttm",
                "净利润增长率-TTM": "profit_growth_ttm",
            }
        ).copy()
        frames.append(
            growth_frame[
                [
                    column
                    for column in ["symbol", "name", "revenue_growth_ttm", "profit_growth_ttm"]
                    if column in growth_frame
                ]
            ]
        )

    if not dupont.empty:
        dupont_frame = dupont.rename(
            columns={
                "代码": "symbol",
                "简称": "name",
                "ROE-3年平均": "roe_3y_average",
            }
        ).copy()
        frames.append(dupont_frame[[column for column in ["symbol", "name", "roe_3y_average"] if column in dupont_frame]])

    if not frames:
        return _empty_frame(columns)

    merged = frames[0].copy()
    for frame in frames[1:]:
        if "symbol" not in frame.columns:
            continue
        join_columns = ["symbol"] + (["name"] if "name" in frame.columns and "name" in merged.columns else [])
        merged = merged.merge(frame, on=join_columns, how="outer")

    merged["symbol"] = merged["symbol"].astype(str).str.replace(",", "", regex=False).str.zfill(6)
    merged = merged[merged["symbol"].str.match(r"^\d{6}$", na=False)].copy()
    if merged.empty:
        return _empty_frame(columns)
    if "name" not in merged.columns:
        merged["name"] = ""
    for column in columns:
        if column not in merged.columns:
            merged[column] = pd.NA
    merged = _to_numeric(
        merged,
        [
            "close",
            "change_pct",
            "pe_ttm",
            "pb",
            "market_cap",
            "revenue_growth_ttm",
            "profit_growth_ttm",
            "roe_3y_average",
        ],
    )
    merged["source"] = "akshare.stock_zh_valuation_comparison_em"
    merged["is_real_data"] = True
    return merged[columns].drop_duplicates(subset=["symbol"])


def create_akshare_provider(**kwargs: Any) -> AkShareDataProvider:
    """Create a read-only AkShare provider."""
    return AkShareDataProvider(**kwargs)
