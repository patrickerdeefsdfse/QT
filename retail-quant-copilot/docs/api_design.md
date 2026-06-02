# API Design

第一轮暂无 Web API。核心 Python 接口包括：

- `check_user_input(text)`
- `check_model_output(text)`
- `sanitize_investment_output(text)`
- `answer_education_question(question)`
- `load_prices()`
- `load_fundamentals()`
- `load_news()`
- `load_trades()`
- `get_data_provider(name="demo")`
- `list_provider_status()`
- `AkShareDataProvider.stock_spot(refresh=False)`
- `AkShareDataProvider.stock_history(symbol, start_date, end_date, adjust="qfq")`
- `AkShareDataProvider.stock_individual_info(symbol)`
- `AkShareDataProvider.stock_financial_indicators(symbol)`
- `AkShareDataProvider.stock_news(symbol)`
- `AkShareDataProvider.stock_announcements(symbol)`
- `AkShareDataProvider.industry_peers(industry_name)`
- `normalize_akshare_spot(raw)`
- `normalize_akshare_history(raw, symbol, adjust)`
- `validate_price_frame(frame)`
- `summarize_frame(frame)`
- `MarketDataStore.upsert_prices(frame)`
- `MarketDataStore.load_prices(symbols=None, start_date=None, end_date=None)`
- `MarketDataStore.list_symbols()`
- `get_universe_profile(name)`
- `list_universe_profiles()`
- `parse_strategy_text(text)`
- `classify_strategy_type(text)`
- `validate_strategy_spec(strategy)`
- `StrategySpec.params` carries strategy-specific values such as moving-average windows and ETF DCA amount.
- `run_backtest(strategy, start_date, end_date)`
- `BacktestResult.cash_flows` records ETF DCA contributions when applicable.
- `BacktestResult.invested_capital` and `BacktestResult.final_portfolio_value` summarize cash-flow simulations.
- `run_price_only_backtest(strategy, prices, start_date, end_date)` runs moving-average style strategies on external price data.
- `to_backtest_price_frame(frame)` adapts normalized external OHLCV into the internal backtest contract.
- `run_friction_stress(strategy, runner, slippage_rates=None)` repeats a backtest under multiple slippage assumptions.
- `friction_rows_to_frame(rows)`
- `run_walk_forward_validation(strategy, runner, available_dates, train_size, test_size)` selects parameter variants on rolling training windows and reports out-of-sample windows.
- `walk_forward_rows_to_frame(rows)`
- `build_experiment_record(...)`
- `save_experiment_record(record)`
- `build_company_research(symbol, provider=None, refresh=False, history_days=365)`
- `format_company_research_markdown(result)`
- `compare_strategies(strategies, start_date, end_date)`
- `run_parameter_sensitivity(strategy, start_date, end_date)`
- `explain_backtest_result(strategy, result)`
- `diagnose_strategy_risk(strategy, result)`
- `validate_execution_mode(mode)`
- `is_live_trading_allowed()`
- `build_manual_review_plan(strategy, backtest=None, diagnostics=None)`
- `manual_plan_to_markdown(plan)`
- `add_paper_trade(initial_cash, trades, trade)`
- `build_portfolio_snapshot(initial_cash, trades, latest_prices)`
- `generate_weekly_review_report(strategy, snapshot, trades, backtest, diagnostics)`
- `classify_intent(text)`
- `generate_response(text)`
- `answer_with_local_fallback(text)`
- `DemoDataProvider`

数据接入约束：

- `demo` 是当前默认 provider。
- `akshare` 是可选只读 A 股研究 provider，依赖 `requirements-data.txt`，拉取结果必须缓存并做基础质量检查。
- `tushare`、`openbb` 是计划中的研究数据适配器，未通过字段契约、授权声明和质量测试前默认拒绝。
- `a_share_research_universe` 表示未来 A 股 5000+ 标的研究目标，不表示自动实盘交易能力。

执行约束：

- `paper_trading` 和 `manual_review_plan` 是允许的执行形态。
- 自动实盘下单、券商连接和绕过人工确认的执行模式必须拒绝。
