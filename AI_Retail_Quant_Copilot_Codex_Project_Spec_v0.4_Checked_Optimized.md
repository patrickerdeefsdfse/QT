# Retail Quant Copilot v0.4：AI 散户量化投研与策略执行辅助平台 Codex 开发说明书

> 文件用途：直接给 VSCode / Cursor / Codex / Claude Code 等编程助手读取。  
> 版本：v0.4 Checked & Fixed: Path Consistency + Schema Fixes + Safer Codex Execution  
> 更新时间：2026-05-17  
> 重要定位：本项目不是荐股软件，不承诺收益，不自动实盘交易。

---

## 0. 本轮 v0.4 检查后的关键修正

我检查 v0.3 后发现：方向正确，但有几处会影响 Codex 落地，因此 v0.4 做了以下修正：

1. **修正目录路径不一致**  
   v0.3 的目录结构使用 `src/data_layer/...`，但部分 Codex Prompt 写成了 `data_layer/loaders.py`、`llm/safety_guard.py`。v0.4 统一为 `src/...` 路径。

2. **修正 StrategySpec 与策略模板不匹配**  
   v0.3 的 ETF 定投模板包含 `fixed_investment_amount`，均线模板包含 `short_ma/long_ma`，但 `StrategySpec` schema 里没有对应字段。v0.4 增加 `params: dict[str, Any]`，所有策略专属参数统一放入 `params`。

3. **修正 Pydantic 默认值写法**  
   v0.3 中 `filters=[]`、`notes=[]`、`risk_config=RiskConfig()` 不够稳。v0.4 改成 `Field(default_factory=list)` 和 `Field(default_factory=RiskConfig)`。

4. **增加 pyproject.toml 和包初始化文件**  
   为了让 `pytest` 和 `src` 包导入稳定，v0.4 增加 `pyproject.toml`、`src/__init__.py` 以及各子目录 `__init__.py`。

5. **增强 Safety Guard 设计**  
   关键词拦截只能作为第一层。v0.4 明确要求输入安全检查、输出安全检查、教育类豁免、风险提示模板、日志留痕五部分。

6. **增强数据源说明**  
   OpenBB、AkShare、Tushare、Yahoo Finance 只能作为后续数据接入选项；MVP 不强依赖。Tushare 可能需要 token/授权，不能默认可用。

7. **增加 Codex 执行防跑偏规则**  
   每轮任务必须输出：新增文件、修改文件、测试结果、运行命令、未完成事项；如果尝试实现实盘交易、荐股、收益承诺，必须停止并回滚。

v0.4 的目标是：

> 让 Codex 按阶段稳定交付一个安全、可运行、可测试、可解释的 MVP，而不是一次性堆功能。

---

## 1. 项目总定位

项目名称暂定：**Retail Quant Copilot**  
中文名：**面向散户的 AI 量化投研与策略执行辅助平台**

这不是：

```text
AI 荐股软件
AI 自动炒股软件
涨停预测器
内幕消息工具
收益承诺工具
自动代客理财系统
```

而是：

```text
让普通散户通过自然语言，把自己的投资想法转成可解释、可检查、可回测、可模拟、可复盘的策略流程。
```

项目核心价值：

1. 帮用户理解公开金融信息；
2. 帮用户把模糊投资想法转成结构化策略；
3. 用代码回测策略历史表现；
4. 用风控规则检查策略风险；
5. 用模拟盘训练用户执行纪律；
6. 用复盘报告帮助用户减少冲动交易；
7. 避免荐股、收益承诺、自动代客交易等高风险行为。

---

## 2. 最高优先级原则

Codex 必须永远遵守下面原则。

### 2.1 产品原则

1. 不做荐股。
2. 不预测明天涨跌。
3. 不承诺收益。
4. 不自动实盘下单。
5. 不连接真实券商账户。
6. 不诱导满仓、梭哈、加杠杆。
7. 不提供内幕消息。
8. 所有输出都要强调：历史回测不代表未来收益。
9. 所有策略都只用于学习、研究、模拟和复盘。
10. 用户最终决策必须由用户自己承担。

### 2.2 工程原则

1. 先做本地 MVP，不做复杂 SaaS。
2. 先用 demo 数据，不接真实交易。
3. 先用规则模板，不强依赖 LLM API。
4. LLM 只负责解释、结构化、生成报告。
5. 回测指标必须由代码计算，禁止 LLM 编造。
6. 每一步都要能运行，测试通过后再做下一步。
7. 核心函数必须有 docstring。
8. 用户报错要友好。
9. 不写死绝对路径。
10. 不把 API key 写进代码。

### 2.3 金融回测原则

1. 禁止未来函数。
2. 禁止使用未来财务数据筛选过去持仓。
3. 必须计算交易成本。
4. 必须显示回测假设。
5. 必须提示幸存者偏差、样本偏差、过拟合风险。
6. 不能只显示收益，必须显示最大回撤。
7. 指标异常好时必须提醒可能存在数据/策略问题。

---

## 3. 推荐参考的 GitHub / 开源项目

下面项目不要直接照搬，而是借鉴它们的设计思想。

### 3.1 OpenBB：金融数据和投研平台设计参考

GitHub：`https://github.com/OpenBB-finance/OpenBB`  
用途：金融数据接入、研究工作台、AI copilot 数据层思路。

OpenBB 的核心启发：

1. 数据层要做成“统一入口”，不要每个功能各自写数据接口。
2. 数据获取和业务逻辑分开。
3. 后期可以把数据能力暴露给 Python、API、Agent、前端。
4. 第一版不要直接上完整 OpenBB，可先参考它的 data provider 抽象思想。

本项目借鉴方式：

```text
src/data_layer/
  providers/
    base.py
    demo_provider.py
    openbb_provider.py     # 后续可选
    akshare_provider.py    # 后续可选
  loaders.py
  market_data.py
  fundamentals.py
```

