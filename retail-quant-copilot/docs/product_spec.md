# Product Spec

本文件保留给后续版本沉淀产品规格。当前实现以仓库根目录外的项目说明书为准。

已实现到策略结构化阶段：用户可以用自然语言描述高股息低波动、低估值质量、均线趋势和 ETF 定投策略，系统会生成本地 `StrategySpec`，并展示风险边界提醒。

已实现简单回测阶段：系统可以用本地 demo 价格和基本面数据运行等权策略回测，输出净值曲线、demo 等权基准、总收益、年化收益、最大回撤、波动率和夏普比率。

已实现风控诊断阶段：系统可以基于策略配置、回测结果和最新持仓检查集中度、回撤偏好、调仓频率、回测周期和过拟合相关风险。

已实现模拟盘阶段：系统可以在本地会话中记录模拟买入和卖出，计算现金、持仓、市值和总资产，并拒绝负现金和超持仓卖出。

已实现复盘报告阶段：系统可以汇总策略、模拟盘、回测和风险诊断，生成本地 Markdown 周复盘报告。

已补齐本地 Agent 架构层：Router Agent、Strategy/Backtest/Risk/Review wrapper、Research demo helper、LLM local fallback、market/fundamental/news 数据访问子模块和 utils 已就位。当前仍不调用外部 LLM 或真实金融 API。

v0.4 对齐项已补齐：项目根目录包含 `AGENTS.md`、`pyproject.toml` 和项目专属 skill；数据层包含 provider 接口和 demo provider；回测结果包含 `drawdown_curve`、`warnings`、`assumptions`；基本面使用 `available_date` 防未来函数；Safety Guard 同时检查输入和输出。

优化补充：策略 parser 已支持将均线周期和 ETF 定投金额写入 `StrategySpec.params`，例如 `5日均线上穿20日均线` 会生成 `{"short_ma": 5, "long_ma": 20}`，`每月定投1000元ETF` 会生成 `{"fixed_investment_amount": 1000, "frequency": "monthly"}`。回测引擎会按动态均线参数计算对应均线列。

新增本地多策略对比：用户可以输入多条策略想法，系统用统一 demo 区间逐一回测，输出指标对比表、多策略净值曲线和 warnings。该能力仍然只用于研究和模拟，不产生任何实盘建议。

新增本地参数敏感性分析：系统可围绕单一策略生成保守参数网格，批量运行 demo 回测，输出参数结果表、收益/回撤散点图、排序第一参数组合净值曲线和 warnings，用于辅助识别过拟合风险。

新增回测时序约束：普通股票策略在 `decision_date` 收盘后使用当时可见数据生成持仓，从下一交易日收益开始生效，避免同日信号吃同日收益。基本面仍使用 `available_date <= decision_date`，技术指标只使用 `decision_date` 及以前的价格历史。

新增 ETF 定投现金流语义：ETF 定投模板不再只是普通等权代理，而是按 `StrategySpec.params.fixed_investment_amount` 生成定期投入，记录 `cash_flows`、`invested_capital`、`final_portfolio_value`，并使用投入本金归一化净值展示表现。该结果仍只基于 demo ETF，不代表真实 ETF。

新增研究宇宙与数据源边界：当前启用 `demo_stock_universe` 和 `demo_etf_universe`；`a_share_research_universe` 是未来 A 股 5000+ 标的研究目标。`demo` provider 当前可用，AkShare/Tushare/OpenBB provider 仅登记为计划中，未完成授权、字段契约、缓存、更新时间和质量测试前默认拒绝。

新增执行边界：系统只允许 `paper_trading` 和 `manual_review_plan` 两类执行形态；自动实盘下单、真实券商连接、绕过人工确认的执行模式必须拒绝。

落地化补充：AkShare provider 已作为可选只读适配器接入。安装 `requirements-data.txt` 后，用户可以通过 `scripts/fetch_a_share_data.py` 或 Streamlit 的 “A 股只读数据” 页面拉取 A 股市场快照和单票历史行情。所有外部数据会归一化字段、写入 `data/external/` 本地缓存，并通过基础价格质量检查。该能力只用于研究准备，不提供买卖建议。

落地化补充：新增 “A 股公司研究” 页面。用户可加载 5000+ A 股股票池并搜索选择，也可手动输入 6 位 A 股代码。系统会 best-effort 聚合 AkShare 公开数据，包括公司基础资料、财务指标、估值快照、历史行情、新闻、公告和同业成份，生成结构化分析、财务趋势、估值温度、同业分位、新闻公告主题、风险观察、可下载 JSON 和 Markdown 研究报告。若某个公开接口不可用，页面保留结构并显示数据缺口，不会输出买卖建议或收益承诺。

落地化补充：新增本地 SQLite 行情库。用户可以把 AkShare 历史行情写入 `data/external/market_data.sqlite3`，再通过 “A 股价格回测” 页面或 `scripts/run_a_share_price_backtest.py` 运行均线趋势等价格型策略。该通路当前只支持不依赖基本面的策略。

借鉴成熟量化框架的补充：新增滑点压力测试与实验记录。用户可以对同一策略运行多组 `slippage_rate` 场景，观察收益、回撤和夏普是否依赖过低交易摩擦；也可以保存 JSON 实验记录，包含数据源、标的、区间、假设、warnings 和核心指标，方便复现和复盘。

借鉴成熟量化研究流程的补充：新增 Walk-forward 样本外验证。系统会在滚动训练窗口中对参数候选做选择，再把选中的参数放到后续样本外窗口验证，输出每个窗口的训练表现、样本外表现、选中参数和 warnings，用于辅助识别参数过拟合和市场状态切换风险。

落地化补充：新增“人工确认计划”能力。系统会基于最近生成策略、回测持仓和风险诊断生成复核清单，输出 Markdown 和 JSON，但不会连接券商、不会下单，也不会把清单表达为买卖建议。
