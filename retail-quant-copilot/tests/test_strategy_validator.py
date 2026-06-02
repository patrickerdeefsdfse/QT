from src.strategy.parser import parse_strategy_text
from src.strategy.validator import validate_strategy_spec


def test_validator_warns_for_daily_rebalance():
    strategy = parse_strategy_text("均线趋势策略，每天调仓").strategy
    result = validate_strategy_spec(strategy)

    assert result.is_valid
    assert any("日度调仓" in warning for warning in result.warnings)


def test_validator_warns_for_concentrated_non_etf_strategy():
    strategy = parse_strategy_text("高股息低波动策略").strategy
    strategy.target_holding_count = 1
    result = validate_strategy_spec(strategy)

    assert result.is_valid
    assert any("持仓数量较少" in warning for warning in result.warnings)