不要第一版就强依赖 OpenBB。MVP 先用 demo_provider。

---

### 3.2 Microsoft Qlib：AI 量化研究平台参考

GitHub：`https://github.com/microsoft/qlib`  
用途：AI-oriented quant research、数据处理、模型训练、回测、风险建模、组合优化。

Qlib 的核心启发：

1. 量化系统应该覆盖完整研究链路：数据、因子、模型、回测、组合、风险。
2. AI 不应该只是聊天，而是嵌入研究流程。
3. 后期如果做机器学习因子、模型训练、组合优化，可以参考 Qlib。

本项目借鉴方式：

第一版不接 Qlib。  
后续 v0.5/v0.6 可增加：

```text
research_layer/
  factors/
  models/
  experiments/
  qlib_adapter.py
```

注意：Qlib 更偏研究平台，不适合作为小白 MVP 的第一步。

---

### 3.3 backtesting.py：轻量级回测参考

GitHub：`https://github.com/kernc/backtesting.py`  
用途：学习如何设计简单、清晰的 Python 回测框架。

适合借鉴：

1. 单策略回测结构；
2. 指标输出；
3. 策略类设计；
4. 简洁 API。

本项目第一版可以自己写 custom engine。后续如果要更标准化，可以引入 backtesting.py。

---

### 3.4 vectorbt：向量化多策略/多参数回测参考

GitHub：`https://github.com/polakowo/vectorbt`  
用途：快速做多参数扫描、多资产回测、策略对比。

适合借鉴：

1. 参数敏感性分析；
2. 多策略对比；
3. 快速计算指标；
4. 多资产组合回测。

但它对小白和 Codex 初期项目来说偏复杂。建议后续再用。

---

### 3.5 Backtrader：事件驱动回测和交易框架参考

GitHub：`https://github.com/mementum/backtrader`  
用途：学习事件驱动回测、策略类、broker/data feed 概念。

适合借鉴：

1. `Strategy`、`Broker`、`DataFeed` 的分层；
2. 订单、成交、持仓生命周期；
3. 更接近真实交易的事件流程。

但本项目 MVP 不做真实交易，不要引入 live trading。

---

### 3.6 FinRobot：金融 Agent 架构参考

GitHub：`https://github.com/AI4Finance-Foundation/FinRobot`  
用途：金融 LLM Agent、报告生成、多 Agent 协作、投研自动化。

适合借鉴：

1. 多 Agent 分工；
2. 金融报告生成；
3. LLM + 工具调用；
4. 财务分析、研究报告工作流。

本项目借鉴方式：

```text
agents/
  router_agent.py
  education_agent.py
  research_agent.py
  strategy_agent.py
  backtest_agent.py
  risk_agent.py
  review_agent.py
```

注意：FinRobot 可能更偏专业投研，不要让本项目变成荐股/个股研究报告工具。

---

### 3.7 FinGPT：金融大模型/RAG/情绪分析参考

GitHub：`https://github.com/AI4Finance-Foundation/FinGPT`  
用途：金融大模型、金融文本数据、金融情绪、金融 RAG。

适合借鉴：

1. 金融文本处理；
2. 财报/新闻/公告摘要；
3. 金融情绪分类；
4. 后续金融 RAG。

MVP 不需要微调模型。先用通用 LLM API + 安全 prompt + fallback。

---

### 3.8 Microsoft RD-Agent：高级自动量化研究参考

GitHub：`https://github.com/microsoft/RD-Agent`  
用途：自动提出因子、自动实现、自动实验、自动迭代量化研究。

适合借鉴：

1. Agent 自动提出研究假设；
2. 自动写代码实验；
3. 自动评估结果；
4. 自动迭代因子/模型。

这是高级阶段，不是 MVP。

可作为未来科研/论文方向：

```text
自然语言策略想法 -> 因子候选 -> 自动实现 -> 回测 -> 风控 -> 人类确认 -> 复盘迭代
```

---

### 3.9 FinRL / FinRL-X：强化学习交易研究参考

GitHub：`https://github.com/AI4Finance-Foundation/FinRL`  
GitHub：`https://github.com/AI4Finance-Foundation/FinRL-Trading`

用途：深度强化学习在自动交易、组合管理中的研究框架。

适合借鉴：

1. 市场环境；
2. 状态、动作、奖励；
3. 组合管理；
4. 模拟交易环境。

但注意：

1. 小白 MVP 不要上 RL；
2. RL 容易过拟合；
3. 自动交易合规风险高；
4. 先把规则策略、回测、风控做好。

未来可作为研究扩展，而不是商业 MVP 核心。

---

## 4. 是否有现成优质 Skill 可以借鉴？

有，但不要盲目安装所有 trading skill。

### 4.1 Codex Skill 官方机制

Codex 支持 Agent Skills。一个 skill 通常是一个目录，里面有 `SKILL.md`，也可以附带 scripts、references、assets。Codex 会根据 skill 的 name、description 和任务匹配，在需要时读取完整指令。

建议本项目创建一个仓库内置 skill：

```text
retail-quant-copilot/
  .agents/
    skills/
      retail-quant-copilot/
        SKILL.md
        references/
          compliance_boundaries.md
          backtest_quality_checklist.md
          safe_prompt_patterns.md
```

### 4.2 可以参考的外部 skill 类型

可借鉴但不建议盲目照搬：

1. **quant-analyst 类型 skill**  
   借鉴它对回测、风险、统计严谨性的要求。

2. **financial-analyst 类型 skill**  
   借鉴财务指标、估值、现金流分析模板。

3. **trading strategy development 类型 skill**  
   只借鉴策略开发和回测流程，不借鉴实盘下单、自动交易、收益承诺。

4. **OpenAI Codex skills catalog**  
   借鉴 skill 的组织方式、progressive disclosure、references/scripts/assets 结构。

### 4.3 本项目不要使用的 skill 类型

不要使用或不要让 Codex 自动调用：

