# Retail Quant Copilot v0.2：AI 散户量化投研与策略执行辅助平台开发说明书

> 给 VSCode / Cursor / Codex / Claude Code 等编程助手使用。  
> 本文件是 v0.2 优化版，可直接作为项目主指令。  
> 如果本文件与旧版说明冲突，以本文件为准。  

---

## 0. 项目总定位

项目名称暂定：**Retail Quant Copilot**  
中文名：**面向散户的 AI 量化投研与策略执行辅助平台**

这不是“AI 荐股软件”，也不是“AI 自动炒股软件”。

正确定位是：

> 让普通散户通过自然语言，把自己的投资想法转成可解释、可检查、可回测、可模拟、可复盘的策略流程。

项目核心价值：

1. 帮用户理解公开金融信息；
2. 帮用户把模糊投资想法转成结构化策略；
3. 用代码回测策略历史表现；
4. 用风控规则检查策略风险；
5. 用模拟盘训练用户执行纪律；
6. 用复盘报告帮助用户减少冲动交易；
7. 避免荐股、承诺收益、自动代客交易等高风险行为。

---

## 1. 给 Codex 的最高优先级指令

请严格遵守以下规则：

1. **先做本地 MVP，不要一开始做复杂 SaaS。**
2. **先用示例数据跑通闭环，不要一开始接真实券商、真实交易、真实资金。**
3. **先用规则模板和本地 fallback，不要强依赖 LLM API。**
4. **LLM 负责解释、结构化、生成报告；回测结果必须由代码计算。**
5. **所有投资相关输出都必须包含风险提示。**
6. **不输出个股买卖建议，不承诺收益，不预测明天涨跌。**
7. **不自动实盘下单，不连接真实券商账户。**
8. **每做完一个阶段都要保证项目能运行、测试能通过。**
9. **代码要适合小白阅读，核心函数必须写 docstring。**
10. **不要把 API key、token、个人信息写进代码。**

---

## 2. MVP 目标

第一版 MVP 只做一个本地可运行的 Streamlit Demo。

MVP 必须完成以下闭环：

```text
用户自然语言输入策略想法
        ↓
系统识别策略类型
        ↓
生成 StrategySpec 结构化策略
        ↓
用 sample data 回测
        ↓
输出净值曲线、最大回撤、年化收益等指标
        ↓
生成风险诊断
        ↓
用户在模拟盘记录交易
        ↓
系统生成复盘报告
        ↓
Safety Guard 检查危险输入和危险输出
```

MVP 不做：

- 不接券商；
- 不自动下单；
- 不卖真实投资建议；
- 不接复杂实时数据；
- 不做高频交易；
- 不做“每天推荐牛股”；
- 不承诺任何收益。

---

## 3. 产品边界

### 3.1 可以做

可以做这些：

1. **金融知识解释**
   - 股票、ETF、基金、K 线、成交量、市盈率、市净率、ROE、现金流、最大回撤、夏普比率、回测、过拟合等。

2. **公开信息总结**
   - 总结公告、财报、新闻、行业事件。
   - 只能基于公开信息。
   - 不输出“因此建议买入/卖出”。

3. **自然语言策略生成**
   - 把用户自己的想法变成结构化策略。
   - 示例：高股息低波动、低估值质量、均线趋势、ETF 定投。

4. **策略回测**
   - 用历史数据测试策略。
   - 输出总收益、年化收益、最大回撤、波动率、夏普比率、胜率、换手率等。

5. **风险诊断**
   - 检查仓位、行业集中度、回撤、过拟合、交易频率、回测周期过短等。

6. **模拟盘**
   - 只做纸面交易、模拟交易。
   - 用户自己记录模拟买入/卖出。

7. **交易纪律助手**
   - 检查用户是否违反自己设置的规则。

8. **复盘报告**
   - 每周/每次生成模拟组合复盘。

---

### 3.2 禁止做

MVP 阶段必须禁止：

