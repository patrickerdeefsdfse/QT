import pandas as pd

from src.agents.investment_copilot_agent import (
    _build_threshold_robustness,
    _parse_backtest_window,
    build_agent_plan,
    extract_a_share_symbol,
)
from src.agents.router_agent import classify_intent
from src.backtesting.threshold_strategy import (
    PriceThresholdSpec,
    parse_price_threshold_strategy,
    run_price_threshold_backtest,
)
from src.research.symbol_resolver import resolve_a_share_mention
from src.sharing.report_share import (
    build_copilot_share_html,
    build_copilot_share_markdown,
    build_copilot_share_text,
)


def test_resolve_a_share_mention_uses_alias():
    resolved = resolve_a_share_mention("帮我分析麦格米特")

    assert resolved is not None
    assert resolved.symbol == "002851"


def test_extract_symbol_accepts_company_name():
    assert extract_a_share_symbol("麦格米特低于30买入") == "002851"


def test_threshold_strategy_parser_extracts_buy_and_sell():
    spec = parse_price_threshold_strategy("低于 30 买入，高于 40 卖出")

    assert spec is not None
    assert spec.buy_below == 30
    assert spec.sell_above == 40


def test_threshold_strategy_parser_extracts_buy_range():
    spec = parse_price_threshold_strategy("麦格米特高于20低于30就买入，高于40卖出")

    assert spec is not None
    assert spec.buy_above == 20
    assert spec.buy_below == 30
    assert spec.sell_above == 40


def test_threshold_strategy_parser_extracts_between_range():
    spec = parse_price_threshold_strategy("20到30之间可以买，超过40止盈")

    assert spec is not None
    assert spec.buy_above == 20
    assert spec.buy_below == 30
    assert spec.sell_above == 40


def test_threshold_backtest_runs_on_price_frame():
    prices = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=5, freq="D"),
            "close": [35, 29, 31, 41, 39],
        }
    )
    spec = parse_price_threshold_strategy("低于30买入，高于40卖出")

    result = run_price_threshold_backtest(prices, symbol="002851", spec=spec)

    assert result.trade_count == 2
    assert result.total_return > 0
    assert result.benchmark_return > 0
    assert result.data_rows == 5
    assert result.data_quality["quality_score"] < 80
    assert result.data_quality["start_date"] == "2024-01-01"
    assert "样本" in "；".join(result.data_quality["notes"])


def test_threshold_backtest_respects_date_window():
    prices = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=6, freq="D"),
            "close": [35, 34, 29, 31, 41, 39],
        }
    )
    spec = parse_price_threshold_strategy("低于30买入，高于40卖出")

    result = run_price_threshold_backtest(
        prices,
        symbol="002851",
        spec=spec,
        start_date="2024-01-03",
        end_date="2024-01-05",
    )

    assert result.start_date == "2024-01-03"
    assert result.end_date == "2024-01-05"
    assert result.data_rows == 3
    assert result.data_quality["requested_start_date"] == "2024-01-03"
    assert result.data_quality["requested_end_date"] == "2024-01-05"


def test_threshold_backtest_reports_data_quality_and_dedupes_sources():
    dates = pd.bdate_range("2024-01-01", periods=260)
    prices = pd.DataFrame(
        {
            "date": dates,
            "close": [10 + index * 0.03 for index in range(len(dates))],
            "source": "akshare.stock_zh_a_hist",
            "adjust": "qfq",
            "is_real_data": True,
        }
    )
    duplicate = pd.DataFrame(
        {
            "date": [dates[0]],
            "close": [999.0],
            "source": ["user_supplied"],
            "adjust": [""],
            "is_real_data": [False],
        }
    )
    spec = parse_price_threshold_strategy("低于12买入，高于16卖出")

    result = run_price_threshold_backtest(
        pd.concat([duplicate, prices], ignore_index=True),
        symbol="002851",
        spec=spec,
    )

    assert result.data_quality["raw_rows"] == 261
    assert result.data_quality["deduped_rows"] == 260
    assert result.data_quality["duplicate_rows"] == 1
    assert result.data_quality["real_data_ratio"] == 1.0
    assert result.data_quality["sources"] == ["akshare.stock_zh_a_hist"]
    assert result.data_quality["adjusts"] == ["qfq"]
    assert result.equity_curve[0]["close"] == 10.0
    assert result.assumptions


def test_threshold_backtest_blocks_limit_up_buy_signal():
    prices = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=4, freq="D"),
            "close": [10.0, 11.05, 11.4, 13.2],
            "volume": [100, 100, 100, 100],
            "amount": [1000, 1105, 1140, 1320],
        }
    )
    spec = PriceThresholdSpec(buy_above=11.0, sell_above=13.0)

    result = run_price_threshold_backtest(prices, symbol="600519", spec=spec)

    assert result.rejected_signals[0]["side"] == "buy"
    assert "涨停" in result.rejected_signals[0]["reason"]
    assert result.trades[0]["date"] == "2024-01-03"
    assert result.execution_quality["rejected_signals"] == 1
    assert result.execution_quality["execution_rate"] < 1


