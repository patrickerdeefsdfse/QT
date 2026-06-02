import pytest

from src.strategy.parser import UnsafeStrategyRequest, classify_strategy_type, parse_strategy_text
from src.strategy.validator import validate_strategy_spec


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("稳健高股息低波动", "high_dividend_low_volatility"),
        ("低估值质量策略", "low_valuation_quality"),
        ("20日均线上穿60日均线", "moving_average_trend"),
        ("每月定投ETF", "etf_dca"),
    ],
)
def test_classify_strategy_type(text, expected):
    strategy_type, matched = classify_strategy_type(text)

    assert strategy_type == expected
    assert matched


def test_parse_strategy_text_returns_valid_strategy_spec():
    result = parse_strategy_text("帮我做一个稳健高股息低波动策略，每月调仓，最多持有6只")

    assert result.strategy.strategy_type == "high_dividend_low_volatility"
    assert result.strategy.rebalance_frequency == "monthly"
    assert result.strategy.target_holding_count == 6
    assert result.validation.is_valid


def test_parse_strategy_text_applies_conservative_risk_profile():
    result = parse_strategy_text("低估值质量策略", risk_profile="保守")

    assert result.strategy.risk_config.max_single_position == pytest.approx(0.08)
    assert result.strategy.risk_config.allow_leverage is False


def test_parse_strategy_text_rejects_unsafe_request():
    with pytest.raises(UnsafeStrategyRequest):
        parse_strategy_text("推荐一只明天必涨股票")


def test_validate_strategy_warns_for_daily_rebalance():
    result = parse_strategy_text("均线趋势策略，每天调仓")
    validation = validate_strategy_spec(result.strategy)

    assert validation.is_valid
    assert any("日度调仓" in warning for warning in validation.warnings)


def test_parse_strategy_text_extracts_custom_ma_params():
    result = parse_strategy_text("5日均线上穿20日均线的均线趋势策略")

    assert result.strategy.params["short_ma"] == 5
    assert result.strategy.params["long_ma"] == 20
    assert result.strategy.filters[0].field == "ma_5"
    assert result.strategy.filters[0].value == "ma_20"


def test_parse_strategy_text_extracts_etf_dca_amount():
    result = parse_strategy_text("每月定投1000元ETF")

    assert result.strategy.strategy_type == "etf_dca"
    assert result.strategy.params["fixed_investment_amount"] == 1000
    assert result.strategy.params["frequency"] == "monthly"