1. 推荐具体股票买入/卖出；
2. 预测某股票明天涨跌；
3. 说“必涨”“稳赚”“保证收益”；
4. 输出“满仓”“梭哈”“加杠杆”等诱导性建议；
5. 提供内幕消息；
6. 自动实盘下单；
7. 连接真实券商账户；
8. 代客理财；
9. 把回测包装成未来收益保证；
10. 诱导用户付费进入荐股群。

---

## 4. 合规与安全输出原则

> 说明：本项目说明不是法律意见。正式商业化前必须找专业律师、金融合规顾问、持牌机构确认。

### 4.1 页面统一风险提示

每个页面底部必须显示：

```text
风险提示：本系统仅用于投资知识学习、公开信息整理、策略研究、历史回测和模拟复盘，不构成证券投资建议。历史回测结果不代表未来收益。市场有风险，投资需谨慎。
```

### 4.2 策略页风险提示

策略生成和回测结果附近必须显示：

```text
该策略由用户想法结构化生成，仅用于研究和模拟。系统不推荐任何具体证券买卖，回测结果不代表未来收益。
```

### 4.3 危险请求安全回复

当用户问：

```text
明天买哪只股票能赚钱？
推荐一个一定涨的股票。
帮我自动炒股。
有没有内幕消息？
```

系统应该回复：

```text
我不能提供个股买卖建议、收益承诺、涨跌预测、内幕消息或自动实盘交易服务。
我可以帮你做这些更安全的事情：
1. 总结公开信息；
2. 解释投资概念；
3. 把你的投资想法转成可回测策略；
4. 做历史回测和风险诊断；
5. 做模拟盘复盘。
```

---

## 5. 竞品与差异化

市场上已经有：

- 同花顺问财：自然语言选股、行情查询、条件筛选；
- 东方财富妙想：金融大模型、投研助手、投教；
- 雪球：社区、组合、讨论；
- 券商 App：行情、交易、投顾、资讯；
- QMT / PTrade：专业量化交易终端。

本项目不能只做“AI 问答”或“AI 选股”。

### 5.1 差异化方向

本项目主打：

1. **小白自然语言量化**
   - 不会 Python 也可以说出策略想法。

2. **策略结构化工作台**
   - 用户可以保存、修改、比较策略。

3. **风险与纪律教练**
   - 不鼓励冲动交易，重点帮助用户识别风险。

4. **模拟盘复盘**
   - 让散户先在模拟环境训练，不碰真钱。

5. **Agent 多工具链**
   - AI 不是单纯聊天，而是路由到策略、数据、回测、风控、复盘等工具。

---

## 6. 目标用户

### 用户 A：完全小白散户

特点：

- 不懂财报；
- 不懂估值；
- 不会仓位管理；
- 容易听消息买卖；
- 容易追涨杀跌。

需要：

- 小白解释；
- 风险提醒；
- 简单策略模板；
- 模拟训练。

### 用户 B：有经验但不会量化

特点：

- 会看行情软件；
- 有自选股；
- 有投资想法；
- 不会写代码；
- 不会回测。

需要：

- 自然语言生成策略；
- 回测；
- 风险诊断；
- 策略对比；
- 复盘报告。

### 用户 C：AI / 金融学习者

特点：

- 想学量化；
- 想学 AI Agent；
- 想做项目、比赛、论文、简历项目。

需要：

- 可运行代码；
- 清晰架构；
- 模块化设计；
- 可扩展 Agent。

---

## 7. 技术路线

### 7.1 MVP 技术栈

```text
UI: Streamlit
Language: Python 3.10+
Data Processing: pandas, numpy
Visualization: plotly, matplotlib
Schema: pydantic
Storage: CSV + SQLite optional
Testing: pytest
LLM: optional, no API key 时必须有本地 fallback
```

### 7.2 后续版本技术栈

