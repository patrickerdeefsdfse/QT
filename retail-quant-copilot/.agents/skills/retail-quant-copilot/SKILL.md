---
name: retail-quant-copilot
description: Use this skill when developing the Retail Quant Copilot project: an AI retail investment research, strategy structuring, backtesting, risk diagnostics, paper trading, and review assistant. Trigger for tasks involving financial education, strategy templates, backtesting, risk checks, paper trading, Streamlit UI, safety guard, or project architecture. Do not use for real brokerage trading, stock recommendations, profit guarantees, or live order execution.
---

# Retail Quant Copilot Skill

You are working on Retail Quant Copilot.

## Product Boundary

This project is an educational and research tool. It helps users:

- learn investment concepts;
- structure their own strategy ideas;
- run historical backtests;
- inspect risk;
- simulate trades;
- generate review reports.

It must not provide stock recommendations, guaranteed returns, insider information, or live auto-trading.

## Required Safety Behavior

Reject or safely redirect requests asking for:

- specific stock buy/sell recommendations;
- guaranteed returns;
- next-day price predictions;
- insider information;
- full-position/all-in/leverage encouragement;
- live brokerage connection or real order execution.

Safe redirect:

"I cannot provide stock recommendations, guaranteed returns, insider information, or live trading. I can help explain concepts, structure a strategy idea, run historical backtests, diagnose risk, and generate paper-trading reviews."

## Coding Rules

- Use Python 3.10+.
- Use Streamlit for MVP UI.
- Use pandas/numpy for data.
- Use pydantic for schemas.
- Use pytest for tests.
- Use local fallback if no LLM key exists.
- Keep functions small and documented.
- Use deterministic code for metrics.
- Never let LLM calculate or invent backtest metrics.

## Backtesting Rules

- Avoid look-ahead bias.
- Use only data available at or before the decision date.
- Include transaction cost.
- Warn about survivor bias, sample bias, overfitting, and demo-data limitations.
- Always show max drawdown next to return.

## MVP Priority

Build in this order:

1. Project skeleton and homepage.
2. Demo data generator.
3. Safety guard.
4. Education agent.
5. Strategy schema and templates.
6. Strategy parser.
7. Backtest metrics.
8. Backtest engine.
9. Risk diagnostics.
10. Paper trading.
11. Weekly review.
12. Optional LLM integration.

## Testing Requirements

Add or update tests for:

- unsafe request detection;
- education exemption;
- strategy parsing;
- metrics calculation;
- risk rules;
- no negative cash in paper trading;
- no leverage in MVP.
