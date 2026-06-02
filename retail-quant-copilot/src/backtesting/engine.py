"""Simple local backtest engine for demo StrategySpec objects."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import pandas as pd

from src.backtesting.metrics import (
    calculate_annualized_return,
    calculate_drawdown_curve,
    calculate_max_drawdown,
    calculate_sharpe_ratio,
    calculate_total_return,
    calculate_volatility,
)
from src.backtesting.assumptions import BACKTEST_ASSUMPTIONS, build_backtest_warnings
from src.backtesting.schema import BacktestMetrics, BacktestResult
from src.data_layer.loaders import load_fundamentals, load_prices
from src.strategy.schema import FilterRule, StrategySpec


@dataclass
class BacktestFrameSet:
    """Prepared price, return, and fundamental frames."""

    price_matrix: pd.DataFrame
    return_matrix: pd.DataFrame
    fundamentals: pd.DataFrame


def prepare_backtest_frames(
    prices: pd.DataFrame | None = None,
    fundamentals: pd.DataFrame | None = None,
) -> BacktestFrameSet:
    """Prepare input frames for repeatable local backtests."""
    price_frame = prices.copy() if prices is not None else load_prices()
    fundamental_frame = fundamentals.copy() if fundamentals is not None else load_fundamentals()

    price_frame["date"] = pd.to_datetime(price_frame["date"])
    if "available_date" in fundamental_frame.columns:
        fundamental_frame["available_date"] = pd.to_datetime(fundamental_frame["available_date"])
    elif "date" in fundamental_frame.columns:
        fundamental_frame["date"] = pd.to_datetime(fundamental_frame["date"])
        fundamental_frame["available_date"] = fundamental_frame["date"]
    if "period_end" in fundamental_frame.columns:
        fundamental_frame["period_end"] = pd.to_datetime(fundamental_frame["period_end"])

    price_matrix = (
        price_frame.pivot_table(index="date", columns="symbol", values="close", aggfunc="last")
        .sort_index()
        .ffill()
    )
    return_matrix = price_matrix.pct_change().fillna(0.0)
    return BacktestFrameSet(
        price_matrix=price_matrix,
        return_matrix=return_matrix,
        fundamentals=fundamental_frame.sort_values(["available_date", "symbol"]),
    )


def _rebalance_dates(dates: pd.DatetimeIndex, frequency: str) -> pd.DatetimeIndex:
    """Return trading dates used as rebalance points."""
    if dates.empty:
        raise ValueError("回测日期不能为空。")
    if frequency == "daily":
        return dates

    freq_map = {"weekly": "W-FRI", "monthly": "ME", "quarterly": "QE"}
    pandas_frequency = freq_map.get(frequency, "ME")
    grouped = pd.Series(dates, index=dates).groupby(pd.Grouper(freq=pandas_frequency)).last()
    rebalances = pd.DatetimeIndex(grouped.dropna().to_list())
    if dates[0] not in rebalances:
        rebalances = pd.DatetimeIndex([dates[0], *rebalances])
    return rebalances.sort_values().unique()


def _latest_fundamentals(fundamentals: pd.DataFrame, date: pd.Timestamp) -> pd.DataFrame:
    """Return the latest known fundamental row per symbol as of date."""
    date_column = "available_date" if "available_date" in fundamentals.columns else "date"
    available = fundamentals[fundamentals[date_column] <= date]
    if available.empty:
        return pd.DataFrame(columns=fundamentals.columns)
    return available.sort_values(date_column).groupby("symbol", as_index=False).tail(1)


def _compare(series: pd.Series, operator: str, value: Any, frame: pd.DataFrame) -> pd.Series:
    """Apply a filter operation to a frame column."""
    if operator in {">", ">=", "<", "<=", "==", "!="}:
        compare_value = frame[value] if isinstance(value, str) and value in frame.columns else value
        if operator == ">":
            return series > compare_value
        if operator == ">=":
            return series >= compare_value
        if operator == "<":
            return series < compare_value
        if operator == "<=":
            return series <= compare_value
        if operator == "==":
            return series == compare_value
        return series != compare_value
    if operator == "in":
        return series.isin(value)
    if operator == "not_in":
        return ~series.isin(value)
    if operator == "rank_top":
        pct = float(value)
        threshold = series.rank(pct=True, ascending=False) <= pct
        return threshold.fillna(False)
    if operator == "rank_bottom":
        pct = float(value)
        threshold = series.rank(pct=True, ascending=True) <= pct
        return threshold.fillna(False)
    return pd.Series(False, index=frame.index)


def _apply_rules(frame: pd.DataFrame, rules: list[FilterRule]) -> pd.DataFrame:
    """Filter candidate rows using rules whose fields are available."""
    if frame.empty:
        return frame
    mask = pd.Series(True, index=frame.index)
    for rule in rules:
        if rule.field not in frame.columns:
            continue
        mask &= _compare(frame[rule.field], rule.operator, rule.value, frame)
    return frame[mask].copy()


def _add_technical_columns(
    date: pd.Timestamp,
    price_matrix: pd.DataFrame,
    price_frame: pd.DataFrame,
    strategy: StrategySpec,
) -> pd.DataFrame:
    """Create technical columns as of one date without future data."""
    history = price_matrix.loc[:date]
    latest_prices = history.iloc[-1]
    periods = {20, 60}
    for key in ["short_ma", "long_ma"]:
        if key in strategy.params:
            periods.add(int(strategy.params[key]))
    for rule in strategy.filters:
        for value in [rule.field, rule.value]:
            if isinstance(value, str):
                match = re_match_ma_period(value)
                if match:
                    periods.add(match)
    columns = ["symbol", "volume", "industry"]
    if "is_etf" in price_frame.columns:
        columns.append("is_etf")
    latest_volume = (
        price_frame[price_frame["date"] == date][columns]
        .drop_duplicates("symbol")
        .set_index("symbol")
    )
    frame_data: dict[str, Any] = {"symbol": latest_prices.index, "close": latest_prices.values}
    for period in sorted(periods):
        ma_values = history.rolling(period).mean().iloc[-1]
        frame_data[f"ma_{period}"] = ma_values.reindex(latest_prices.index).values
    frame = pd.DataFrame(frame_data)
    frame = frame.join(latest_volume, on="symbol")
    return frame.dropna(subset=["close"])


def re_match_ma_period(value: str) -> int | None:
    """Extract a moving-average period from a column name like ma_20."""
    match = re.fullmatch(r"ma_(\d{1,3})", value)
    return int(match.group(1)) if match else None


def _score_candidates(strategy: StrategySpec, frame: pd.DataFrame) -> pd.Series:
    """Score fallback candidates when strict filters return too few names."""
    score = pd.Series(0.0, index=frame.index)
    if strategy.strategy_type == "high_dividend_low_volatility":
        score += frame.get("dividend_yield", 0).rank(pct=True)
        score += (1 - frame.get("volatility_60d", 0).rank(pct=True)).fillna(0)
        score += frame.get("roe", 0).rank(pct=True)
    elif strategy.strategy_type == "low_valuation_quality":
        score += (1 - frame.get("pe", 0).rank(pct=True)).fillna(0)
        score += (1 - frame.get("pb", 0).rank(pct=True)).fillna(0)
        score += frame.get("roe", 0).rank(pct=True)
    elif strategy.strategy_type == "moving_average_trend":
        score += frame.get("volume", 0).rank(pct=True)
        short_ma = int(strategy.params.get("short_ma", 20))
        long_ma = int(strategy.params.get("long_ma", 60))
        score += (frame.get(f"ma_{short_ma}", 0) > frame.get(f"ma_{long_ma}", 0)).astype(float)
    else:
        numeric_columns = frame.select_dtypes("number")
        if not numeric_columns.empty:
            score += numeric_columns.rank(pct=True).mean(axis=1)
    return score.fillna(0)


def _select_holdings(
    strategy: StrategySpec,
    date: pd.Timestamp,
    frames: BacktestFrameSet,
    price_frame: pd.DataFrame,
) -> list[str]:
    """Select equal-weight holdings for one rebalance date."""
    target_count = strategy.target_holding_count
    if strategy.strategy_type == "etf_dca":
        latest_price_rows = price_frame[price_frame["date"] <= date].sort_values("date")
        if "is_etf" not in latest_price_rows.columns:
            return list(frames.price_matrix.columns)
        etf_symbols = (
            latest_price_rows.groupby("symbol", as_index=False)
            .tail(1)
            .query("is_etf == True")["symbol"]
            .astype(str)
            .to_list()
        )
        etf_symbols = sorted(etf_symbols)
        etf_symbols = etf_symbols or list(frames.price_matrix.columns)
        return etf_symbols[:target_count]

    if strategy.strategy_type == "moving_average_trend":
        candidates = _add_technical_columns(date, frames.price_matrix, price_frame, strategy)
    else:
        candidates = _latest_fundamentals(frames.fundamentals, date)

    if candidates.empty:
        return []

    filtered = _apply_rules(candidates, strategy.filters)
    if len(filtered) < min(target_count, 3):
        filtered = candidates.copy()

    filtered = filtered.assign(_score=_score_candidates(strategy, filtered))
    selected = filtered.sort_values("_score", ascending=False).head(target_count)
    return selected["symbol"].dropna().astype(str).to_list()


def _weights_from_holdings(holdings: list[str]) -> dict[str, float]:
    """Convert holding symbols to equal weights."""
    if not holdings:
        return {}
    weight = 1.0 / len(holdings)
    return {symbol: weight for symbol in holdings}


def _execution_friction(strategy: StrategySpec) -> float:
    """Return transaction cost plus optional slippage for a strategy."""
    slippage_rate = float(strategy.params.get("slippage_rate", 0.0))
    return float(strategy.transaction_cost) + max(slippage_rate, 0.0)


def _portfolio_return(day_returns: pd.Series, weights: dict[str, float]) -> float:
    """Calculate one-day portfolio return from current weights."""
    if not weights:
        return 0.0
    weighted = sum(day_returns.get(symbol, 0.0) * weight for symbol, weight in weights.items())
    return float(weighted)


def _benchmark_curve(return_matrix: pd.DataFrame, initial_capital: float) -> pd.Series:
    """Build an equal-weight demo benchmark curve."""
    benchmark_returns = return_matrix.mean(axis=1).fillna(0.0)
    return initial_capital * (1.0 + benchmark_returns).cumprod()


def _build_result_curves(
    equity_rows: list[dict[str, Any]],
    return_matrix: pd.DataFrame,
    *,
    benchmark_initial_capital: float,
    turnover: float,
    trade_count: int,
) -> tuple[BacktestMetrics, list[dict[str, Any]], list[dict[str, Any]]]:
    """Build metrics, drawdown, and benchmark rows from an equity curve."""
    equity_frame = pd.DataFrame(equity_rows)
    equity_series = pd.Series(
        equity_frame["equity"].values,
        index=pd.to_datetime(equity_frame["date"]),
    )
    return_series = equity_series.pct_change().fillna(0.0)
    drawdown_series = calculate_drawdown_curve(equity_series)
    drawdown_rows = [
        {"date": date.date().isoformat(), "drawdown": float(value)}
        for date, value in drawdown_series.items()
    ]
    benchmark = _benchmark_curve(return_matrix, benchmark_initial_capital)
    benchmark_rows = [
        {"date": date.date().isoformat(), "equity": float(value)}
        for date, value in benchmark.items()
    ]

    win_rate = float((return_series > 0).mean()) if not return_series.empty else 0.0
    metrics = BacktestMetrics(
        total_return=calculate_total_return(equity_series),
        annual_return=calculate_annualized_return(equity_series),
        max_drawdown=calculate_max_drawdown(equity_series),
        volatility=calculate_volatility(return_series),
        sharpe_ratio=calculate_sharpe_ratio(return_series),
        win_rate=win_rate,
        turnover=float(turnover),
        trade_count=trade_count,
    )
    return metrics, drawdown_rows, benchmark_rows


def _portfolio_value(
    shares: dict[str, float],
    prices: pd.Series,
    cash: float,
) -> float:
    """Calculate a cash plus share portfolio value from one price row."""
    market_value = sum(quantity * float(prices.get(symbol, 0.0)) for symbol, quantity in shares.items())
    return cash + market_value


def _weights_from_shares(shares: dict[str, float], prices: pd.Series) -> dict[str, float]:
    """Calculate market-value weights from share quantities."""
    values = {
        symbol: quantity * float(prices.get(symbol, 0.0))
        for symbol, quantity in shares.items()
        if quantity > 0 and float(prices.get(symbol, 0.0)) > 0
    }
    total = sum(values.values())
    if total <= 0:
        return {}
    return {symbol: value / total for symbol, value in values.items()}


def _run_etf_dca_backtest(
    strategy: StrategySpec,
    *,
    dates: pd.DatetimeIndex,
    frames: BacktestFrameSet,
    price_frame: pd.DataFrame,
    initial_capital: float,
    warnings: list[str],
) -> BacktestResult:
    """Run a cash-flow-aware ETF DCA simulation on demo ETF data."""
    contribution = float(strategy.params.get("fixed_investment_amount", 1000.0))
    if contribution <= 0:
        raise ValueError("ETF 定投金额必须大于 0。")

    return_matrix = frames.return_matrix.loc[dates]
    rebalances = set(_rebalance_dates(dates, strategy.rebalance_frequency))
    cash = 0.0 if initial_capital == 1.0 else initial_capital
    invested_capital = cash
    shares: dict[str, float] = {}
    equity_rows: list[dict[str, Any]] = []
    holdings_history: list[dict[str, Any]] = []
    cash_flows: list[dict[str, Any]] = []
    trade_count = 0
    turnover = 0.0
    previous_equity: float | None = None

    warnings.append("ETF 定投模板使用 demo ETF 标的和现金流模拟，不代表真实 ETF 或收益。")
    warnings.append("ETF 定投指标使用投入本金归一化净值，和普通一次性投入回测不可直接等同。")
    friction = _execution_friction(strategy)
    slippage_rate = float(strategy.params.get("slippage_rate", 0.0))
    if slippage_rate > 0:
        warnings.append(f"本次回测加入滑点压力：{slippage_rate:.2%}。")
    if initial_capital == 1.0:
        warnings.append("ETF 定投回测将默认 initial_capital=1.0 视为净值基准，不作为初始现金。")
    elif initial_capital > 0:
        cash_flows.append(
            {
                "date": dates[0].date().isoformat(),
                "type": "initial_capital",
                "amount": float(initial_capital),
            }
        )

    for date in dates:
        prices_today = frames.price_matrix.loc[date]

        if date in rebalances:
            cash += contribution
            invested_capital += contribution
            cash_flows.append(
                {
                    "date": date.date().isoformat(),
                    "type": "contribution",
                    "amount": contribution,
                }
            )
            holdings = _select_holdings(strategy, date, frames, price_frame)
            tradable = [
                symbol
                for symbol in holdings
                if float(prices_today.get(symbol, 0.0)) > 0
            ]
            if tradable:
                invest_budget = cash / (1.0 + friction)
                per_symbol_budget = invest_budget / len(tradable)
                invested_amount = 0.0
                for symbol in tradable:
                    price = float(prices_today[symbol])
                    quantity = per_symbol_budget / price
                    shares[symbol] = shares.get(symbol, 0.0) + quantity
                    invested_amount += quantity * price
                fee = invested_amount * friction
                cash = max(cash - invested_amount - fee, 0.0)
                trade_count += 1
                turnover += 1.0
                weights = _weights_from_shares(shares, prices_today)
                holdings_history.append(
                    {
                        "date": date.date().isoformat(),
                        "holdings": list(weights.keys()),
                        "weights": weights,
                        "cash": float(cash),
                        "contribution": contribution,
                    }
                )
            else:
                warnings.append(f"{date.date().isoformat()} 未选出 ETF 持仓，定投资金暂留现金。")

        value = _portfolio_value(shares, prices_today, cash)
        equity = value / invested_capital if invested_capital > 0 else 1.0
        daily_return = 0.0 if previous_equity is None else equity / previous_equity - 1.0
        previous_equity = equity
        equity_rows.append(
            {
                "date": date.date().isoformat(),
                "equity": float(equity),
                "daily_return": float(daily_return),
                "holding_count": len([quantity for quantity in shares.values() if quantity > 0]),
                "portfolio_value": float(value),
                "invested_capital": float(invested_capital),
                "cash": float(cash),
            }
        )

    metrics, drawdown_rows, benchmark_rows = _build_result_curves(
        equity_rows,
        return_matrix,
        benchmark_initial_capital=1.0,
        turnover=turnover,
        trade_count=trade_count,
    )
    final_prices = frames.price_matrix.loc[dates[-1]]
    final_value = _portfolio_value(shares, final_prices, cash)
    return BacktestResult(
        strategy_name=strategy.strategy_name,
        start_date=dates[0].date().isoformat(),
        end_date=dates[-1].date().isoformat(),
        metrics=metrics,
        equity_curve=equity_rows,
        drawdown_curve=drawdown_rows,
        benchmark_curve=benchmark_rows,
        holdings_history=holdings_history,
        cash_flows=cash_flows,
        invested_capital=float(invested_capital),
        final_portfolio_value=float(final_value),
        warnings=warnings,
        assumptions=[*BACKTEST_ASSUMPTIONS],
    )


def run_backtest(
    strategy: StrategySpec,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
    initial_capital: float = 1.0,
    prices: pd.DataFrame | None = None,
    fundamentals: pd.DataFrame | None = None,
) -> BacktestResult:
    """Run a simple equal-weight backtest for one StrategySpec."""
    if initial_capital <= 0:
        raise ValueError("initial_capital 必须大于 0。")
    if strategy.weighting_method != "equal_weight":
        raise ValueError("MVP 回测引擎目前只支持 equal_weight。")

    price_frame = prices.copy() if prices is not None else load_prices()
    price_frame["date"] = pd.to_datetime(price_frame["date"])
    frames = prepare_backtest_frames(price_frame, fundamentals)

    dates = frames.price_matrix.index
    if start_date:
        dates = dates[dates >= pd.to_datetime(start_date)]
    if end_date:
        dates = dates[dates <= pd.to_datetime(end_date)]
    if len(dates) < 2:
        raise ValueError("回测区间至少需要两个交易日。")

    return_matrix = frames.return_matrix.loc[dates]
    rebalances = set(_rebalance_dates(dates, strategy.rebalance_frequency))
    equity = initial_capital
    current_weights: dict[str, float] = {}
    equity_rows: list[dict[str, Any]] = []
    holdings_history: list[dict[str, Any]] = []
    trade_count = 0
    turnover = 0.0
    warnings = build_backtest_warnings(rule_count=len(strategy.filters), trading_days=len(dates))
    friction = _execution_friction(strategy)
    slippage_rate = float(strategy.params.get("slippage_rate", 0.0))
    if slippage_rate > 0:
        warnings.append(f"本次回测加入滑点压力：{slippage_rate:.2%}。")
    if strategy.strategy_type == "etf_dca":
        return _run_etf_dca_backtest(
            strategy,
            dates=dates,
            frames=frames,
            price_frame=price_frame,
            initial_capital=initial_capital,
            warnings=warnings,
        )

    for date, day_returns in return_matrix.iterrows():
        daily_return = _portfolio_return(day_returns, current_weights)
        equity *= 1.0 + daily_return

        if date in rebalances or not current_weights:
            holdings = _select_holdings(strategy, date, frames, price_frame)
            new_weights = _weights_from_holdings(holdings)
            changed_symbols = set(current_weights) | set(new_weights)
            day_turnover = sum(
                abs(new_weights.get(symbol, 0.0) - current_weights.get(symbol, 0.0))
                for symbol in changed_symbols
            )
            if new_weights:
                cost = equity * day_turnover * friction
                equity = max(equity - cost, 0.000001)
                turnover += day_turnover
                trade_count += int(day_turnover > 0)
                current_weights = new_weights
                holdings_history.append(
                    {
                        "decision_date": date.date().isoformat(),
                        "date": date.date().isoformat(),
                        "holdings": list(current_weights.keys()),
                        "weight": 1.0 / len(current_weights),
                        "execution_timing": (
                            "使用 decision_date 收盘后可见数据生成持仓，"
                            "从下一交易日收益开始生效。"
                        ),
                    }
                )
            elif not current_weights:
                warnings.append(f"{date.date().isoformat()} 未选出持仓，组合暂时保持现金。")

        equity_rows.append(
            {
                "date": date.date().isoformat(),
                "equity": float(equity),
                "daily_return": float(daily_return),
                "holding_count": len(current_weights),
            }
        )

    metrics, drawdown_rows, benchmark_rows = _build_result_curves(
        equity_rows,
        return_matrix,
        benchmark_initial_capital=initial_capital,
        turnover=turnover,
        trade_count=trade_count,
    )

    return BacktestResult(
        strategy_name=strategy.strategy_name,
        start_date=dates[0].date().isoformat(),
        end_date=dates[-1].date().isoformat(),
        metrics=metrics,
        equity_curve=equity_rows,
        drawdown_curve=drawdown_rows,
        benchmark_curve=benchmark_rows,
        holdings_history=holdings_history,
        invested_capital=float(initial_capital),
        final_portfolio_value=float(equity),
        warnings=warnings,
        assumptions=[*BACKTEST_ASSUMPTIONS],
    )