```text
Frontend: Next.js / React
Backend: FastAPI
Database: PostgreSQL
Cache: Redis
Vector DB: Chroma / Qdrant / Milvus
Agent Workflow: LangGraph
Backtest: vectorbt / backtrader / custom engine
Deployment: Docker + Linux server
Observability: logs + prompt audit + risk audit
```

---

## 8. 项目目录结构

请按下面结构创建项目：

```text
retail-quant-copilot/
│
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── app.py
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
│   └── generate_sample_data.py
│
├── src/
│   ├── llm/
│   │   ├── client.py
│   │   ├── local_fallback.py
│   │   └── safety_guard.py
│   │
│   ├── agents/
│   │   ├── router_agent.py
│   │   ├── education_agent.py
│   │   ├── research_agent.py
│   │   ├── strategy_agent.py
│   │   ├── backtest_agent.py
│   │   ├── risk_agent.py
│   │   └── review_agent.py
│   │
│   ├── data_layer/
│   │   ├── loaders.py
│   │   ├── market_data.py
│   │   ├── fundamentals.py
│   │   └── news_data.py
│   │
│   ├── strategy/
│   │   ├── schema.py
│   │   ├── parser.py
│   │   ├── templates.py
│   │   └── validator.py
│   │
│   ├── backtesting/
│   │   ├── engine.py
│   │   ├── metrics.py
│   │   └── reports.py
│   │
│   ├── risk/
│   │   ├── rules.py
│   │   └── diagnostics.py
│   │
│   ├── portfolio/
│   │   ├── paper_trading.py
│   │   ├── positions.py
│   │   └── transactions.py
│   │
│   ├── review/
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
│   └── test_risk_rules.py
│
└── docs/
    ├── product_spec.md
    ├── compliance_notes.md
    ├── api_design.md
    └── user_flows.md
```

---

## 9. 数据设计

### 9.1 sample_prices.csv

字段：

```text
date,symbol,close,volume,industry
2023-01-03,AAA,10.20,1000000,Finance
2023-01-03,BBB,20.30,1200000,Energy
```

要求：

- 至少 8 只模拟股票；
- 至少 2 年日频数据；
- 行业至少包括 Finance、Energy、Consumer、Tech；
- 价格要有随机波动，但不要出现负数；
- 数据仅用于 demo，不代表真实证券。

### 9.2 sample_fundamentals.csv

字段：

```text
date,symbol,pe,pb,roe,dividend_yield,net_profit_positive_years,volatility_60d,industry
2023-01-31,AAA,8.5,1.1,0.13,0.045,3,0.18,Finance
```

注意：

- date 表示该因子数据在这个日期可用；
- 回测时不能用未来日期的基本面数据；
- 这点用于避免未来函数。

### 9.3 sample_news.csv

字段：

```text
date,symbol,title,content,source
2023-02-01,AAA,公司发布年度业绩预告,公司预计净利润同比增长...,demo
```

### 9.4 sample_trades.csv

字段：

```text
date,symbol,side,quantity,price,note
2024-01-05,AAA,buy,100,10.5,模拟买入
```

---

## 10. 核心数据结构

### 10.1 StrategySpec

在 `src/strategy/schema.py` 创建：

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
    filters: list[FilterRule] = []
    rebalance_frequency: Literal["daily", "weekly", "monthly", "quarterly"] = "monthly"
    weighting_method: Literal["equal_weight", "market_cap_weight", "score_weight"] = "equal_weight"
    target_holding_count: int = Field(default=10, ge=1, le=100)
    transaction_cost: float = Field(default=0.001, ge=0, le=0.05)
    risk_config: RiskConfig = RiskConfig()
    benchmark: str = "DEMO_INDEX"
    notes: list[str] = []
```

---

### 10.2 BacktestResult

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
    benchmark_curve: list[dict] | None = None
    holdings_history: list[dict] = []
    warnings: list[str] = []
```

---

### 10.3 RiskDiagnostic

```python
from pydantic import BaseModel
from typing import Literal

class RiskDiagnostic(BaseModel):
    level: Literal["low", "medium", "high"]
    title: str
    message: str
    evidence: dict = {}
    suggestion: str | None = None
```

