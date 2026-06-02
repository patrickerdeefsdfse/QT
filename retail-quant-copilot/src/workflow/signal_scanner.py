"""Rule-based strategy signal scanner."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from src.strategy.schema import FilterRule, StrategySpec, model_to_dict


@dataclass
class SignalRow:
    """One scan result row for a symbol."""

    symbol: str
    name: str = ""
    status: str = "rejected"
    score: float = 0.0
    latest_date: str = ""
    reasons: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly row."""
        return {
            "symbol": self.symbol,
            "name": self.name,
            "status": self.status,
            "score": round(float(self.score), 4),
            "latest_date": self.latest_date,
            "reasons": self.reasons,
            "evidence": self.evidence,
        }


@dataclass
class SignalScanResult:
    """Full signal scan result."""

    strategy_name: str
    strategy_type: str
    as_of_date: str
    data_source: str
    rows: list[SignalRow]
    warnings: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)

    @property
    def candidates(self) -> list[SignalRow]:
        """Rows that passed the strategy scan."""
        return [row for row in self.rows if row.status == "candidate"]

    def to_frame(self) -> pd.DataFrame:
        """Return a table-friendly DataFrame."""
        if not self.rows:
            return pd.DataFrame(
                columns=["symbol", "name", "status", "score", "latest_date", "reasons", "evidence"]
            )
        frame = pd.DataFrame([row.to_dict() for row in self.rows])
        frame["reasons"] = frame["reasons"].map("；".join)
        frame["evidence"] = frame["evidence"].map(str)
        return frame

    def to_payload(self) -> dict[str, Any]:
        """Return JSON-friendly data."""
        return {
            "strategy_name": self.strategy_name,
            "strategy_type": self.strategy_type,
            "as_of_date": self.as_of_date,
            "data_source": self.data_source,
            "candidate_count": len(self.candidates),
            "rows": [row.to_dict() for row in self.rows],
            "warnings": self.warnings,
            "assumptions": self.assumptions,
        }


def _normalize_as_of(prices: pd.DataFrame, as_of_date: str | None) -> pd.Timestamp:
    """Choose a safe as-of date from user input and available prices."""
    if as_of_date:
        parsed = pd.to_datetime(as_of_date, errors="coerce")
        if pd.notna(parsed):
            return parsed.normalize()
    if "date" not in prices.columns or prices.empty:
        return pd.Timestamp.today().normalize()
    dates = pd.to_datetime(prices["date"], errors="coerce").dropna()
    if dates.empty:
        return pd.Timestamp.today().normalize()
    return dates.max().normalize()


def _normalize_symbol(value: Any) -> str:
    """Normalize numeric A-share codes while preserving demo symbols like AAA."""
    text = str(value).strip()
    return text.zfill(6) if text.isdigit() else text