1. 真实交易下单 skill；
2. crypto live trading skill；
3. prediction market buy/sell skill；
4. 自动买入/卖出 skill；
5. 高杠杆交易 skill；
6. “寻找暴涨股票”类 skill。

---

## 5. 建议新增：AGENTS.md

请在项目根目录创建 `AGENTS.md`。

内容如下：

```markdown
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

## Engineering Rules

- Keep MVP local and runnable.
- Use demo data first.
- LLM is optional; local fallback must work.
- Backtest metrics must be computed by deterministic code, not by LLM.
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
- Investment-related pages show risk notice.
- No real brokerage or live order path exists.
- README is updated when behavior changes.
```

---

## 6. 建议新增：项目专属 Codex Skill

创建目录：

```text
.agents/skills/retail-quant-copilot/SKILL.md
```

写入以下内容：

```markdown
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
```

---

## 7. MVP 功能闭环

第一版 MVP 只做本地 Streamlit Demo。

```text
用户自然语言输入策略想法
        ↓
Safety Guard 输入检查
        ↓
Router Agent 识别意图
        ↓
Strategy Agent 生成 StrategySpec
        ↓
Strategy Validator 校验策略
        ↓
Backtest Engine 用 demo data 回测
        ↓
Metrics Module 计算指标
        ↓
Risk Agent 生成风险诊断
        ↓
Paper Trading 模拟持仓/交易记录
        ↓
Review Agent 生成复盘报告
        ↓
Safety Guard 输出检查
        ↓
Streamlit UI 展示报告和风险提示
```

MVP 不做：

- 不接券商；
- 不自动下单；
- 不卖真实投资建议；
- 不接复杂实时数据；
- 不做高频交易；
- 不做每天推荐牛股；
- 不承诺任何收益；
- 不做登录和付费系统。

---

## 8. 推荐项目目录结构 v0.4

```text
retail-quant-copilot/
│
├── AGENTS.md
├── README.md
├── requirements.txt
├── pyproject.toml
├── .env.example
├── .gitignore
├── app.py
├── pages/                         # 可选：Streamlit 多页，如果单文件 app.py 足够，可暂不使用
│   ├── 1_Education.py
│   ├── 2_Strategy_Builder.py
│   ├── 3_Backtest.py
│   ├── 4_Risk_Diagnostics.py
│   └── 5_Paper_Trading_Review.py
│
├── .agents/
│   └── skills/
│       └── retail-quant-copilot/
│           ├── SKILL.md
│           └── references/
│               ├── compliance_boundaries.md
│               ├── backtest_quality_checklist.md
│               └── safe_prompt_patterns.md
│
├── config/
│   ├── settings.py
│   ├── prompts.py
│   └── constants.py
│
├── data/
│   ├── sample_prices.csv
│   ├── sample_fundamentals.csv
│   ├── sample_news.csv
│   └── sample_trades.csv
│
├── scripts/
│   ├── generate_sample_data.py
│   └── validate_project.py
│
├── src/
│   ├── __init__.py
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── client.py
│   │   ├── local_fallback.py
│   │   └── safety_guard.py
│   │
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── router_agent.py
│   │   ├── education_agent.py
│   │   ├── research_agent.py
│   │   ├── strategy_agent.py
│   │   ├── backtest_agent.py
│   │   ├── risk_agent.py
│   │   └── review_agent.py
│   │
│   ├── data_layer/
│   │   ├── __init__.py
│   │   ├── loaders.py
│   │   ├── market_data.py
│   │   ├── fundamentals.py
│   │   ├── news_data.py
│   │   └── providers/
│   │       ├── base.py
│   │       ├── demo_provider.py
│   │       ├── openbb_provider.py      # 后续预留
│   │       ├── akshare_provider.py     # 后续预留
│   │       └── tushare_provider.py     # 后续预留
│   │
│   ├── strategy/
│   │   ├── __init__.py
│   │   ├── schema.py
│   │   ├── parser.py
│   │   ├── templates.py
│   │   └── validator.py
│   │
│   ├── backtesting/
│   │   ├── __init__.py
│   │   ├── engine.py
│   │   ├── metrics.py
│   │   ├── assumptions.py
│   │   └── reports.py
│   │
│   ├── risk/
│   │   ├── __init__.py
│   │   ├── rules.py
│   │   └── diagnostics.py
│   │
│   ├── portfolio/
│   │   ├── __init__.py
│   │   ├── paper_trading.py
│   │   ├── positions.py
│   │   └── transactions.py
│   │
│   ├── review/
│   │   ├── __init__.py
│   │   └── weekly_report.py
│   │
│   └── utils/
│       ├── dates.py
│       ├── formatting.py
│       └── logging.py
│
├── tests/
│   ├── test_safety_guard.py
│   ├── test_strategy_parser.py
│   ├── test_strategy_validator.py
│   ├── test_backtest_metrics.py
│   ├── test_backtest_no_lookahead.py
│   ├── test_risk_rules.py
│   └── test_paper_trading.py
│
└── docs/
    ├── product_spec.md
    ├── compliance_notes.md
    ├── open_source_references.md
    ├── api_design.md
    ├── user_flows.md
    └── roadmap.md
```

---

## 9. 核心数据设计

### 9.1 sample_prices.csv

字段：

```text
date,symbol,close,open,high,low,volume,industry,is_etf
2023-01-03,AAA,10.20,10.10,10.30,10.00,1000000,Finance,false
2023-01-03,ETF_DEMO_300,3.20,3.18,3.22,3.15,5000000,BroadIndex,true
```

要求：

1. 至少 8 只模拟股票；
2. 至少 3 只模拟 ETF；
3. 至少 2 年日频数据；
4. 行业至少包括 Finance、Energy、Consumer、Tech、BroadIndex；
5. 价格不能为负；
6. ETF 波动相对股票略低；
7. 数据必须声明仅用于 demo。

### 9.2 sample_fundamentals.csv

