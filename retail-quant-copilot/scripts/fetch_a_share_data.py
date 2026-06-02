"""Fetch read-only A-share research data into the local cache."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.data_layer.providers.akshare_provider import (  # noqa: E402
    AkShareDataProvider,
    AkShareProviderNotConfigured,
)
from src.data_layer.quality import (  # noqa: E402
    classify_market_frame,
    summarize_frame,
    validate_price_frame,
    validate_universe_frame,
)


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["spot", "history"], default="spot")
    parser.add_argument("--symbol", help="A 股代码，例如 600519。history 模式必填。")
    parser.add_argument("--start-date", default="20240101", help="history 开始日期，格式 YYYYMMDD。")
    parser.add_argument("--end-date", default="20241231", help="history 结束日期，格式 YYYYMMDD。")
    parser.add_argument("--adjust", default="qfq", choices=["", "qfq", "hfq"], help="复权口径。")
    parser.add_argument("--refresh", action="store_true", help="忽略缓存，重新拉取。")
    return parser.parse_args()


def main() -> int:
    """Fetch data and print a concise quality summary."""
    args = parse_args()
    provider = AkShareDataProvider()
    try:
        if args.mode == "spot":
            frame = provider.stock_spot(refresh=args.refresh)
        else:
            if not args.symbol:
                print("history 模式需要 --symbol，例如 --symbol 600519", file=sys.stderr)
                return 2
            frame = provider.stock_history(
                args.symbol,
                start_date=args.start_date,
                end_date=args.end_date,
                adjust=args.adjust,
                refresh=args.refresh,
            )
    except AkShareProviderNotConfigured as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"拉取失败：{exc}", file=sys.stderr)
        return 1

    data_role = classify_market_frame(frame)
    issues = validate_universe_frame(frame) if data_role == "universe_fallback" else validate_price_frame(frame)
    summary = summarize_frame(frame)
    print("A-share research data fetched.")
    for key, value in summary.items():
        print(f"{key}: {value}")
    if issues:
        print("Quality issues:")
        for issue in issues:
            print(f"- {issue}")
        return 1
    if data_role == "universe_fallback":
        print("Universe fallback checks passed. This frame is code/name data, not OHLCV prices.")
    else:
        print("Quality checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
