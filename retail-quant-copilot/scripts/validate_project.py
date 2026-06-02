"""Validate v0.4 MVP project structure and safety boundaries."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]

REQUIRED_PATHS = [
    "AGENTS.md",
    "README.md",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-data.txt",
    "pyproject.toml",
    ".env.example",
    ".gitignore",
    "app.py",
    ".agents/skills/retail-quant-copilot/SKILL.md",
    "config/settings.py",
    "config/prompts.py",
    "config/constants.py",
    "data/sample_prices.csv",
    "data/sample_fundamentals.csv",
    "data/sample_news.csv",
    "data/sample_trades.csv",
    "scripts/generate_sample_data.py",
    "scripts/fetch_a_share_data.py",
    "scripts/run_a_share_company_research.py",
    "scripts/run_a_share_price_backtest.py",
    "src/llm/client.py",
    "src/llm/local_fallback.py",
    "src/llm/safety_guard.py",
    "src/agents/router_agent.py",
    "src/strategy/schema.py",
    "src/data_layer/cache.py",
    "src/data_layer/quality.py",
    "src/data_layer/store.py",
    "src/data_layer/universe.py",
    "src/data_layer/providers/registry.py",
    "src/data_layer/providers/akshare_provider.py",
    "src/backtesting/comparison.py",
    "src/backtesting/external.py",
    "src/backtesting/robustness.py",
    "src/backtesting/sensitivity.py",
    "src/backtesting/walk_forward.py",
    "src/backtesting/engine.py",
    "src/backtesting/assumptions.py",
    "src/execution/policy.py",
    "src/execution/manual_plan.py",
    "src/research/company_analysis.py",
    "src/research/experiment.py",
    "src/risk/diagnostics.py",
    "src/portfolio/paper_trading.py",
    "src/review/weekly_report.py",
    "docs/open_source_references.md",
    "docs/roadmap.md",
]

FORBIDDEN_PATTERNS = [
    "broker.submit_order",
    "place_order(",
    "live_order",
    "real_broker",
]


def validate_demo_data_contract() -> list[str]:
    """Validate the v0.4 demo data contract."""
    errors: list[str] = []
    prices = pd.read_csv(PROJECT_ROOT / "data" / "sample_prices.csv")
    fundamentals = pd.read_csv(PROJECT_ROOT / "data" / "sample_fundamentals.csv")
    news = pd.read_csv(PROJECT_ROOT / "data" / "sample_news.csv")
    trades = pd.read_csv(PROJECT_ROOT / "data" / "sample_trades.csv")

    required_price_columns = {
        "date",
        "symbol",
        "close",
        "open",
        "high",
        "low",
        "volume",
        "industry",
        "is_etf",
    }
    required_fundamental_columns = {
        "available_date",
        "period_end",
        "symbol",
        "pe",
        "pb",
        "roe",
        "dividend_yield",
        "net_profit_positive_years",
        "operating_cashflow_positive",
        "asset_liability_ratio",
        "volatility_60d",
        "industry",
    }
    if not required_price_columns.issubset(prices.columns):
        errors.append("sample_prices.csv is missing v0.4 columns.")
    if not required_fundamental_columns.issubset(fundamentals.columns):
        errors.append("sample_fundamentals.csv is missing v0.4 columns.")
    if "is_demo" not in news.columns:
        errors.append("sample_news.csv must include is_demo.")
    if "is_paper" not in trades.columns:
        errors.append("sample_trades.csv must include is_paper.")

    if prices.loc[~prices["is_etf"].astype(bool), "symbol"].nunique() < 8:
        errors.append("sample_prices.csv must include at least 8 demo stocks.")
    if prices.loc[prices["is_etf"].astype(bool), "symbol"].nunique() < 3:
        errors.append("sample_prices.csv must include at least 3 demo ETFs.")
    if (prices[["open", "high", "low", "close"]] <= 0).any().any():
        errors.append("sample_prices.csv contains non-positive OHLC prices.")

    available = pd.to_datetime(fundamentals["available_date"], errors="coerce")
    period_end = pd.to_datetime(fundamentals["period_end"], errors="coerce")
    if available.isna().any() or period_end.isna().any() or (available < period_end).any():
        errors.append("fundamental available_date must be parseable and >= period_end.")
    return errors


def main() -> int:
    """Run structural checks and simple forbidden-pattern checks."""
    missing = [path for path in REQUIRED_PATHS if not (PROJECT_ROOT / path).exists()]
    if missing:
        print("Missing required paths:")
        for path in missing:
            print(f"- {path}")
        return 1

    data_errors = validate_demo_data_contract()
    if data_errors:
        print("Demo data contract errors:")
        for error in data_errors:
            print(f"- {error}")
        return 1

    violations: list[str] = []
    for path in PROJECT_ROOT.rglob("*.py"):
        if ".venv" in path.parts:
            continue
        if path.name == "validate_project.py":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in FORBIDDEN_PATTERNS:
            if pattern in text:
                violations.append(f"{path.relative_to(PROJECT_ROOT)} contains {pattern}")

    if violations:
        print("Forbidden patterns found:")
        for violation in violations:
            print(f"- {violation}")
        return 1

    print("Project validation passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