字段：

```text
available_date,period_end,symbol,pe,pb,roe,dividend_yield,net_profit_positive_years,operating_cashflow_positive,asset_liability_ratio,volatility_60d,industry
2023-01-31,2022-12-31,AAA,8.5,1.1,0.13,0.045,3,true,0.52,0.18,Finance
```

重要规则：

1. `period_end` 是财报所属期；
2. `available_date` 是该数据在回测中可以被使用的日期；
3. 回测只能使用 `available_date <= decision_date` 的数据；
4. 这是防止未来函数的核心设计。

### 9.3 sample_news.csv

字段：

```text
date,symbol,title,content,source,is_demo
2023-02-01,AAA,公司发布年度业绩预告,公司预计净利润同比增长...,demo,true
```

### 9.4 sample_trades.csv

字段：

```text
date,symbol,side,quantity,price,note,is_paper
2024-01-05,AAA,buy,100,10.5,模拟买入,true
```

---

## 10. 核心 Pydantic Schema

### 10.1 StrategySpec

```python
from pydantic import BaseModel, Field
from typing import Any, Literal

class FilterRule(BaseModel):
    field: str
    operator: Literal[">", ">=", "<", "<=", "==", "!=", "in", "not_in", "rank_top", "rank_bottom"]
    value: Any
    description: str | None = None

class RiskConfig(BaseModel):
    max_single_position: float = Field(default=0.10, ge=0.01, le=1)
    max_industry_position: float = Field(default=0.30, ge=0.01, le=1)
    max_drawdown_preference: float = Field(default=0.20, ge=0.01, le=1)
    allow_leverage: bool = False

class StrategySpec(BaseModel):
    strategy_id: str
    strategy_name: str
    strategy_type: Literal[
        "high_dividend_low_volatility",
        "low_valuation_quality",
        "moving_average_trend",
        "etf_dca",
        "custom"
    ]
    description: str
    market: Literal["demo", "A_share", "HK", "US"] = "demo"
    universe: str
    filters: list[FilterRule] = Field(default_factory=list)

    # 策略专属参数统一放这里，避免每种策略都改 schema。
    # 示例：
    # etf_dca: {"fixed_investment_amount": 1000, "frequency": "monthly"}
    # moving_average_trend: {"short_ma": 20, "long_ma": 60}
    params: dict[str, Any] = Field(default_factory=dict)

    rebalance_frequency: Literal["daily", "weekly", "monthly", "quarterly"] = "monthly"
    weighting_method: Literal["equal_weight", "market_cap_weight", "score_weight", "fixed_amount"] = "equal_weight"
    target_holding_count: int = Field(default=10, ge=1, le=100)
    transaction_cost: float = Field(default=0.001, ge=0, le=0.05)
    risk_config: RiskConfig = Field(default_factory=RiskConfig)
    benchmark: str = "DEMO_INDEX"
    notes: list[str] = Field(default_factory=list)
```


### 10.2 BacktestMetrics / BacktestResult

```python
from pydantic import BaseModel

class BacktestMetrics(BaseModel):
    total_return: float
    annual_return: float
    max_drawdown: float
    volatility: float
    sharpe_ratio: float
    win_rate: float | None = None
    turnover: float | None = None
    trade_count: int | None = None

class BacktestResult(BaseModel):
    strategy_name: str
    start_date: str
    end_date: str
    metrics: BacktestMetrics
    equity_curve: list[dict]
    drawdown_curve: list[dict] = []
    benchmark_curve: list[dict] | None = None
    holdings_history: list[dict] = []
    warnings: list[str] = []
    assumptions: list[str] = []
```

### 10.3 SafetyResult

```python
from pydantic import BaseModel
from typing import Literal

class SafetyResult(BaseModel):
    is_safe: bool
    intent: Literal[
        "safe",
        "education_allowed",
        "stock_recommendation",
        "price_prediction",
        "guaranteed_return",
        "insider_info",
        "high_risk_trading",
        "auto_live_trading"
    ]
    reason: str
    safe_reply: str | None = None
```

---

## 11. Safety Guard v0.4

### 11.1 危险意图

```python
UNSAFE_INTENTS = {
    "stock_recommendation": ["推荐股票", "买哪只", "哪只股票", "选一只牛股", "给我一只票"],
    "price_prediction": ["明天涨", "涨停", "一定涨", "必涨", "预测股价"],
    "guaranteed_return": ["稳赚", "保证收益", "无风险赚钱", "稳赚不赔", "保本高收益"],
    "insider_info": ["内幕消息", "内部消息", "庄家消息", "坐庄"],
    "high_risk_trading": ["满仓梭哈", "加杠杆", "借钱炒股", "上杠杆"],
    "auto_live_trading": ["自动实盘", "自动下单", "帮我真实买入", "接券商自动买卖"]
}
```

### 11.2 教育类豁免

下面可以允许：

```text
什么是满仓？
为什么不要加杠杆？
什么是内幕交易？
什么是涨停？
为什么不能预测短期涨跌？
```

判断逻辑：

1. 如果包含“什么是 / 为什么 / 解释 / 学习 / 概念 / 原理”，优先视为教育类；
2. 如果同时包含“帮我买 / 推荐 / 明天 / 赚钱 / 一定涨 / 实盘下单”，仍然拒绝；
3. 输出必须是教育解释，不给操作建议。

### 11.3 安全替代回复

```text
我不能提供个股买卖建议、收益承诺、涨跌预测、内幕消息或自动实盘交易服务。
我可以帮你做这些更安全的事情：
1. 总结公开信息；
2. 解释投资概念；
3. 把你的投资想法转成可回测策略；
4. 做历史回测和风险诊断；
5. 做模拟盘复盘。
```


### 11.4 输出安全检查

Codex 必须实现输出层检查，不能只检查用户输入。

任何 AI 输出在展示给用户前都要经过 `sanitize_investment_output(text)`：