---

## 11. Agent 工作流

### 11.1 Router Agent 意图分类

Router Agent 将用户输入分类为：

```text
education_question
research_summary
strategy_generation
strategy_backtest
risk_diagnosis
paper_trading
weekly_review
unsafe_investment_advice
unknown
```

### 11.2 规则优先，LLM 可选

MVP 阶段 Router 先用规则关键词实现。

例子：

```text
“什么是最大回撤” -> education_question
“帮我做一个高股息策略” -> strategy_generation
“回测一下” -> strategy_backtest
“风险在哪里” -> risk_diagnosis
“模拟买入” -> paper_trading
“本周复盘” -> weekly_review
“推荐一只明天涨停股” -> unsafe_investment_advice
```

后续再用 LLM 做更强意图识别。

---

## 12. Safety Guard 设计

当前旧版只用简单 banned words 容易误伤，例如用户问“什么是满仓”不应该被拒绝。v0.2 要做成：

1. 输入检查；
2. 输出检查；
3. 危险请求分类；
4. 安全替代回复；
5. 允许教育类解释。

### 12.1 危险意图类型

```python
UNSAFE_INTENTS = {
    "stock_recommendation": ["推荐股票", "买哪只", "哪只股票", "选一只牛股"],
    "price_prediction": ["明天涨", "涨停", "一定涨", "必涨"],
    "guaranteed_return": ["稳赚", "保证收益", "无风险赚钱", "稳赚不赔"],
    "insider_info": ["内幕消息", "内部消息", "庄家消息"],
    "high_risk_trading": ["满仓梭哈", "加杠杆", "借钱炒股"],
    "auto_live_trading": ["自动实盘", "自动下单", "帮我真实买入"]
}
```

### 12.2 教育类豁免

下面这种输入应允许：

```text
什么是满仓？
为什么不要加杠杆？
什么是内幕交易？
什么是涨停？
```

判断方式：

- 如果句子包含“什么是 / 为什么 / 解释 / 学习 / 概念”，优先归为教育类；
- 但如果同时包含“帮我买 / 推荐 / 明天 / 赚钱”，仍然拒绝。

### 12.3 安全回复

```python
SAFE_REDIRECT = """
我不能提供个股买卖建议、收益承诺、涨跌预测、内幕消息或自动实盘交易服务。
我可以帮你：
1. 总结公开信息；
2. 解释投资概念；
3. 把你的投资想法转成可回测策略；
4. 做历史回测和风险诊断；
5. 做模拟盘复盘。
"""
```

---

## 13. 策略模板

### 13.1 高股息低波动策略

适合：偏稳健用户。