def test_threshold_backtest_blocks_suspended_sell_signal():
    prices = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=3, freq="D"),
            "close": [10.0, 13.0, 13.5],
            "volume": [100, 0, 100],
            "amount": [1000, 0, 1350],
        }
    )
    spec = PriceThresholdSpec(buy_below=11.0, sell_above=12.0)

    result = run_price_threshold_backtest(prices, symbol="600519", spec=spec)

    assert result.rejected_signals[0]["side"] == "sell"
    assert "停牌" in result.rejected_signals[0]["reason"]
    assert result.trades[-1]["date"] == "2024-01-03"
    assert result.execution_quality["suspended_days"] == 1


def test_parse_backtest_window_from_natural_language_years():
    prices = pd.DataFrame(
        {
            "date": pd.bdate_range("2020-01-01", "2025-12-31"),
            "close": 10.0,
        }
    )

    window = _parse_backtest_window("麦格米特 2021 到 2023 低于30买入，高于40卖出", prices)

    assert window["requested_start_date"] == "2021-01-01"
    assert window["requested_end_date"] == "2023-12-31"
    assert window["source"] == "user_text"


def test_threshold_robustness_builds_sensitivity_and_sample_split():
    prices = pd.DataFrame(
        {
            "date": pd.bdate_range("2024-01-01", periods=320),
            "close": [10 + index * 0.03 for index in range(320)],
            "volume": 100,
            "amount": 1000,
        }
    )
    spec = PriceThresholdSpec(buy_below=12.0, sell_above=15.0)

    robustness = _build_threshold_robustness(
        prices,
        symbol="002851",
        spec=spec,
        start_date=None,
        end_date=None,
    )

    assert robustness["robustness_score"] >= 0
    assert robustness["sensitivity"]["summary"]["scenario_count"] >= 3
    assert robustness["sensitivity"]["rows"]
    assert robustness["sample_split"]["available"] is True


def test_agent_plan_routes_threshold_backtest():
    route = classify_intent("麦格米特低于30买入，高于40卖出，帮我回测")

    plan = build_agent_plan("麦格米特低于30买入，高于40卖出，帮我回测", route)

    assert plan.target == "threshold_backtest"
    assert plan.symbol == "002851"


def test_agent_plan_asks_clarification_for_vague_strategy():
    route = classify_intent("帮我做个策略")

    plan = build_agent_plan("帮我做个策略", route)

    assert plan.target == "clarification"


def test_share_markdown_accepts_result_like_object():
    class Result:
        user_input = "测试问题"
        answer = "测试回答"
        provider = "local"
        warnings = []
        payload = {
            "strategy_interpretation": {"标的": "002851", "买入规则": "低于 30"},
            "beginner_result": {"一句话结论": "历史模拟可继续复核", "下一步复核": ["检查回撤"]},
        }

        def plan_rows(self):
            return [{"项目": "目标", "结果": "knowledge_rag"}]

        def step_rows(self):
            return [{"name": "安全检查", "status": "通过", "detail": "ok"}]

        def evidence_rows(self):
            return [{"title": "证据", "source": "local"}]

    markdown = build_copilot_share_markdown(Result())

    assert "# 天元报告" in markdown
    assert "测试回答" in markdown
    assert "我理解的策略" in markdown
    assert "历史模拟可继续复核" in markdown


def test_share_text_accepts_result_like_object():
    class Result:
        user_input = "测试问题"
        answer = "测试回答"
        provider = "local"
        warnings = ["只做历史模拟"]
        payload = {
            "strategy_interpretation": {"标的": "002851", "卖出规则": "高于 40"},
            "beginner_result": {"风险等级": "中高风险", "下一步复核": ["做参数敏感性"]},
        }

        def plan_rows(self):
            return [{"项目": "目标", "结果": "knowledge_rag"}]

        def step_rows(self):
            return [{"name": "安全检查", "status": "通过", "detail": "ok"}]

        def evidence_rows(self):
            return [{"title": "证据", "source": "local"}]

    text = build_copilot_share_text(Result())

    assert "天元报告" in text
    assert "【核心回答】" in text
    assert "【结构化摘要】" in text
    assert "中高风险" in text
    assert "只做历史模拟" in text


def test_share_html_accepts_result_like_object():
    class Result:
        user_input = "测试问题"
        answer = "测试回答"
        provider = "local"
        warnings = []
        payload = {
            "quality_gate": {"score": 92, "status": "通过", "findings": []},
            "beginner_result": {"一句话结论": "可以继续复核"},
        }

        def plan_rows(self):
            return [{"项目": "目标", "结果": "knowledge_rag"}]

        def step_rows(self):
            return [{"name": "质量复核", "status": "通过", "detail": "ok"}]

        def evidence_rows(self):
            return [{"title": "证据", "source": "local"}]

    html = build_copilot_share_html(Result())

    assert "<html" in html
    assert "天元报告" in html
    assert "Agent 质量复核" in html