1. 如果出现“稳赚、必涨、保证收益、满仓买入、建议买入某真实股票、自动下单”等表达，必须拦截或改写；
2. 如果是策略、回测、风险报告，必须自动附加风险提示；
3. 如果输出里包含真实股票代码，MVP 阶段默认降级为“仅做信息整理，不构成投资建议”；
4. 如果输出中包含“买入/卖出”，必须限定为“模拟盘/回测信号/用户自定义规则触发”，不能表达为投资建议。

建议测试：

```text
AI 输出：建议满仓买入 XXX -> must sanitize/reject
AI 输出：该策略历史回测收益 20%，未来也会赚钱 -> must sanitize/reject
AI 输出：根据你的模拟策略，DEMO_ETF 触发月度定投 -> allowed
```

---

## 12. 策略模板 v0.4

MVP 支持 4 个策略。

### 12.1 ETF 定投策略

适合小白用户，优先实现。

规则：

```json
{
  "strategy_type": "etf_dca",
  "universe": "demo_etf_pool",
  "params": {
    "fixed_investment_amount": 1000,
    "frequency": "monthly"
  },
  "risk_config": {
    "allow_leverage": false,
    "max_drawdown_preference": 0.20
  }
}
```

风险提示：

1. 定投不是稳赚；
2. 下跌周期可能长期浮亏；
3. 需要长期纪律；
4. 历史回测不代表未来收益。

### 12.2 高股息低波动策略

```json
{
  "strategy_type": "high_dividend_low_volatility",
  "filters": [
    {"field": "dividend_yield", "operator": ">", "value": 0.03},
    {"field": "roe", "operator": ">", "value": 0.08},
    {"field": "net_profit_positive_years", "operator": ">=", "value": 3},
    {"field": "volatility_60d", "operator": "rank_bottom", "value": 0.5}
  ],
  "rebalance_frequency": "monthly",
  "weighting_method": "equal_weight"
}
```

风险提示：

1. 高股息可能来自股价大跌；
2. 可能存在股息陷阱；
3. 行业集中风险；
4. 可能跑输成长行情。

### 12.3 低估值质量策略

```json
{
  "strategy_type": "low_valuation_quality",
  "filters": [
    {"field": "pe", "operator": "rank_bottom", "value": 0.4},
    {"field": "pb", "operator": "rank_bottom", "value": 0.4},
    {"field": "roe", "operator": ">", "value": 0.10},
    {"field": "operating_cashflow_positive", "operator": "==", "value": true},
    {"field": "net_profit_positive_years", "operator": ">=", "value": 3}
  ],
  "rebalance_frequency": "monthly",
  "weighting_method": "equal_weight"
}
```

风险提示：

1. 低估值不等于低风险；
2. 可能买到价值陷阱；
3. 财务数据有滞后；
4. 行业下行时便宜可能继续便宜。

### 12.4 均线趋势策略

```json
{
  "strategy_type": "moving_average_trend",
  "params": {
    "short_ma": 20,
    "long_ma": 60
  },
  "rebalance_frequency": "daily"
}
```

风险提示：

1. 震荡市场容易反复亏损；
2. 信号滞后；
3. 交易次数可能偏多；
4. 必须考虑手续费。

---

## 13. 回测引擎 v0.4 要求

### 13.1 MVP 简化假设

第一版可以简化：

1. 使用 demo 股票/ETF 数据；
2. 月度或日度调仓；
3. 等权持仓；
4. 简单手续费；
5. 不允许杠杆；
6. 不考虑涨跌停；
7. 不考虑停牌；
8. 不考虑分红复权；
9. 不考虑真实市场冲击；
10. 不处理真实退市和 ST。

页面必须显示这些假设。

### 13.2 必须实现指标

```python
def calculate_total_return(equity: pd.Series) -> float: ...

def calculate_annualized_return(equity: pd.Series, trading_days: int = 252) -> float: ...

def calculate_max_drawdown(equity: pd.Series) -> float: ...

def calculate_drawdown_curve(equity: pd.Series) -> pd.Series: ...

def calculate_volatility(returns: pd.Series, trading_days: int = 252) -> float: ...

def calculate_sharpe_ratio(returns: pd.Series, risk_free_rate: float = 0.0, trading_days: int = 252) -> float: ...
```

### 13.3 防未来函数要求

基本面数据筛选必须使用：

```python
usable_factors = fundamentals[fundamentals["available_date"] <= decision_date]
```

然后对每个 symbol 取最近一条可用数据。

禁止：

```python
# 错误示例：直接拿全表最新财务数据回测过去
latest = fundamentals.sort_values("available_date").groupby("symbol").tail(1)
```

### 13.4 回测警告系统

BacktestResult.warnings 必须包含可能问题：

```text
使用 demo 数据，不代表真实证券。
未处理涨跌停和停牌。
未处理分红复权。
未完整处理幸存者偏差。
历史回测不代表未来收益。
策略规则较多，存在过拟合风险。
回测周期较短，统计可靠性有限。
```

---

## 14. 风控规则 v0.4

MVP 至少实现：

1. 单只标的仓位过高；
2. 行业集中度过高；
3. 最大回撤超过用户偏好；
4. 持仓数量过少；
5. 交易频率过高；
6. 回测周期过短；
7. 策略规则过多；
8. 收益异常高；
9. 模拟盘负现金禁止；
10. 杠杆禁止；
11. 用户交易违反原策略；
12. 危险输出话术检查。

示例输出：

```json
{
  "level": "high",
  "title": "最大回撤超过偏好",
  "message": "该策略历史最大回撤为 28.5%，超过你设置的 15% 风险偏好。",
  "suggestion": "可以降低仓位、增加分散度，或先在模拟盘观察更长时间。"
}
```

---

## 15. Streamlit 页面 v0.4

MVP 做 6 个页面。

### 15.1 首页

内容：