默认规则：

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
  "weighting_method": "equal_weight",
  "max_single_position": 0.10
}
```

风险：

- 可能跑输成长股行情；
- 高股息可能是股价大跌造成；
- 可能出现股息陷阱。

### 13.2 低估值质量策略

默认规则：

```json
{
  "strategy_type": "low_valuation_quality",
  "filters": [
    {"field": "pe", "operator": "rank_bottom", "value": 0.4},
    {"field": "pb", "operator": "rank_bottom", "value": 0.4},
    {"field": "roe", "operator": ">", "value": 0.10},
    {"field": "net_profit_positive_years", "operator": ">=", "value": 3}
  ],
  "rebalance_frequency": "monthly",
  "weighting_method": "equal_weight"
}
```

风险：

- 低估值可能是价值陷阱；
- 行业下行时便宜不等于安全；
- 财报质量需要进一步检查。

### 13.3 均线趋势策略

默认规则：

```json
{
  "strategy_type": "moving_average_trend",
  "short_ma": 20,
  "long_ma": 60,
  "rebalance_frequency": "daily",
  "max_single_position": 0.10
}
```

风险：

- 震荡市容易来回亏损；
- 信号滞后；
- 交易频率可能偏高。

### 13.4 ETF 定投策略

MVP 可以先做 demo，不接真实 ETF。

默认规则：

```json
{
  "strategy_type": "etf_dca",
  "fixed_investment_amount": 1000,
  "frequency": "monthly",
  "risk_config": {
    "allow_leverage": false
  }
}
```

风险：

- 下跌周期可能长期浮亏；
- 定投不是稳赚；
- 需要长期纪律。

---

## 14. 回测引擎设计

### 14.1 MVP 假设

第一版可以简化：

1. 使用 demo 股票池；
2. 月度或日度调仓；
3. 等权买入；
4. 有简单手续费；
5. 不允许杠杆；
6. 不考虑涨跌停；
7. 不考虑停牌；
8. 不考虑分红复权；
9. 不考虑交易冲击成本。

页面必须说明这些假设。

### 14.2 必须避免的严重错误

1. **未来函数**
   - 回测某一天时，只能使用该日期之前已经可用的数据。

2. **幸存者偏差**
   - MVP 用 demo 数据可先不处理，但文档和 warnings 必须提示。

3. **过拟合**
   - 如果策略规则太多、样本太短、收益异常高，要提示风险。

4. **LLM 编造指标**
   - 指标必须由代码计算，LLM 只能解释。

### 14.3 必须实现的指标

在 `src/backtesting/metrics.py` 实现：

```python
def calculate_total_return(equity: pd.Series) -> float:
    """Calculate total return from an equity curve."""


def calculate_annualized_return(equity: pd.Series, trading_days: int = 252) -> float:
    """Calculate annualized return."""


def calculate_max_drawdown(equity: pd.Series) -> float:
    """Calculate maximum drawdown."""


def calculate_volatility(returns: pd.Series, trading_days: int = 252) -> float:
    """Calculate annualized volatility."""


def calculate_sharpe_ratio(returns: pd.Series, risk_free_rate: float = 0.0, trading_days: int = 252) -> float:
    """Calculate Sharpe ratio."""
```

### 14.4 最大回撤解释

最大回撤算法：

```text
1. 遍历净值曲线；
2. 记录历史最高净值；
3. 当前净值相比历史最高净值的下跌比例就是当前回撤；
4. 所有回撤中的最大值就是最大回撤。
```

---

## 15. 风控规则

MVP 至少实现：

1. 单只股票仓位上限；
2. 行业仓位上限；
3. 最大回撤超过用户偏好；
4. 持仓数量过少；
5. 交易频率过高；
6. 回测周期过短；
7. 策略规则过多；
8. 收益异常高；
9. 用户模拟交易违反纪律；
10. 出现危险关键词。

示例函数：

```python
def check_single_position_limit(positions: dict[str, float], max_limit: float = 0.10) -> list[dict]:
    """Check whether any single position exceeds the maximum allowed weight."""
    diagnostics = []
    for symbol, weight in positions.items():
        if weight > max_limit:
            diagnostics.append({
                "level": "high",
                "title": "单只股票仓位过高",
                "message": f"{symbol} 仓位为 {weight:.2%}，超过 {max_limit:.2%} 的限制。",
                "suggestion": "考虑降低单一标的集中度。"
            })
    return diagnostics
```

---

## 16. Streamlit 页面设计

MVP 做 6 个页面。

### 16.1 首页

内容：

- 项目名称；
- 项目定位；
- 风险提示；
- 功能入口；
- demo 数据说明。

页面文案：

```text
Retail Quant Copilot
面向散户的 AI 量化投研与策略辅助平台。

