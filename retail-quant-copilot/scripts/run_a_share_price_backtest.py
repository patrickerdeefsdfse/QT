"""Fetch/store A-share prices and run a price-only research backtest."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.backtesting.external import run_price_only_backtest  # noqa: E402
from src.backtesting.reports import format_percent  # noqa: E402
from src.backtesting.robustness import friction_rows_to_frame, run_friction_stress  # noqa: E402
from src.backtesting.walk_forward import run_walk_forward_validation, walk_forward_rows_to_frame  # noqa: E402
from src.data_layer.providers.akshare_provider import (  # noqa: E402
    AkShareDataProvider,
    AkShareProviderNotConfigured,
)
from src.data_layer.store import MarketDataStore  # noqa: E402
from src.research.experiment import build_experiment_record, save_experiment_record  # noqa: E402
from src.strategy.parser import parse_strategy_text  # noqa: E402


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", nargs="+", required=True, help="A 股代码列表，例如 600519 000001")
    parser.add_argument("--start-date", default="20240101", help="开始日期，格式 YYYYMMDD。")
    parser.add_argument("--end-date", default="20241231", help="结束日期，格式 YYYYMMDD。")
    parser.add_argument("--adjust", default="qfq", choices=["", "qfq", "hfq"], help="复权口径。")
    parser.add_argument("--short-ma", type=int, default=20, help="短均线周期。")
    parser.add_argument("--long-ma", type=int, default=60, help="长均线周期。")
    parser.add_argument("--refresh", action="store_true", help="忽略缓存，重新拉取。")
    parser.add_argument("--stress", action="store_true", help="运行滑点压力测试。")
    parser.add_argument("--walk-forward", action="store_true", help="运行 walk-forward 样本外验证。")
    parser.add_argument("--walk-train-size", type=int, default=120, help="训练窗口交易日数量。")
    parser.add_argument("--walk-test-size", type=int, default=30, help="样本外窗口交易日数量。")
    parser.add_argument("--save-record", action="store_true", help="保存实验记录 JSON。")
    return parser.parse_args()


def main() -> int:
    """Fetch data into the store and run a price-only backtest."""
    args = parse_args()
    provider = AkShareDataProvider()
    store = MarketDataStore()

    try:
        for symbol in args.symbols:
            frame = provider.stock_history(
                symbol,
                start_date=args.start_date,
                end_date=args.end_date,
                adjust=args.adjust,
                refresh=args.refresh,
            )
            inserted = store.upsert_prices(frame)
            print(f"{symbol}: stored {inserted} rows")
    except AkShareProviderNotConfigured as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"拉取或入库失败：{exc}", file=sys.stderr)
        return 1

    prices = store.load_prices(
        symbols=args.symbols,
        start_date=args.start_date,
        end_date=args.end_date,
        source="akshare.stock_zh_a_hist",
        adjust=args.adjust,
    )
    if prices.empty:
        print("没有可回测的价格数据。", file=sys.stderr)
        return 1

    idea = f"{args.short_ma}日均线上穿{args.long_ma}日均线的均线趋势策略"
    strategy = parse_strategy_text(idea, rebalance_frequency="weekly").strategy
    strategy.target_holding_count = min(max(len(args.symbols), 1), 10)
    result = run_price_only_backtest(
        strategy,
        prices,
        start_date=args.start_date,
        end_date=args.end_date,
    )

    print("A-share price-only backtest completed.")
    print(f"strategy: {result.strategy_name}")
    print(f"period: {result.start_date} -> {result.end_date}")
    print(f"total_return: {format_percent(result.metrics.total_return)}")
    print(f"annual_return: {format_percent(result.metrics.annual_return)}")
    print(f"max_drawdown: {format_percent(result.metrics.max_drawdown)}")
    print(f"sharpe_ratio: {result.metrics.sharpe_ratio:.2f}")
    print(f"trade_count: {result.metrics.trade_count}")

    if args.stress:
        stress = run_friction_stress(
            strategy,
            lambda scenario_strategy: run_price_only_backtest(
                scenario_strategy,
                prices,
                start_date=args.start_date,
                end_date=args.end_date,
            ),
        )
        print("Friction stress:")
        print(friction_rows_to_frame(stress.rows).to_string(index=False))

    if args.walk_forward:
        try:
            walk_forward = run_walk_forward_validation(
                strategy,
                lambda variant, split_start, split_end: run_price_only_backtest(
                    variant,
                    prices,
                    start_date=split_start,
                    end_date=split_end,
                ),
                prices["date"],
                train_size=args.walk_train_size,
                test_size=args.walk_test_size,
            )
        except ValueError as exc:
            print(f"Walk-forward skipped: {exc}")
        else:
            print("Walk-forward validation:")
            print(walk_forward_rows_to_frame(walk_forward.rows).to_string(index=False))

    if args.save_record:
        record = build_experiment_record(
            name="a_share_price_backtest",
            strategy_name=result.strategy_name,
            data_source="akshare.stock_zh_a_hist",
            symbols=[symbol.strip().zfill(6) for symbol in args.symbols],
            start_date=result.start_date,
            end_date=result.end_date,
            assumptions=result.assumptions,
            warnings=result.warnings,
            metrics={
                "total_return": result.metrics.total_return,
                "annual_return": result.metrics.annual_return,
                "max_drawdown": result.metrics.max_drawdown,
                "volatility": result.metrics.volatility,
                "sharpe_ratio": result.metrics.sharpe_ratio,
            },
        )
        path = save_experiment_record(record)
        print(f"experiment_record: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