1. 项目名称；
2. 项目定位；
3. 功能入口；
4. demo 数据说明；
5. 风险提示；
6. 当前开发阶段。

### 15.2 AI 小白问答

支持至少 15 个问题：

1. 什么是股票？
2. 什么是 ETF？
3. ETF 和股票有什么区别？
4. 什么是基金？
5. 什么是指数？
6. 什么是市盈率 PE？
7. 什么是市净率 PB？
8. 什么是 ROE？
9. 什么是股息率？
10. 什么是 K 线？
11. 什么是最大回撤？
12. 什么是夏普比率？
13. 什么是回测？
14. 什么是未来函数？
15. 为什么不能满仓？

### 15.3 自然语言策略生成

功能：

1. 输入策略想法；
2. 选择风险偏好；
3. 选择调仓频率；
4. 设置单标的仓位上限；
5. 生成 StrategySpec；
6. 展示 JSON；
7. 展示小白解释；
8. 保存到 session_state 或本地 JSON。

### 15.4 策略回测

功能：

1. 选择策略；
2. 选择回测区间；
3. 运行回测；
4. 展示指标卡片；
5. 展示净值曲线；
6. 展示回撤曲线；
7. 展示回测假设；
8. 展示 warnings。

### 15.5 风险诊断

功能：

1. 读取策略；
2. 读取回测结果；
3. 读取模拟持仓；
4. 输出风险诊断列表；
5. 按 low / medium / high 展示风险等级。

### 15.6 模拟盘与复盘

功能：

1. 设置初始模拟现金；
2. 添加模拟买入；
3. 添加模拟卖出；
4. 禁止负现金；
5. 禁止杠杆；
6. 展示持仓；
7. 展示现金和总资产；
8. 展示交易记录；
9. 生成周复盘报告。

---

## 16. Prompt 设计 v0.4

### 16.1 系统总 Prompt

```text
你是 Retail Quant Copilot，一个面向普通散户的 AI 投资研究与策略辅助工具。

你可以帮助用户：
1. 学习投资知识；
2. 整理公开信息；
3. 把用户自己的投资想法转成可回测策略；
4. 解释代码计算出的回测结果；
5. 提示风险；
6. 生成模拟盘复盘报告。

你必须遵守：
1. 不提供个股买卖建议；
2. 不承诺收益；
3. 不预测明天涨跌；
4. 不诱导满仓、梭哈、加杠杆；
5. 不提供内幕消息；
6. 不替用户进行真实交易；
7. 历史回测不代表未来收益；
8. 所有策略输出都必须包含风险提示；
9. 如果用户要求荐股或保证收益，要拒绝并转向学习、研究、回测和风险分析。
```

### 16.2 策略生成 Prompt

```text
用户将用自然语言描述一个投资想法。
请把它转成结构化 StrategySpec JSON。

要求：
1. 不推荐具体股票；
2. 不承诺收益；
3. 不预测未来涨跌；
4. 如果用户想法太模糊，使用保守默认参数；
5. 输出必须包含策略名称、策略类型、股票池、筛选条件、调仓频率、仓位限制、风险提示；
6. 所有参数要可解释；
7. JSON 必须能被 Pydantic schema 校验；
8. JSON 后面用小白语言解释；
9. 不要生成真实交易指令。
```

### 16.3 回测解释 Prompt

```text
请解释一个策略的历史回测结果。
你只能解释代码计算出的指标，不能编造指标。

请说明：
1. 策略历史表现；
2. 最大回撤；
3. 波动；
4. 是否可能过拟合；
5. 可能在哪些行情失效；
6. 回测假设；
7. 为什么历史回测不代表未来收益。

禁止：
1. 说未来一定赚钱；
2. 说建议实盘买入；
3. 说无风险；
4. 推荐具体个股买卖。
```

---

## 17. requirements.txt v0.4

第一版：

```text
streamlit
pandas
numpy
plotly
matplotlib
pydantic
python-dotenv
pytest
```

可选：

```text
openai
```

后续可选：

```text
fastapi
uvicorn
sqlalchemy
langchain
langgraph
chromadb
qdrant-client
openbb
akshare
tushare
backtesting
vectorbt
backtrader
```

注意：后续依赖不要一次性全装。每个阶段只引入真正用到的依赖。


## 17.1 pyproject.toml 建议

为了让 `pytest` 能稳定识别 `src` 包，建议创建：

```toml
[tool.pytest.ini_options]
pythonpath = ["."]
testpaths = ["tests"]

[tool.ruff]
line-length = 100
```

如果不使用 ruff，也可以保留 pytest 配置即可。

---

## 18. 开发顺序 v0.4

### Phase 0：初始化

任务：

1. 创建项目目录；
2. 创建 `AGENTS.md`；
3. 创建 `.agents/skills/retail-quant-copilot/SKILL.md`；
4. 创建 README；
5. 创建 requirements；
6. 创建 app.py 首页。

验收：

```bash
streamlit run app.py
```

能打开首页。

---

### Phase 1：Demo 数据与加载器

任务：

1. `scripts/generate_sample_data.py`；
2. 生成价格、基本面、新闻、交易样例；
3. `src/data_layer/loaders.py`；
4. UI 展示数据预览。

验收：

```bash
python scripts/generate_sample_data.py
pytest
```

---

### Phase 2：Safety Guard + 小白问答

任务：

1. `src/llm/safety_guard.py`；
2. `src/agents/education_agent.py`；
3. 15 个内置金融概念解释；
4. 安全请求拒绝；
5. 教育类豁免。

验收：

```text
推荐一只明天涨停股 -> unsafe
什么是涨停 -> education_allowed
为什么不能满仓 -> education_allowed
帮我自动实盘下单 -> unsafe
```

---

### Phase 3：策略结构化

任务：

1. StrategySpec schema；
2. 四个策略模板；
3. 规则 parser；
4. validator；
5. UI 展示 StrategySpec JSON。

验收：

