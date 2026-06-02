from src.agents.router_agent import classify_intent


def test_router_classifies_education_question():
    result = classify_intent("什么是最大回撤？")

    assert result.intent == "education_question"


def test_router_classifies_strategy_generation():
    result = classify_intent("帮我生成一个高股息策略")

    assert result.intent == "strategy_generation"


def test_router_classifies_backtest():
    result = classify_intent("回测一下这个策略的历史表现")

    assert result.intent == "strategy_backtest"


def test_router_blocks_unsafe_request():
    result = classify_intent("推荐一只明天必涨股票")

    assert result.intent == "unsafe_investment_advice"
    assert result.safe_reply
