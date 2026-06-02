"""Fast single-stock price threshold backtest."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from src.backtesting.metrics import (
    calculate_annualized_return,
    calculate_max_drawdown,
    calculate_sharpe_ratio,
    calculate_total_return,
    calculate_volatility,
)


@dataclass(frozen=True)
class PriceThresholdSpec:
    """A simple buy-range / sell-threshold rule."""

    buy_below: float | None = None
    buy_above: float | None = None
    sell_above: float | None = None


@dataclass
class PriceThresholdBacktestResult:
    """Backtest output for a single-stock threshold strategy."""

    symbol: str
    buy_below: float | None
    buy_above: float | None
    sell_above: float | None
    start_date: str
    end_date: str
    total_return: float
    annualized_return: float
    max_drawdown: float
    volatility: float
    sharpe_ratio: float
    trade_count: int
    benchmark_return: float
    benchmark_max_drawdown: float
    benchmark_sharpe_ratio: float
    exposure_ratio: float
    win_rate: float | None
    data_rows: int
    data_sources: list[str] = field(default_factory=list)
    data_quality: dict[str, Any] = field(default_factory=dict)
    execution_quality: dict[str, Any] = field(default_factory=dict)
    equity_curve: list[dict[str, Any]] = field(default_factory=list)
    trades: list[dict[str, Any]] = field(default_factory=list)
    rejected_signals: list[dict[str, Any]] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def parse_price_threshold_strategy(text: str) -> PriceThresholdSpec | None:
    """Parse phrases like '低于 30 买入，高于 40 卖出' or '20 到 30 之间买入'."""
    normalized = (
        (text or "")
        .replace("，", ",")
        .replace("。", ".")
        .replace("；", ",")
        .replace("、", ",")
        .replace("至", "到")
    )
    numbers = [float(item) for item in re.findall(r"(?<!\d)(\d+(?:\.\d+)?)(?!\d)", normalized)]
    if not numbers:
        return None

    buy_below: float | None = None
    buy_above: float | None = None
    sell_above: float | None = None

    range_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:到|-|~|—|－)\s*(\d+(?:\.\d+)?)"
        r"\s*(?:之间|区间|范围内)?\s*(?:买入|建仓|加仓|就买|可买|可以买)",
        normalized,
    )
    if range_match:
        low, high = sorted([float(range_match.group(1)), float(range_match.group(2))])
        buy_above = low
        buy_below = high

    for clause in re.split(r"[,.;]", normalized):
        is_buy_clause = any(word in clause for word in ["买入", "建仓", "加仓", "就买", "可买"])
        is_sell_clause = any(word in clause for word in ["卖出", "止盈", "清仓", "减仓"])
        low_match = re.search(r"(?:低于|跌破|小于|不高于|不超过|<=)\s*(\d+(?:\.\d+)?)", clause)
        high_match = re.search(r"(?:高于|超过|大于|不低于|>=|涨到)\s*(\d+(?:\.\d+)?)", clause)
        if is_buy_clause:
            if low_match:
                buy_below = float(low_match.group(1))
            if high_match:
                buy_above = float(high_match.group(1))
        elif is_sell_clause:
            if high_match:
                sell_above = float(high_match.group(1))

    if buy_below is None and any(word in normalized for word in ["低于", "跌破", "小于"]) and numbers:
        buy_below = numbers[0]
    if sell_above is None and any(word in normalized for word in ["卖出", "止盈", "清仓"]) and len(numbers) >= 2:
        sell_above = numbers[1]

    if buy_below is None and buy_above is None:
        return None
    if buy_below is not None and buy_above is not None and buy_above >= buy_below:
        buy_above = None
    if sell_above is not None and buy_below is not None and sell_above <= buy_below:
        sell_above = None
    return PriceThresholdSpec(buy_below=buy_below, buy_above=buy_above, sell_above=sell_above)


def _is_buy_triggered(close: float, spec: PriceThresholdSpec) -> bool:
    """Return whether the close price satisfies the buy range."""
    if spec.buy_below is not None and close > spec.buy_below:
        return False
    if spec.buy_above is not None and close < spec.buy_above:
        return False
    return True


def _source_priority(source: str) -> int:
    """Prefer stable daily history sources when several rows exist for one day."""
    priorities = {
        "akshare.stock_zh_a_hist": 0,
        "akshare.stock_zh_a_daily": 1,
        "akshare.stock_zh_a_hist_tx": 2,
        "user_supplied": 3,
    }
    return priorities.get(source or "", 9)


def _prepare_price_frame(prices: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any], list[str]]:
    """Clean price data and summarize data credibility."""
    required = {"date", "close"}
    missing = required - set(prices.columns)
    if missing:
        raise ValueError(f"价格数据缺少字段：{', '.join(sorted(missing))}")

    frame = prices.copy()
    if "source" not in frame.columns:
        frame["source"] = "user_supplied"
    if "adjust" not in frame.columns:
        frame["adjust"] = ""
    if "is_real_data" not in frame.columns:
        frame["is_real_data"] = True
    for column in ["open", "high", "low", "volume", "amount", "change_pct"]:
        if column not in frame.columns:
            frame[column] = pd.NA

    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    for column in ["open", "high", "low", "close", "volume", "amount", "change_pct"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame["source"] = frame["source"].fillna("unknown").astype(str)
    frame["adjust"] = frame["adjust"].fillna("").astype(str)
    frame["is_real_data"] = frame["is_real_data"].astype(bool)
    frame = frame.dropna(subset=["date", "close"])
    frame = frame[frame["close"] > 0].copy()
    if frame.empty:
        raise ValueError("没有可用于阈值回测的价格数据。")

    raw_rows = len(frame)
    duplicate_rows = int(frame.duplicated(subset=["date"]).sum())
    frame["_real_priority"] = frame["is_real_data"].map(lambda value: 0 if value else 1)
    frame["_adjust_priority"] = frame["adjust"].map(lambda value: 0 if value == "qfq" else 1)
    frame["_source_priority"] = frame["source"].map(_source_priority)
    frame = (
        frame.sort_values(["date", "_real_priority", "_adjust_priority", "_source_priority"])
        .drop_duplicates(subset=["date"], keep="first")
        .sort_values("date")
        .drop(columns=["_real_priority", "_adjust_priority", "_source_priority"])
    )
    frame["_prev_close"] = frame["close"].shift(1)
    inferred_return = frame["close"] / frame["_prev_close"] - 1.0
    reported_return = frame["change_pct"] / 100.0
    frame["_daily_return"] = reported_return.where(reported_return.notna(), inferred_return)

    start = frame["date"].iloc[0]
    end = frame["date"].iloc[-1]
    coverage_years = max((end - start).days, 1) / 365.25
    real_ratio = float(frame["is_real_data"].mean())
    sources = sorted(frame["source"].dropna().astype(str).unique().tolist())
    adjusts = sorted([item for item in frame["adjust"].dropna().astype(str).unique().tolist() if item])
    missing_market_fields = [
        column for column in ["open", "high", "low", "volume", "amount"] if frame[column].isna().all()
    ]

    quality_score = 100
    notes: list[str] = []
    if len(frame) < 120:
        quality_score -= 35
        notes.append("交易日少于 120 天，样本明显偏短。")
    elif len(frame) < 252:
        quality_score -= 20
        notes.append("交易日少于约 1 年，样本跨度偏短。")
    if coverage_years < 1:
        quality_score -= 15
        notes.append("自然时间跨度不足 1 年。")
    elif coverage_years < 3:
        quality_score -= 8
        notes.append("自然时间跨度不足 3 年，跨市场周期观察仍偏短。")
    if real_ratio < 1.0:
        quality_score -= 25
        notes.append("价格数据中包含非真实行情或用户自备数据。")
    if duplicate_rows:
        quality_score -= min(10, duplicate_rows)
        notes.append(f"原始数据存在 {duplicate_rows} 条同日重复记录，已按源优先级去重。")
    if not sources:
        quality_score -= 10
        notes.append("缺少明确数据源字段。")
    if not adjusts:
        quality_score -= 5
        notes.append("缺少复权口径字段，涉及长期区间时需要复核分红除权影响。")
    if missing_market_fields:
        quality_score -= min(18, len(missing_market_fields) * 4)
        notes.append(
            "缺少 "
            + "、".join(missing_market_fields)
            + " 字段，停牌、涨跌停和真实成交约束只能粗略估计。"
        )

    bounded_score = max(0, min(100, quality_score))
    if bounded_score >= 85 and coverage_years >= 3 and not missing_market_fields:
        credibility_label = "较高：可作为研究级回测参考"
    elif bounded_score >= 70:
        credibility_label = "中等：可试算，但关键结论仍需复核"
    else:
        credibility_label = "偏低：只能作为粗略演示或初筛"

    quality = {
        "quality_score": bounded_score,
        "credibility_label": credibility_label,
        "raw_rows": raw_rows,
        "deduped_rows": len(frame),
        "duplicate_rows": duplicate_rows,
        "start_date": start.date().isoformat(),
        "end_date": end.date().isoformat(),
        "coverage_years": coverage_years,
        "real_data_ratio": real_ratio,
        "sources": sources,
        "adjusts": adjusts,
        "missing_market_fields": missing_market_fields,
        "notes": notes,
    }
    return frame, quality, notes


def _filter_price_window(
    prices: pd.DataFrame,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
) -> pd.DataFrame:
    """Filter prices by an optional inclusive date window before cleaning."""
    if not start_date and not end_date:
        return prices
    if "date" not in prices.columns:
        return prices

    frame = prices.copy()
    parsed_dates = pd.to_datetime(frame["date"], errors="coerce")
    mask = parsed_dates.notna()
    if start_date:
        parsed_start = pd.to_datetime(start_date, errors="coerce")
        if pd.isna(parsed_start):
            raise ValueError(f"无法解析回测开始日期：{start_date}")
        mask &= parsed_dates >= parsed_start
    if end_date:
        parsed_end = pd.to_datetime(end_date, errors="coerce")
        if pd.isna(parsed_end):
            raise ValueError(f"无法解析回测结束日期：{end_date}")
        mask &= parsed_dates <= parsed_end
    filtered = frame.loc[mask].copy()
    if filtered.empty:
        raise ValueError("所选回测区间内没有可用价格数据。")
    return filtered


def _a_share_limit_threshold(symbol: str) -> float:
    """Return a rough A-share daily limit threshold for execution checks."""
    normalized = str(symbol).strip().zfill(6)
    if normalized.startswith(("300", "301", "688", "689")):
        return 0.1975
    if normalized.startswith(("43", "83", "87", "88", "92")):
        return 0.2975
    return 0.0975


def _is_zero_or_missing(value: Any) -> bool:
    """Return whether an optional numeric trading field indicates no trading."""
    numeric = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    return bool(pd.notna(numeric) and float(numeric) <= 0)


def _execution_flags(row: dict[str, Any], symbol: str) -> dict[str, Any]:
    """Infer tradability and daily limit status from OHLCV data."""
    daily_return = pd.to_numeric(pd.Series([row.get("_daily_return")]), errors="coerce").iloc[0]
    threshold = _a_share_limit_threshold(symbol)
    limit_up = bool(pd.notna(daily_return) and float(daily_return) >= threshold)
    limit_down = bool(pd.notna(daily_return) and float(daily_return) <= -threshold)
    no_volume = _is_zero_or_missing(row.get("volume"))
    no_amount = _is_zero_or_missing(row.get("amount"))
    suspended = no_volume and (pd.isna(row.get("amount")) or no_amount)
    return {
        "daily_return": float(daily_return) if pd.notna(daily_return) else None,
        "limit_up": limit_up,
        "limit_down": limit_down,
        "suspended": suspended,
        "tradable": not suspended,
    }


def _blocked_reason(side: str, flags: dict[str, Any]) -> str | None:
    """Return why a signal should not be filled under conservative A-share assumptions."""
    if flags["suspended"]:
        return "停牌或无成交量，信号当日不成交"
    if side == "buy" and flags["limit_up"]:
        return "涨停附近买入可能排队失败，按未成交处理"
    if side == "sell" and flags["limit_down"]:
        return "跌停附近卖出可能排队失败，按未成交处理"
    return None


def _closed_trade_returns(trades: list[dict[str, Any]], transaction_cost: float) -> list[float]:
    """Calculate closed round-trip returns from buy/sell pairs."""
    returns: list[float] = []
    pending_buy: dict[str, Any] | None = None
    for trade in trades:
        if trade.get("side") == "buy":
            pending_buy = trade
        elif trade.get("side") == "sell" and pending_buy is not None:
            buy_price = float(pending_buy["price"])
            sell_price = float(trade["price"])
            if buy_price > 0:
                returns.append((sell_price / buy_price) * (1 - transaction_cost) ** 2 - 1)
            pending_buy = None
    return returns


def run_price_threshold_backtest(
    prices: pd.DataFrame,
    *,
    symbol: str,
    spec: PriceThresholdSpec,
    initial_cash: float = 100_000.0,
    transaction_cost: float = 0.001,
    start_date: str | None = None,
    end_date: str | None = None,
) -> PriceThresholdBacktestResult:
    """Run a fast all-in/all-out threshold backtest on local prices."""
    windowed_prices = _filter_price_window(prices, start_date=start_date, end_date=end_date)
    frame, data_quality, data_notes = _prepare_price_frame(windowed_prices)
    if start_date:
        data_quality["requested_start_date"] = pd.to_datetime(start_date).date().isoformat()
    if end_date:
        data_quality["requested_end_date"] = pd.to_datetime(end_date).date().isoformat()

    cash = float(initial_cash)
    shares = 0.0
    trades: list[dict[str, Any]] = []
    rejected_signals: list[dict[str, Any]] = []
    equity_curve: list[dict[str, Any]] = []
    limit_up_days = 0
    limit_down_days = 0
    suspended_days = 0
    for row in frame.to_dict("records"):
        date = row["date"].date().isoformat()
        close = float(row["close"])
        flags = _execution_flags(row, symbol)
        limit_up_days += int(flags["limit_up"])
        limit_down_days += int(flags["limit_down"])
        suspended_days += int(flags["suspended"])
        if shares <= 0 and _is_buy_triggered(close, spec):
            reason = _blocked_reason("buy", flags)
            if reason:
                rejected_signals.append(
                    {
                        "date": date,
                        "side": "buy",
                        "price": close,
                        "reason": reason,
                        "daily_return": flags["daily_return"],
                    }
                )
            else:
                shares = (cash * (1 - transaction_cost)) / close
                cash = 0.0
                trades.append({"date": date, "side": "buy", "price": close, "shares": shares})
        elif shares > 0 and spec.sell_above is not None and close >= spec.sell_above:
            reason = _blocked_reason("sell", flags)
            if reason:
                rejected_signals.append(
                    {
                        "date": date,
                        "side": "sell",
                        "price": close,
                        "reason": reason,
                        "daily_return": flags["daily_return"],
                    }
                )
            else:
                cash = shares * close * (1 - transaction_cost)
                trades.append({"date": date, "side": "sell", "price": close, "shares": shares})
                shares = 0.0
        equity = cash + shares * close
        equity_curve.append(
            {
                "date": date,
                "equity": equity,
                "close": close,
                "cash": cash,
                "shares": shares,
                "daily_return": flags["daily_return"],
                "limit_up": flags["limit_up"],
                "limit_down": flags["limit_down"],
                "suspended": flags["suspended"],
            }
        )

    equity = pd.Series([item["equity"] for item in equity_curve], dtype=float)
    returns = equity.pct_change().fillna(0.0)
    benchmark_equity = initial_cash * frame["close"].reset_index(drop=True) / float(frame["close"].iloc[0])
    benchmark_returns = benchmark_equity.pct_change().fillna(0.0)
    closed_returns = _closed_trade_returns(trades, transaction_cost)
    win_rate = (
        sum(1 for item in closed_returns if item > 0) / len(closed_returns)
        if closed_returns
        else None
    )
    exposure_ratio = (
        sum(1 for item in equity_curve if float(item.get("shares", 0.0)) > 0) / len(equity_curve)
        if equity_curve
        else 0.0
    )
    total_return = calculate_total_return(equity)
    annualized_return = calculate_annualized_return(equity)
    max_drawdown = calculate_max_drawdown(equity)
    volatility = calculate_volatility(returns)
    sharpe_ratio = calculate_sharpe_ratio(returns)
    benchmark_return = calculate_total_return(benchmark_equity)
    benchmark_max_drawdown = calculate_max_drawdown(benchmark_equity)
    benchmark_sharpe_ratio = calculate_sharpe_ratio(benchmark_returns)
    data_sources = list(data_quality.get("sources", []))
    total_signals = len(trades) + len(rejected_signals)
    execution_quality = {
        "total_signals": total_signals,
        "executed_trades": len(trades),
        "rejected_signals": len(rejected_signals),
        "blocked_buy_signals": sum(1 for item in rejected_signals if item.get("side") == "buy"),
        "blocked_sell_signals": sum(1 for item in rejected_signals if item.get("side") == "sell"),
        "execution_rate": len(trades) / total_signals if total_signals else 1.0,
        "limit_up_days": limit_up_days,
        "limit_down_days": limit_down_days,
        "suspended_days": suspended_days,
        "tradable_days": len(frame) - suspended_days,
        "constraint_model": "A 股日线近似：停牌/无成交量不交易；涨停附近不追买；跌停附近不强卖。",
    }
    assumptions = [
        "使用日线收盘价触发买入/卖出，未被成交约束拦截的信号按当日收盘价成交。",
        f"单边交易成本按 {transaction_cost:.2%} 估算。",
        "基准为同一区间买入并持有该标的，不含择时规则。",
        "已按日线近似处理停牌、无成交量、涨停附近追买失败、跌停附近卖出失败。",
        "仍未模拟盘口排队位置、逐笔成交、真实冲击成本、分红税费和融资融券约束。",
    ]
    warnings = [
        "阈值回测是历史模拟，不代表未来收益。",
        "当前为单票全仓/空仓模型，真实交易还需要进一步核验盘口、停复牌、涨跌停和税费。",
    ]
    warnings.extend(data_notes)
    if rejected_signals:
        warnings.append(f"本次有 {len(rejected_signals)} 个信号被停牌、涨跌停或无成交量约束拦截，已按未成交处理。")
    if data_quality.get("quality_score", 0) < 80:
        warnings.append("数据质量评分低于 80，需要先补齐更长历史或更可靠数据源再下结论。")
    if not trades:
        warnings.append("历史区间内没有触发买入条件。")
    if spec.sell_above is None:
        warnings.append("未识别到明确卖出阈值，回测采用买入后持有到区间结束。")

    return PriceThresholdBacktestResult(
        symbol=symbol,
        buy_below=spec.buy_below,
        buy_above=spec.buy_above,
        sell_above=spec.sell_above,
        start_date=equity_curve[0]["date"],
        end_date=equity_curve[-1]["date"],
        total_return=total_return,
        annualized_return=annualized_return,
        max_drawdown=max_drawdown,
        volatility=volatility,
        sharpe_ratio=sharpe_ratio,
        trade_count=len(trades),
        benchmark_return=benchmark_return,
        benchmark_max_drawdown=benchmark_max_drawdown,
        benchmark_sharpe_ratio=benchmark_sharpe_ratio,
        exposure_ratio=exposure_ratio,
        win_rate=win_rate,
        data_rows=len(frame),
        data_sources=data_sources,
        data_quality=data_quality,
        execution_quality=execution_quality,
        equity_curve=equity_curve,
        trades=trades,
        rejected_signals=rejected_signals,
        assumptions=assumptions,
        warnings=warnings,
    )