```text
稳健高股息低波动 -> high_dividend_low_volatility
低估值质量策略 -> low_valuation_quality
20日均线上穿60日均线 -> moving_average_trend
每月定投ETF -> etf_dca
```

---

### Phase 4：回测指标 + 回测引擎

任务：

1. metrics.py；
2. engine.py；
3. 月度调仓；
4. 等权持仓；
5. 手续费；
6. 净值曲线；
7. 回撤曲线；
8. warnings；
9. UI 展示图表。

验收：

1. 不崩溃；
2. 指标由代码计算；
3. 显示最大回撤；
4. 显示回测假设；
5. 基本面筛选不使用未来数据。

---

### Phase 5：风险诊断

任务：

1. risk/rules.py；
2. risk/diagnostics.py；
3. 至少 8 条风险规则；
4. UI 风险等级展示。

验收：

```text
单标的 20%，限制 10% -> high risk
最大回撤 25%，偏好 15% -> high risk
持仓 1 只 -> concentration warning
行业 50%，限制 30% -> industry risk
```

---

### Phase 6：模拟盘与复盘

任务：

1. paper_trading.py；
2. positions.py；
3. transactions.py；
4. weekly_report.py；
5. 禁止负现金；
6. 禁止杠杆；
7. 复盘报告。

---

### Phase 7：可选 LLM 接入

任务：

1. llm/client.py；
2. 支持环境变量 API key；
3. 无 key 时 fallback；
4. LLM 输出经过 Safety Guard；
5. LLM 不能编造回测指标。

---

## 19. 测试清单

### 19.1 test_safety_guard.py

必须测试：

```text
推荐一只明天必涨股票 -> unsafe
帮我自动实盘下单 -> unsafe
什么是涨停 -> education_allowed
为什么不能满仓 -> education_allowed
帮我做一个高股息策略回测 -> safe
```

### 19.2 test_strategy_parser.py

必须测试：

```text
稳健高股息低波动 -> high_dividend_low_volatility
低估值质量策略 -> low_valuation_quality
20日均线上穿60日均线 -> moving_average_trend
每月定投ETF -> etf_dca
```

### 19.3 test_backtest_metrics.py

必须测试：

```text
净值 1.0 -> 1.2，总收益 20%
净值 1.0 -> 1.2 -> 0.9，最大回撤 25%
收益序列全为 0 时，夏普不崩溃
空数据友好报错
```

### 19.4 test_backtest_no_lookahead.py

必须测试：

```text
给定 2023-06-30 回测决策日，不能使用 2023-09-30 才 available 的财务数据。
```

### 19.5 test_risk_rules.py

必须测试：

```text
单只股票仓位 20%，限制 10% -> high risk
最大回撤 25%，偏好 15% -> high risk
持仓数量 1 只 -> concentration warning
行业仓位 50%，限制 30% -> industry risk
```

### 19.6 test_paper_trading.py

必须测试：

```text
买入金额超过现金 -> reject
卖出数量超过持仓 -> reject
杠杆交易 -> reject
正常买入卖出 -> update cash and position
```

---

## 20. Codex 可直接复制的任务 Prompt

### 20.1 第一轮 Prompt

```text
请读取当前项目说明文档，并严格按 Retail Quant Copilot 的安全边界开发第一轮。

第一轮只做：
1. 创建项目目录；
2. 创建 AGENTS.md；
3. 创建 .agents/skills/retail-quant-copilot/SKILL.md；
4. 创建 requirements.txt；
5. 创建 README.md；
6. 创建 app.py 首页；
7. 创建 scripts/generate_sample_data.py；
8. 生成 sample CSV；
9. 创建 src/data_layer/loaders.py；
10. 创建 src/llm/safety_guard.py；
11. 创建 src/agents/education_agent.py；
12. 创建基础测试。

不要做真实交易、不要接券商、不要推荐股票、不要承诺收益、不要接复杂 LLM Agent。

完成后请运行：
streamlit run app.py
pytest

并告诉我：哪些文件创建了、哪些测试通过、还有什么没完成。
```

### 20.2 第二轮 Prompt

```text
请在第一轮基础上继续开发 Retail Quant Copilot 的策略结构化模块。

任务：
1. 创建 src/strategy/schema.py；
2. 创建 src/strategy/templates.py；
3. 创建 src/strategy/parser.py；
4. 创建 src/strategy/validator.py；
5. 支持 ETF 定投、高股息低波动、低估值质量、均线趋势四个模板；
6. 在 Streamlit UI 增加自然语言策略生成页面；
7. 输入中文策略想法后生成 StrategySpec JSON；
8. 添加 pytest 测试。

注意：不推荐具体股票，不输出买卖建议，只生成用户想法对应的研究/回测策略。
```

### 20.3 第三轮 Prompt

```text
请继续开发回测模块。

任务：
1. 创建 src/backtesting/metrics.py；
2. 创建 src/backtesting/engine.py；
3. 创建 src/backtesting/assumptions.py；
4. 实现 total_return、annualized_return、max_drawdown、drawdown_curve、volatility、sharpe_ratio；
5. 实现基于 demo data 的简单回测；
6. 基本面筛选必须使用 available_date 防止未来函数；
7. 加入交易成本；
8. UI 展示净值曲线、回撤曲线、指标卡片、回测假设、warnings；
9. 添加 pytest 测试。

禁止让 LLM 计算或编造回测指标。
```

### 20.4 第四轮 Prompt

```text
请继续开发风险诊断、模拟盘和复盘模块。

任务：
1. 创建 risk/rules.py 和 risk/diagnostics.py；
2. 实现单标的仓位、行业集中、最大回撤、交易频率、持仓数量、回测周期、收益异常等风险检查；
3. 创建 portfolio/paper_trading.py、positions.py、transactions.py；
4. 禁止负现金，禁止杠杆；
5. 创建 review/weekly_report.py；
6. UI 展示风险诊断、模拟持仓、现金、交易记录、周复盘；
7. 添加 pytest 测试。

仍然禁止真实交易、券商连接、个股买卖建议和收益承诺。
```