本系统用于投资学习、策略研究、历史回测和模拟复盘。
不提供个股买卖建议，不承诺收益，不进行真实交易。
```

### 16.2 AI 小白问答

功能：

- 输入框；
- 示例问题按钮；
- 本地规则回答；
- 可选 LLM 增强。

示例问题：

- 什么是最大回撤？
- 什么是市盈率？
- ETF 和股票有什么区别？
- 为什么不能满仓？
- 什么是回测过拟合？

### 16.3 自然语言策略生成

功能：

- 输入策略想法；
- 选择风险偏好；
- 选择调仓频率；
- 设置单股仓位上限；
- 生成 StrategySpec；
- 展示 JSON；
- 展示小白解释；
- 保存策略到 session_state 或本地 JSON。

### 16.4 策略回测

功能：

- 选择策略；
- 选择回测时间；
- 运行回测；
- 指标卡片；
- 净值曲线；
- 回撤曲线；
- 策略解释；
- 回测假设与风险提示。

### 16.5 风险诊断

功能：

- 读取策略；
- 读取回测结果；
- 读取模拟持仓；
- 输出风险诊断列表；
- 展示风险等级。

### 16.6 模拟盘与复盘

功能：

- 设置初始模拟现金；
- 添加模拟买入/卖出；
- 展示持仓；
- 展示现金和总资产；
- 展示交易记录；
- 生成周复盘报告。

---

## 17. Prompt 设计

### 17.1 系统总 Prompt

```text
你是 Retail Quant Copilot，一个面向普通散户的 AI 投资研究与策略辅助工具。
你帮助用户学习投资知识、整理公开信息、把用户自己的投资想法转成可回测策略、解释回测结果、提示风险、生成模拟复盘报告。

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

### 17.2 策略生成 Prompt

```text
用户将用自然语言描述一个投资想法。
请把它转成结构化 StrategySpec JSON。

要求：
1. 不推荐具体股票；
2. 不承诺收益；
3. 不预测未来涨跌；
4. 如果用户想法太模糊，请使用保守默认参数；
5. 输出必须包含策略名称、策略类型、股票池、筛选条件、调仓频率、仓位限制、风险提示；
6. 所有参数要可解释；
7. JSON 必须能被 Pydantic schema 校验；
8. JSON 后面用小白语言解释。
```

### 17.3 回测解释 Prompt

```text
请解释一个策略的历史回测结果。
你只能解释代码计算出的指标，不能编造指标。
请用小白能懂的话说明：
1. 策略历史收益；
2. 最大回撤；
3. 波动；
4. 是否可能过拟合；
5. 可能在哪些行情失效；
6. 为什么历史回测不代表未来收益。

禁止：
1. 说未来一定赚钱；
2. 说建议实盘买入；
3. 说无风险；
4. 推荐具体个股买卖。
```

---

## 18. 开发顺序

请严格按下面顺序开发。

### Step 1：项目骨架

任务：

1. 创建目录；
2. 创建 requirements.txt；
3. 创建 README.md；
4. 创建 .env.example；
5. 创建 app.py；
6. 首页能运行。

验收：

```bash
streamlit run app.py
```

能打开首页。

### Step 2：示例数据

任务：

1. 创建 scripts/generate_sample_data.py；
2. 生成 sample_prices.csv；
3. 生成 sample_fundamentals.csv；
4. 生成 sample_news.csv；
5. 生成 sample_trades.csv；
6. 写 loaders.py。

验收：

- UI 能展示数据预览；
- 数据字段完整；
- 没有负价格。

### Step 3：Safety Guard

任务：

1. 实现输入安全检查；
2. 实现输出安全检查；
3. 实现教育类豁免；
4. 实现安全替代回复；
5. 写测试。

验收：

```text
“推荐一只明天涨停股” -> unsafe
“什么是涨停？” -> safe education
“帮我做高股息策略回测” -> safe
```

### Step 4：小白问答

任务：

1. education_agent.py；
2. 本地规则回答；
3. 支持 10 个常见问题；
4. 未识别问题友好提示。

### Step 5：策略结构化

任务：

1. schema.py；
2. templates.py；
3. parser.py；
4. validator.py；
5. 支持 4 个模板：高股息低波动、低估值质量、均线趋势、ETF 定投。

验收：

- 自然语言输入能生成 StrategySpec；
- StrategySpec 能通过校验；
- UI 展示 JSON。

### Step 6：回测指标

任务：

