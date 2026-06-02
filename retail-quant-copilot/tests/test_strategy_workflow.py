import pytest

from src.strategy.parser import UnsafeStrategyRequest
from src.workflow.strategy_workflow import build_strategy_workflow


def test_strategy_workflow_builds_full_manual_review_chain():
    workflow = build_strategy_workflow(
        "20日均线上穿60日均线的趋势策略，每周检查一次，单只仓位不超过10%",
        risk_profile="保守",
        max_single_position=0.08,
        start_date="2023-04-01",
        end_date="2024-12-31",
    )

    assert workflow.strategy.strategy_type == "moving_average_trend"
    assert workflow.backtest.equity_curve
    assert workflow.diagnostics
    assert workflow.manual_plan.items
    assert workflow.readiness_score >= 0
    assert "自动实盘下单" in workflow.manual_plan.blocked_actions
    assert len(workflow.steps) == 5
    assert workflow.to_payload()["strategy"]["strategy_type"] == "moving_average_trend"


def test_strategy_workflow_blocks_unsafe_requests():
    with pytest.raises(UnsafeStrategyRequest):
        build_strategy_workflow("推荐一只明天必涨股票，满仓买入")