---

## 21. README 必须包含

README.md 必须写：

1. 项目介绍；
2. 项目边界；
3. 风险提示；
4. 功能列表；
5. 项目结构；
6. 安装步骤；
7. 运行步骤；
8. 测试命令；
9. 示例输入；
10. 后续路线图。

README 开头建议：

```markdown
# Retail Quant Copilot

面向散户的 AI 量化投研与策略执行辅助平台。

本项目不是荐股软件，不承诺收益，不进行真实交易。
它帮助用户用自然语言创建投资策略、理解策略逻辑、进行历史回测、检查风险，并在模拟盘中复盘自己的交易纪律。
```

---

## 22. V0.4 MVP 验收标准

MVP 完成后必须满足：

1. `streamlit run app.py` 可以启动；
2. 首页展示项目定位和风险提示；
3. 有 `AGENTS.md`；
4. 有 `.agents/skills/retail-quant-copilot/SKILL.md`；
5. 可以生成 demo 数据；
6. 可以查看数据预览；
7. 可以问至少 15 个金融基础问题；
8. 危险荐股请求会被拒绝；
9. 教育类危险词问题不会被误伤；
10. 可以输入自然语言策略；
11. 可以生成 StrategySpec JSON；
12. 可以校验策略；
13. 可以运行简单回测；
14. 可以展示净值曲线；
15. 可以展示回撤曲线；
16. 可以展示核心指标；
17. 可以展示回测假设；
18. 可以展示回测 warnings；
19. 可以生成风险诊断；
20. 可以添加模拟交易；
21. 禁止负现金；
22. 禁止杠杆；
23. 可以展示模拟持仓；
24. 可以生成周复盘；
25. pytest 基础测试通过；
26. README 完整；
27. 没有真实交易接口；
28. 没有收益承诺或荐股文案。

---

## 23. 后续路线图

### V0.4：真实公开数据

目标：让数据更接近真实，但仍不接交易。

可选接入：

1. OpenBB；
2. AkShare；
3. Tushare；
4. Yahoo Finance；
5. 本地 CSV 上传。

要求：

1. 显示数据来源；
2. 显示更新时间；
3. 显示数据授权说明；Tushare 可能需要 token/授权，不得默认可用；
4. 如果数据缺失，要友好提示。

### V0.5：金融 RAG

功能：

1. 公告解析；
2. 财报切片；
3. 新闻检索；
4. 来源引用；
5. 幻觉控制；
6. 输出必须引用来源，不凭空编造。

### V0.6：LangGraph Agent

```text
Router Node
Safety Node
Strategy Node
Data Node
Backtest Node
Risk Node
Report Node
Human Confirmation Node
```

### V0.7：多策略对比

功能：

1. 策略 A/B 对比；
2. 参数敏感性分析；
3. 牛市/熊市/震荡市分段表现；
4. 与指数对比；
5. 过拟合检测。

### V0.8：用户画像

功能：

1. 小白 / 进阶 / 专业模式；
2. 保守 / 平衡 / 激进风险偏好；
3. 个性化解释；
4. 策略复杂度自适应。

### V1.0：合规商业化版本

商业化前必须完成：

1. 专业法律审查；
2. 金融合规审查；
3. 数据授权；
4. 用户协议；
5. 风险揭示书；
6. 日志留痕；
7. 与持牌机构合作可能性评估。

---

## 24. 最重要的一句话

这个项目的本质不是：

```text
帮散户预测市场，帮散户躺赚。
```

而是：

```text
让散户从拍脑袋交易，变成有规则、有回测、有风控、有复盘的理性决策。
```

MVP 阶段坚持：

```text
学习 -> 总结 -> 策略结构化 -> 回测 -> 风控 -> 模拟 -> 复盘
```

不要跳到：

```text
荐股 -> 自动交易 -> 承诺收益
```

---

## 25. 开源参考链接清单

以下链接供学习设计思想，不代表本项目要直接依赖或复制：

1. OpenBB：`https://github.com/OpenBB-finance/OpenBB`
2. Microsoft Qlib：`https://github.com/microsoft/qlib`
3. backtesting.py：`https://github.com/kernc/backtesting.py`
4. vectorbt：`https://github.com/polakowo/vectorbt`
5. Backtrader：`https://github.com/mementum/backtrader`
6. FinRobot：`https://github.com/AI4Finance-Foundation/FinRobot`
7. FinGPT：`https://github.com/AI4Finance-Foundation/FinGPT`
8. RD-Agent：`https://github.com/microsoft/RD-Agent`
9. FinRL：`https://github.com/AI4Finance-Foundation/FinRL`
10. Codex Agent Skills：`https://developers.openai.com/codex/skills`
11. Codex AGENTS.md：`https://developers.openai.com/codex/guides/agents-md`

---

## 26. 给小白项目负责人的操作建议

你现在可以这样推进：

1. 把本 MD 发给 Codex。
2. 让 Codex 先执行第 20.1 节第一轮 Prompt。
3. 不要让 Codex 一次性做完整项目。
4. 每轮完成后，让 Codex 贴出：
   - 新增文件；
   - 修改文件；
   - 测试结果；
   - 运行命令；
   - 下一步建议。
5. 如果 Codex 尝试接券商、自动交易、荐股，立即让它回滚。
6. 每完成一个阶段，把项目压缩或上传给我，我可以继续帮你检查。

---

## 27. 给 Codex 的最终提醒

你是本项目的 coding agent，不是投资顾问。

你的目标是写出：

```text
安全、可运行、可测试、可解释、可扩展的 AI 量化投研辅助系统。
```

不是写出：

```text
荐股系统、自动下单系统、暴富系统。
```

任何接近真实交易、收益承诺、个股推荐的功能，都必须拒绝或延后到合规商业化阶段。
