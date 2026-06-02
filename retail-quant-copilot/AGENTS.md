# AGENTS.md — Retail Quant Copilot Agent Instructions

## Project Identity

Retail Quant Copilot is an AI-powered retail investment research, strategy structuring, backtesting, risk diagnostics, paper trading, and review assistant.

It is NOT a stock recommendation app, NOT an auto-trading app, and NOT a profit-guarantee system.

## Non-Negotiable Safety Rules

- Never recommend buying or selling a specific security.
- Never promise returns.
- Never predict short-term price movements as facts.
- Never provide insider information.
- Never implement live brokerage trading in MVP.
- Never create code that places real orders.
- Never present backtest results as future returns.
- Always include risk disclaimers in investment-related UI/report outputs.
- Treat A-share 5000+ coverage as a research universe, not as permission to trade automatically.
- Keep execution-adjacent workflows limited to paper trading and manually reviewed plans.

## Engineering Rules

- Keep MVP local and runnable.
- Use demo data first.
- External data adapters must be read-only, cached, and covered by field/quality checks.
- LLM is optional; local fallback must work.
- Backtest metrics must be computed by deterministic code, not by LLM.
- Backtest signals based on close data must take effect no earlier than the next trading day.
- Add tests for safety guard, strategy parser, metrics, and risk rules.
- Keep modules small and readable.
- Use pathlib, not hard-coded absolute paths.
- Never commit API keys or secrets.

## Development Order

1. Project skeleton.
2. Demo data generator.
3. Data loaders.
4. Safety guard.
5. Education agent.
6. Strategy schema/templates/parser.
7. Backtest metrics.
8. Backtest engine.
9. Risk diagnostics.
10. Paper trading.
11. Review reports.
12. Optional LLM integration.

## Definition of Done

A task is not done until:

- App starts with `streamlit run app.py`.
- Tests pass with `pytest`.
- Static checks pass with `ruff check .` when dev dependencies are installed.
- Investment-related pages show risk notice.
- No real brokerage or live order path exists.
- README is updated when behavior changes.