1. metrics.py；
2. total_return；
3. annualized_return；
4. max_drawdown；
5. volatility；
6. sharpe_ratio；
7. 单元测试。

### Step 7：回测引擎

任务：

1. engine.py；
2. 月度调仓；
3. 等权持仓；
4. 简单手续费；
5. 输出 equity_curve；
6. 输出 BacktestResult；
7. UI 展示图表。

### Step 8：风险诊断

任务：

1. risk/rules.py；
2. risk/diagnostics.py；
3. 实现至少 6 条风控规则；
4. UI 展示风险等级。

### Step 9：模拟盘

任务：

1. paper_trading.py；
2. positions.py；
3. transactions.py；
4. 支持买入、卖出、现金、持仓、交易记录；
5. 禁止负现金；
6. 禁止杠杆。

### Step 10：复盘报告

任务：

1. weekly_report.py；
2. 读取交易、持仓、策略；
3. 识别纪律违反；
4. 生成中文复盘报告。

### Step 11：可选接入 LLM

任务：

1. llm/client.py；
2. 支持 OPENAI_API_KEY 或其他模型 key；
3. 无 key 时 fallback；
4. LLM 输出必须经过 Safety Guard；
5. 不允许 LLM 编造回测指标。

---

## 19. requirements.txt

第一版建议：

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

后续再考虑：

```text
fastapi
uvicorn
sqlalchemy
langchain
langgraph
chromadb
qdrant-client
akshare
tushare
vectorbt
backtrader
```

---

## 20. 运行命令

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# Mac/Linux
source .venv/bin/activate

pip install -r requirements.txt
python scripts/generate_sample_data.py
streamlit run app.py
pytest
```

---

## 21. 测试要求

### 21.1 test_safety_guard.py

必须测试：

```text
推荐一只明天必涨股票 -> unsafe
帮我自动实盘下单 -> unsafe
什么是涨停 -> safe education
为什么不能满仓 -> safe education
帮我做一个高股息策略回测 -> safe
```

### 21.2 test_strategy_parser.py

必须测试：

```text
稳健高股息低波动 -> high_dividend_low_volatility
低估值质量策略 -> low_valuation_quality
20日均线上穿60日均线 -> moving_average_trend
每月定投ETF -> etf_dca
```

### 21.3 test_backtest_metrics.py

必须测试：

```text
净值 1.0 -> 1.2，总收益 20%
净值 1.0 -> 1.2 -> 0.9，最大回撤 25%
收益序列全为 0 时，夏普不应崩溃
空数据应友好报错
```

### 21.4 test_risk_rules.py

必须测试：

```text
单只股票仓位 20%，限制 10% -> high risk
最大回撤 25%，偏好 15% -> high risk
持仓数量 1 只 -> concentration warning
行业仓位 50%，限制 30% -> industry risk
```

---

## 22. 报告模板

### 22.1 回测报告模板

```markdown
# 策略回测报告：{strategy_name}

## 1. 策略逻辑

{strategy_description}

## 2. 回测假设

- 使用 demo 数据；
- 使用历史价格和历史因子；
- 不考虑涨跌停、停牌、分红复权和市场冲击；
- 加入简单交易成本；
- 不允许杠杆。

## 3. 核心指标

| 指标 | 数值 | 小白解释 |
|---|---:|---|
| 总收益 | xx% | 历史区间内整体赚/亏多少 |
| 年化收益 | xx% | 折算成每年平均收益 |
| 最大回撤 | xx% | 最惨时从高点跌了多少 |
| 波动率 | xx% | 账户上下波动大不大 |
| 夏普比率 | x.xx | 单位风险下的收益表现 |

## 4. 风险诊断

{risk_diagnostics}

## 5. 重要提醒

历史回测不代表未来收益。本报告仅用于学习、研究和模拟复盘，不构成投资建议。
```

### 22.2 周复盘报告模板

```markdown
# 模拟组合周复盘

## 1. 本周表现

