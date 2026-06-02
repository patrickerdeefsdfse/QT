"""Quality checks for external market data."""

from __future__ import annotations

import pandas as pd


def is_universe_fallback_frame(frame: pd.DataFrame) -> bool:
    """Return True when a frame is a code/name universe fallback, not a price frame."""
    if frame.empty:
        return False
    if "is_realtime_snapshot" in frame.columns:
        flags = frame["is_realtime_snapshot"].dropna()
        if not flags.empty and not flags.astype(bool).any():
            return True
    if "source" in frame.columns:
        sources = frame["source"].dropna().astype(str)
        if not sources.empty and sources.str.contains("stock_info_a_code_name", regex=False).all():
            return True
    return False


def classify_market_frame(frame: pd.DataFrame) -> str:
    """Classify a normalized market-data frame for UI messaging."""
    if frame.empty:
        return "empty"
    if is_universe_fallback_frame(frame):
        return "universe_fallback"
    if "date" in frame.columns:
        return "historical_price"
    return "realtime_snapshot"


def validate_universe_frame(frame: pd.DataFrame) -> list[str]:
    """Validate a code/name universe fallback without requiring price columns."""
    issues: list[str] = []
    required = {"symbol", "name", "source", "is_real_data"}
    missing = required - set(frame.columns)
    if missing:
        issues.append(f"缺少字段：{', '.join(sorted(missing))}")
        return issues

    if frame.empty:
        issues.append("数据为空。")
        return issues

    symbols = frame["symbol"].astype(str).str.replace(",", "", regex=False).str.zfill(6)
    invalid_symbols = ~symbols.str.match(r"^\d{6}$")
    if invalid_symbols.any():
        issues.append("symbol 存在无法识别的 6 位 A 股代码。")
    if frame["name"].fillna("").astype(str).str.strip().eq("").any():
        issues.append("name 存在空值。")
    if "is_realtime_snapshot" in frame.columns and frame["is_realtime_snapshot"].astype(bool).any():
        issues.append("股票池降级数据中出现了实时行情标记，请检查数据源归一化。")
    return issues


def validate_price_frame(frame: pd.DataFrame) -> list[str]:
    """Return human-readable quality issues for a normalized price frame."""
    issues: list[str] = []
    required = {"symbol", "open", "high", "low", "close", "source", "is_real_data"}
    missing = required - set(frame.columns)
    if missing:
        issues.append(f"缺少字段：{', '.join(sorted(missing))}")
        return issues

    if frame.empty:
        issues.append("数据为空。")
        return issues

    price_columns = [column for column in ["open", "high", "low", "close"] if column in frame.columns]
    for column in price_columns:
        numeric = pd.to_numeric(frame[column], errors="coerce")
        if numeric.isna().any():
            issues.append(f"{column} 存在无法解析的数值。")
        if (numeric <= 0).any():
            issues.append(f"{column} 存在非正价格。")

    high = pd.to_numeric(frame["high"], errors="coerce")
    low = pd.to_numeric(frame["low"], errors="coerce")
    close = pd.to_numeric(frame["close"], errors="coerce")
    if (high < low).any():
        issues.append("存在 high < low 的异常记录。")
    if ((close > high) | (close < low)).any():
        issues.append("存在 close 超出 high/low 区间的异常记录。")

    if "date" in frame.columns:
        parsed_dates = pd.to_datetime(frame["date"], errors="coerce")
        if parsed_dates.isna().any():
            issues.append("date 存在无法解析的日期。")
        if not parsed_dates.is_monotonic_increasing:
            issues.append("date 未按升序排列。")

    return issues


def summarize_frame(frame: pd.DataFrame) -> dict[str, object]:
    """Return a small summary for UI and CLI output."""
    summary: dict[str, object] = {
        "rows": int(len(frame)),
        "columns": int(len(frame.columns)),
        "symbols": int(frame["symbol"].nunique()) if "symbol" in frame.columns else 0,
    }
    if "date" in frame.columns and not frame.empty:
        dates = pd.to_datetime(frame["date"], errors="coerce").dropna()
        if not dates.empty:
            summary["start_date"] = dates.min().date().isoformat()
            summary["end_date"] = dates.max().date().isoformat()
    if "source" in frame.columns and not frame.empty:
        summary["source"] = str(frame["source"].iloc[0])
    if not frame.empty:
        summary["data_role"] = classify_market_frame(frame)
    if "is_realtime_snapshot" in frame.columns and not frame.empty:
        flags = frame["is_realtime_snapshot"].dropna()
        if not flags.empty:
            summary["is_realtime_snapshot"] = bool(flags.astype(bool).any())
    return summary
