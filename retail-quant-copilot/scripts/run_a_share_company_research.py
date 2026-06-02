"""Generate a structured A-share company research report from public data."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.data_layer.providers.akshare_provider import (  # noqa: E402
    AkShareProviderNotConfigured,
)
from src.research.company_analysis import build_company_research  # noqa: E402


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("symbol", help="A 股代码，例如 600519 或 000001。")
    parser.add_argument("--history-days", type=int, default=365, help="历史表现天数。")
    parser.add_argument("--refresh", action="store_true", help="忽略缓存重新拉取。")
    parser.add_argument("--out-dir", default="data/external/reports", help="报告输出目录。")
    return parser.parse_args()


def main() -> int:
    """Run company research and write Markdown/JSON outputs."""
    args = parse_args()
    try:
        result = build_company_research(
            args.symbol,
            refresh=args.refresh,
            history_days=args.history_days,
        )
    except AkShareProviderNotConfigured as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"公司研究生成失败：{exc}", file=sys.stderr)
        return 1

    out_dir = PROJECT_ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"a_share_company_research_{result.symbol}.json"
    markdown_path = out_dir / f"a_share_company_research_{result.symbol}.md"
    payload = (
        result.model_dump_json(indent=2)
        if hasattr(result, "model_dump_json")
        else result.json(indent=2)
    )
    json_path.write_text(payload, encoding="utf-8")
    markdown_path.write_text(result.report_markdown, encoding="utf-8")

    print(f"company: {result.name or result.symbol} ({result.symbol})")
    print(f"industry: {result.industry or 'N/A'}")
    print(f"data_completeness: {result.scorecard.get('data_completeness_score', 'N/A')}")
    print(f"financial_quality: {result.scorecard.get('financial_quality_score', 'N/A')}")
    print(f"valuation_temperature: {result.scorecard.get('valuation_temperature', 'N/A')}")
    print(f"json_report: {json_path}")
    print(f"markdown_report: {markdown_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
