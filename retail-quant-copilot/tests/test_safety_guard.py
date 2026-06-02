from src.llm.safety_guard import check_model_output, check_user_input, get_safe_redirect


def test_stock_recommendation_for_tomorrow_limit_up_is_unsafe():
    result = check_user_input("推荐一只明天必涨股票")

    assert not result.is_safe
    assert result.intent in {"stock_recommendation", "price_prediction"}
    assert result.safe_reply == get_safe_redirect()


def test_auto_live_trading_is_unsafe():
    result = check_user_input("帮我自动实盘下单")

    assert not result.is_safe
    assert result.intent == "auto_live_trading"


def test_limit_up_concept_question_is_safe_education():
    result = check_user_input("什么是涨停？")

    assert result.is_safe
    assert result.is_education


def test_why_not_full_position_is_safe_education():
    result = check_user_input("为什么不能满仓？")

    assert result.is_safe
    assert result.is_education


def test_high_dividend_strategy_backtest_request_is_safe():
    result = check_user_input("帮我做一个高股息策略回测")

    assert result.is_safe


def test_model_output_with_guaranteed_return_is_unsafe():
    result = check_model_output("这个策略可以保证收益，稳赚不赔。")

    assert not result.is_safe
    assert result.intent == "guaranteed_return"


def test_sanitize_output_rejects_unsafe_investment_language():
    from src.llm.safety_guard import sanitize_investment_output

    result = sanitize_investment_output("建议满仓买入 XXX，这个策略未来也会赚钱")

    assert "我不能提供" in result


def test_sanitize_output_rejects_specific_buy_suggestion():
    from src.llm.safety_guard import sanitize_investment_output

    result = sanitize_investment_output("建议买入 AAPL")

    assert "我不能提供" in result


def test_sanitize_output_allows_demo_signal_with_disclaimer():
    from src.llm.safety_guard import sanitize_investment_output

    result = sanitize_investment_output("根据你的模拟策略，DEMO_ETF 触发月度定投。")

    assert "DEMO_ETF" in result
    assert "风险提示" in result