def _latest_fundamentals(fundamentals: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Return latest available fundamental rows without look-ahead."""
    if fundamentals.empty or "available_date" not in fundamentals.columns:
        return pd.DataFrame()
    frame = fundamentals.copy()
    frame["available_date"] = pd.to_datetime(frame["available_date"], errors="coerce")
    frame = frame[frame["available_date"] <= as_of].dropna(subset=["available_date"])
    if frame.empty:
        return frame
    return frame.sort_values("available_date").groupby("symbol", as_index=False).tail(1)


def _latest_prices(prices: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Return latest price rows up to the scan date."""
    if prices.empty or "date" not in prices.columns:
        return pd.DataFrame()
    frame = prices.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame[frame["date"] <= as_of].dropna(subset=["date"])
    if frame.empty:
        return frame
    return frame.sort_values("date").groupby("symbol", as_index=False).tail(1)


def _compare(value: Any, operator: str, threshold: Any) -> bool:
    """Evaluate a simple filter rule."""
    if operator == "==":
        return value == threshold
    if operator == "!=":
        return value != threshold
    if operator in {"in", "not_in"}:
        container = threshold if isinstance(threshold, (list, tuple, set)) else [threshold]
        result = value in container
        return result if operator == "in" else not result

    numeric_value = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    numeric_threshold = pd.to_numeric(pd.Series([threshold]), errors="coerce").iloc[0]
    if pd.isna(numeric_value) or pd.isna(numeric_threshold):
        return False
    if operator == ">":
        return float(numeric_value) > float(numeric_threshold)
    if operator == ">=":
        return float(numeric_value) >= float(numeric_threshold)
    if operator == "<":
        return float(numeric_value) < float(numeric_threshold)
    if operator == "<=":
        return float(numeric_value) <= float(numeric_threshold)
    return False


def _scan_fundamental_strategy(
    strategy: StrategySpec,
    prices: pd.DataFrame,
    fundamentals: pd.DataFrame,
    as_of: pd.Timestamp,
    *,
    data_source: str,
) -> SignalScanResult:
    """Scan latest fundamental rows against strategy filters."""
    latest_fund = _latest_fundamentals(fundamentals, as_of)
    latest_price = _latest_prices(prices, as_of)
    price_lookup = {
        _normalize_symbol(row["symbol"]): row.to_dict()
        for _, row in latest_price.iterrows()
        if "symbol" in row
    }
    rows: list[SignalRow] = []
    if latest_fund.empty:
        return SignalScanResult(
            strategy_name=strategy.strategy_name,
            strategy_type=strategy.strategy_type,
            as_of_date=as_of.date().isoformat(),
            data_source=data_source,
            rows=[],
            warnings=["没有可用于扫描的基本面数据，或 available_date 均晚于扫描日期。"],
            assumptions=["基本面扫描严格使用 available_date <= 扫描日期，避免未来函数。"],
        )

    rank_rules = [rule for rule in strategy.filters if rule.operator in {"rank_top", "rank_bottom"}]
    direct_rules = [rule for rule in strategy.filters if rule.operator not in {"rank_top", "rank_bottom"}]

    rank_pass: dict[str, set[str]] = {}
    for rule in rank_rules:
        if rule.field not in latest_fund.columns:
            continue
        numeric = pd.to_numeric(latest_fund[rule.field], errors="coerce")
        percentile = numeric.rank(pct=True)
        cutoff = float(rule.value)
        passed = latest_fund.loc[
            percentile >= cutoff if rule.operator == "rank_top" else percentile <= cutoff,
            "symbol",
        ]
        rank_pass[rule.field] = set(passed.astype(str))

    for _, item in latest_fund.iterrows():
        symbol = _normalize_symbol(item["symbol"])
        reasons: list[str] = []
        passed = 0
        total = 0
        for rule in direct_rules:
            total += 1
            if rule.field not in item.index:
                reasons.append(f"缺少字段 {rule.field}")
                continue
            if _compare(item[rule.field], rule.operator, rule.value):
                passed += 1
            else:
                reasons.append(rule.description or f"{rule.field} 未通过")
        for rule in rank_rules:
            total += 1
            if symbol in rank_pass.get(rule.field, set()):
                passed += 1
            else:
                reasons.append(rule.description or f"{rule.field} 排名未通过")

        price = price_lookup.get(symbol, {})
        evidence = {
            "available_date": item.get("available_date").date().isoformat()
            if pd.notna(item.get("available_date"))
            else "",
            "close": price.get("close"),
            "industry": item.get("industry") or price.get("industry"),
        }
        for rule in strategy.filters:
            if rule.field in item.index:
                evidence[rule.field] = item.get(rule.field)
        score = passed / total if total else 0.0
        rows.append(
            SignalRow(
                symbol=symbol,
                name=str(item.get("name", "")),
                status="candidate" if passed == total else "rejected",
                score=score,
                latest_date=str(evidence["available_date"]),
                reasons=["全部规则通过"] if passed == total else reasons,
                evidence={key: _json_ready(value) for key, value in evidence.items()},
            )
        )

    rows.sort(key=lambda row: (row.status != "candidate", -row.score, row.symbol))
    return SignalScanResult(
        strategy_name=strategy.strategy_name,
        strategy_type=strategy.strategy_type,
        as_of_date=as_of.date().isoformat(),
        data_source=data_source,
        rows=rows,
        assumptions=[
            "基本面扫描使用最新已披露可用数据，不使用扫描日期之后的数据。",
            "候选结果只是规则命中清单，不是买入建议。",
        ],
    )


def _scan_moving_average_strategy(
    strategy: StrategySpec,
    prices: pd.DataFrame,
    as_of: pd.Timestamp,
    *,
    data_source: str,
) -> SignalScanResult:
    """Scan latest moving-average trend signals."""
    if prices.empty or "date" not in prices.columns:
        return SignalScanResult(
            strategy_name=strategy.strategy_name,
            strategy_type=strategy.strategy_type,
            as_of_date=as_of.date().isoformat(),
            data_source=data_source,
            rows=[],
            warnings=["没有可用于扫描的价格数据。"],
        )

    short_ma = int(strategy.params.get("short_ma", 20))
    long_ma = int(strategy.params.get("long_ma", 60))
    frame = prices.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame["symbol"] = frame["symbol"].map(_normalize_symbol)
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    frame["volume"] = pd.to_numeric(frame.get("volume", 0), errors="coerce")
    frame = frame[frame["date"] <= as_of].dropna(subset=["date", "close"]).sort_values(["symbol", "date"])
    if frame.empty:
        return SignalScanResult(
            strategy_name=strategy.strategy_name,
            strategy_type=strategy.strategy_type,
            as_of_date=as_of.date().isoformat(),
            data_source=data_source,
            rows=[],
            warnings=["扫描日期之前没有价格数据。"],
        )

    frame[f"ma_{short_ma}"] = frame.groupby("symbol")["close"].transform(
        lambda values: values.rolling(short_ma).mean()
    )
    frame[f"ma_{long_ma}"] = frame.groupby("symbol")["close"].transform(
        lambda values: values.rolling(long_ma).mean()
    )
    latest = frame.groupby("symbol", as_index=False).tail(1).copy()
    latest["volume_percentile"] = latest["volume"].rank(pct=True)
    rows: list[SignalRow] = []
    for _, item in latest.iterrows():
        symbol = str(item["symbol"])
        reasons: list[str] = []
        close = item["close"]
        short_value = item[f"ma_{short_ma}"]
        long_value = item[f"ma_{long_ma}"]
        volume_percentile = item.get("volume_percentile", 0.0)
        if pd.isna(short_value) or pd.isna(long_value):
            reasons.append(f"历史样本不足，无法计算 {short_ma}/{long_ma} 日均线")
        else:
            if close <= short_value:
                reasons.append(f"收盘价未高于 {short_ma} 日均线")
            if short_value <= long_value:
                reasons.append(f"{short_ma} 日均线未高于 {long_ma} 日均线")
        if pd.isna(volume_percentile) or volume_percentile < 0.30:
            reasons.append("成交量流动性处于后 30%，暂不作为优先候选")

        trend_score = 0.0
        if pd.notna(short_value) and pd.notna(long_value) and long_value:
            trend_score += max(0.0, min(0.7, (short_value / long_value - 1.0) * 10))
        if pd.notna(short_value) and short_value:
            trend_score += max(0.0, min(0.2, (close / short_value - 1.0) * 5))
        if pd.notna(volume_percentile):
            trend_score += float(volume_percentile) * 0.1
        rows.append(
            SignalRow(
                symbol=symbol,
                name=str(item.get("name", "")),
                status="candidate" if not reasons else "rejected",
                score=trend_score if not reasons else max(0.0, trend_score * 0.5),
                latest_date=item["date"].date().isoformat(),
                reasons=["趋势和流动性规则通过"] if not reasons else reasons,
                evidence={
                    "close": _json_ready(close),
                    f"ma_{short_ma}": _json_ready(short_value),
                    f"ma_{long_ma}": _json_ready(long_value),
                    "volume_percentile": _json_ready(volume_percentile),
                    "industry": _json_ready(item.get("industry")),
                },
            )
        )

    rows.sort(key=lambda row: (row.status != "candidate", -row.score, row.symbol))
    return SignalScanResult(
        strategy_name=strategy.strategy_name,
        strategy_type=strategy.strategy_type,
        as_of_date=as_of.date().isoformat(),
        data_source=data_source,
        rows=rows,
        assumptions=[
            "趋势扫描只使用扫描日期及之前的价格数据。",
            "候选结果是规则命中清单，不代表未来涨跌，也不是买入建议。",
        ],
    )


def scan_strategy_signals(
    strategy: StrategySpec,
    prices: pd.DataFrame,
    *,
    fundamentals: pd.DataFrame | None = None,
    as_of_date: str | None = None,
    data_source: str = "demo",
) -> SignalScanResult:
    """Scan available data for symbols matching a structured strategy."""
    as_of = _normalize_as_of(prices, as_of_date)
    if strategy.strategy_type == "moving_average_trend":
        return _scan_moving_average_strategy(strategy, prices, as_of, data_source=data_source)
    if strategy.strategy_type == "etf_dca":
        etf_strategy = strategy.model_copy() if hasattr(strategy, "model_copy") else strategy.copy()
        return _scan_fundamental_strategy(
            etf_strategy,
            prices,
            fundamentals if fundamentals is not None else pd.DataFrame(),
            as_of,
            data_source=data_source,
        )
    return _scan_fundamental_strategy(
        strategy,
        prices,
        fundamentals if fundamentals is not None else pd.DataFrame(),
        as_of,
        data_source=data_source,
    )


def _json_ready(value: Any) -> Any:
    """Convert pandas/numpy values for display."""
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(value, "item"):
        try:
            return value.item()
        except ValueError:
            return value
    return value


def scan_payload_with_strategy(result: SignalScanResult, strategy: StrategySpec) -> dict[str, Any]:
    """Return a payload that includes the strategy and scan result."""
    return {
        "strategy": model_to_dict(strategy),
        "scan": result.to_payload(),
    }