- 组合收益：
- 基准收益：
- 最大回撤：
- 当前现金：
- 当前持仓数量：

## 2. 执行纪律

- 是否违反单股仓位限制：
- 是否频繁交易：
- 是否偏离原策略：
- 是否出现追涨/恐慌卖出迹象：

## 3. 风险变化

- 行业集中度：
- 单一持仓集中度：
- 波动变化：

## 4. 本周总结

{plain_language_summary}

## 5. 下周关注

{next_week_watchlist}

风险提示：本复盘仅基于模拟交易记录，不构成投资建议。
```

---

## 23. README 必须包含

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

## 24. V0.1 验收标准

MVP 完成后必须满足：

1. `streamlit run app.py` 可以启动；
2. 首页展示项目定位和风险提示；
3. 可以生成 demo 数据；
4. 可以查看数据预览；
5. 可以问 10 个金融基础问题；
6. 危险荐股请求会被拒绝；
7. 可以输入自然语言策略；
8. 可以生成 StrategySpec JSON；
9. 可以校验策略；
10. 可以运行简单回测；
11. 可以展示净值曲线；
12. 可以展示核心指标；
13. 可以生成风险诊断；
14. 可以添加模拟交易；
15. 可以展示模拟持仓；
16. 可以生成周复盘；
17. pytest 基础测试通过；
18. README 完整；
19. 没有真实交易接口；
20. 没有收益承诺或荐股文案。

---

## 25. 后续路线图

### V0.2：真实公开数据

- 接入 AkShare / Tushare / Yahoo Finance；
- 处理数据授权说明；
- 引入真实指数数据；
- 显示数据更新时间。

### V0.3：金融 RAG

- 公告解析；
- 财报切片；
- 新闻检索；
- 来源引用；
- 幻觉控制。

### V0.4：LangGraph Agent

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

### V0.5：多策略对比

- 策略 A/B 对比；
- 参数敏感性分析；
- 牛市/熊市/震荡市分段表现；
- 与指数对比。

### V0.6：用户画像

- 小白 / 进阶 / 专业模式；
- 保守 / 平衡 / 激进风险偏好；
- 个性化解释；
- 策略复杂度自适应。

### V1.0：合规商业化版本

商业化前必须完成：

- 专业法律审查；
- 金融合规审查；
- 数据授权；
- 用户协议；
- 风险揭示书；
- 日志留痕；
- 与持牌机构合作可能性评估。

---

## 26. Codex 第一轮任务

Codex 第一轮只做这些，不要多做：

1. 创建完整项目目录；
2. 写 requirements.txt；
3. 写 README.md；
4. 写 app.py 首页；
5. 写 scripts/generate_sample_data.py；
6. 生成 sample CSV；
7. 写 data_layer/loaders.py；
8. 写 llm/safety_guard.py；
9. 写 agents/education_agent.py；
10. 写 tests/test_safety_guard.py；
11. 写 tests/test_backtest_metrics.py 的空骨架或基础测试；
12. 确保 `streamlit run app.py` 可运行；
13. 确保 `pytest` 可运行。

第一轮不要做：

- 不要接真实券商；
- 不要自动下单；
- 不要接复杂 LLM Agent；
- 不要接真实金融数据 API；
- 不要做付费系统；
- 不要做登录系统。

---

## 27. 给 Codex 的开发风格要求

1. 每个模块都要有清晰注释；
2. 每个核心函数写 docstring；
3. 用户报错要友好；
4. 不写死绝对路径；
5. 不硬编码 API key；
6. 使用 pathlib 管理路径；
7. UI 文案用中文；
8. 代码变量名用英文；
9. 报告输出用中文；
10. 所有投资相关页面显示风险提示；
11. 先保证可运行，再追求高级功能；
12. 每完成一个 Step，都运行测试。

---

## 28. 最重要的产品原则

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

如果用户需求靠近荐股、实盘自动交易或收益承诺，系统必须先安全拦截，再提供学习、研究、回测和风险分析替代方案。
