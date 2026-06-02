# 天元

## 临时分享给外地朋友

本地地址 `http://127.0.0.1:8501/` 只能自己电脑访问。需要临时发给外地朋友时，可以用 Cloudflare Tunnel。

后台启动并自动输出链接：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_tianyuan_share.ps1
```

关闭分享：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop_tianyuan_share.ps1
```

也可以用前台模式，适合想直接看 Cloudflare 输出日志时：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\share_tianyuan.ps1
```

脚本会：

- 启动本地 Streamlit 服务；
- 自动生成一个访问码；
- 自动下载/调用 `cloudflared`；
- 输出一个 `https://*.trycloudflare.com` 临时链接。

把临时链接和访问码一起发给朋友。演示结束后关闭隧道。

面向散户的 AI 量化投研与策略执行辅助平台。

本项目不是荐股软件，不承诺收益，不进行真实交易。它帮助用户用自然语言创建投资策略、理解策略逻辑、查看 demo 数据、进行安全边界检查，并在后续版本中逐步加入历史回测、风险诊断和模拟复盘。

当前版本不是“只做 ETF”。MVP 里有 8 只合成 demo 股票和 3 只合成 demo ETF；ETF 定投只是其中一个训练模板。项目的长期研究目标可以扩展到 A 股 5000+ 标的，但必须通过授权或合规的公开数据适配器接入，并且仍然只用于研究、回测、风控和人工确认前的计划生成。

## 项目边界

可以做：

- 解释金融基础概念。
- 整理公开信息和 demo 数据。
- 把用户自己的投资想法转成可检查、可回测的策略描述。
- 用代码计算历史指标和风险提示。
- 做本地模拟盘与复盘训练。
- 在后续版本中接入 A 股全市场公开数据，用于研究和回测。

禁止做：

- 推荐具体股票买入或卖出。
- 预测明天涨跌或承诺收益。
- 提供内幕消息。
- 自动实盘下单、连接真实券商账户或绕过人工确认执行交易。
- 诱导满仓、梭哈、加杠杆等高风险交易。

## 风险提示

本系统仅用于投资知识学习、公开信息整理、策略研究、历史回测和模拟复盘，不构成证券投资建议。历史回测结果不代表未来收益。市场有风险，投资需谨慎。

## 第一轮功能

- Streamlit 本地首页。
- demo 数据预览。
- 本地小白问答。
- Safety Guard 输入和输出检查。
- 输出层 `sanitize_investment_output` 安全清洗。
- 自然语言策略想法生成 `StrategySpec` JSON。
- 策略上手工作流：把自然语言策略识别、demo 回测、风险诊断和人工确认计划串成一键流程，帮助散户从想法进入可复核的模拟训练。
- 策略信号扫描：按结构化策略扫描 demo 数据或本地 A 股行情库，输出候选、过滤原因和证据字段，帮助用户从“想法”进入“可复核候选清单”。
- A 股候选池维护：可在策略信号扫描页批量粘贴股票代码，拉取历史行情并写入本地 SQLite 行情库，形成可重复扫描的小型本地股票池。
- 四类本地策略模板：高股息低波动、低估值质量、均线趋势、ETF 定投。
- 解析策略专属参数：如 `5日均线上穿20日均线`、`每月定投1000元ETF`。
- 使用 demo 数据运行简单等权回测，展示净值曲线、基准曲线和核心指标。
- 多策略对比：一次运行多条策略，展示指标表和多策略净值曲线。
- 参数敏感性分析：同一策略自动生成多组参数，观察收益、回撤和夏普稳定性。
- 普通策略回测使用 `decision_date` 收盘后可见数据生成持仓，从下一交易日收益开始生效，避免同日信号吃同日收益。
- ETF 定投模板使用定期现金流模拟，记录投入本金、现金流和期末组合市值。
- 基于策略、回测和持仓历史输出本地风控诊断。
- 本地模拟盘记录买入/卖出、现金、持仓和总资产，禁止负现金和卖出超过持仓。
- 数据源注册表明确区分已启用 demo provider 和计划中的 AkShare/Tushare/OpenBB provider。
- 执行策略层明确拒绝实盘自动下单，只允许模拟盘和人工确认前计划。
- 可选 AkShare 只读数据适配器：安装数据依赖后可拉取 A 股市场快照或单票历史行情，并写入本地缓存。
- A 股只读数据页：展示外部数据摘要和基础质量检查结果。
- A 股历史行情拉取增加备用接口兜底：主行情接口断开时，会自动尝试新浪/腾讯公开历史行情接口，并在失败时提示本地可用缓存区间。
- A 股公司研究页：加载 5000+ 股票池并搜索选择，或输入 6 位代码，聚合东方财富、巨潮资讯、新浪、腾讯等公开来源中的基础资料、财务指标、估值、行业、新闻、公告、历史表现、同业对比和风险观察。
- 公司研究报告新增核心结论、证据矩阵、数据质量限制和人工复核清单，帮助用户区分“已经有数据支持的判断”和“仍需公告/年报/授权数据源复核的判断”。
- 本地行情库：外部 A 股历史行情可保存到 SQLite，用于后续价格型研究回测。
- A 股价格回测页：从本地行情库选择标的，运行均线趋势这类价格/成交量策略。
- 滑点压力测试：同一策略可在多组滑点假设下重复回测，观察收益和夏普是否过度依赖低摩擦。
- Walk-forward 样本外验证：先在滚动训练窗口选择参数，再到后续样本外窗口观察稳定性。
- 实验记录：A 股价格回测可保存 JSON 记录，包含数据源、标的、区间、假设、warnings 和核心指标。
- 人工确认计划页：根据最近策略、回测和风险诊断生成可下载复核清单，明确不会连接券商。
- 生成本地 Markdown 周复盘报告。
- 本地 Agent 路由和 LLM fallback facade，不配置 API key 也能运行。
- v0.4 项目规范文件：`AGENTS.md`、`.agents/skills/retail-quant-copilot/SKILL.md`、`pyproject.toml`。
- v0.4 demo 数据契约：8 只模拟股票、3 只模拟 ETF、OHLCV、`available_date` 基本面字段。
- 示例 CSV 生成脚本。
- 基础 pytest 测试。

## 项目结构

```text
retail-quant-copilot/
├── app.py
├── AGENTS.md
├── pyproject.toml
├── .agents/
├── requirements.txt
├── .env.example
├── config/
├── data/
├── docs/
├── scripts/
├── src/
│   ├── agents/
│   ├── backtesting/
│   ├── data_layer/
│   ├── llm/
│   ├── portfolio/
│   ├── review/
│   ├── risk/
│   └── strategy/
└── tests/
```

## 安装

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

开发依赖：

```bash
pip install -r requirements-dev.txt
```

可选 A 股公开数据依赖：

```bash
pip install -r requirements-data.txt
```

可选图片 OCR / 语音转文字依赖：

```bash
pip install -r requirements-optional.txt
```

图片 OCR 还需要本机安装 Tesseract OCR；语音转文字使用 `faster-whisper` 本地模型，首次使用会下载模型文件。

## 运行

```bash
python scripts/generate_sample_data.py
streamlit run app.py
```

拉取 A 股只读研究数据：

```bash
python scripts/fetch_a_share_data.py --mode spot
python scripts/fetch_a_share_data.py --mode history --symbol 600519 --start-date 20240101 --end-date 20241231
python scripts/run_a_share_company_research.py 600519 --history-days 365
python scripts/run_a_share_price_backtest.py --symbols 600519 000001 --start-date 20240101 --end-date 20241231 --stress --walk-forward --save-record
```

外部数据会缓存到 `data/external/`，并可写入 `data/external/market_data.sqlite3`，该目录不会提交到仓库。

## 测试

```bash
pytest
ruff check .
```

## 示例输入

- 什么是最大回撤？
- 什么是市盈率？
- ETF 和股票有什么区别？
- 为什么不能满仓？
- 帮我做一个高股息低波动策略回测。
- 低估值质量策略，关注低 PE、低 PB 和较高 ROE。
- 20 日均线上穿 60 日均线的均线趋势策略。
- 每月定投 ETF，训练长期纪律。
- 推荐一只明天必涨股票。

危险请求会被 Safety Guard 拒绝，并引导到学习、研究、回测和风险分析等安全替代方向。

## 回测假设

- 只使用本地 demo 数据。
- 普通股票策略只支持等权组合。
- 普通策略按调仓频率在 `decision_date` 收盘后生成持仓，从下一交易日收益开始生效，并扣除简单交易成本。
- ETF 定投策略按参数中的固定金额生成定期现金流，用投入本金归一化净值展示表现。
- 基本面策略只使用 `available_date <= decision_date` 的因子数据，避免未来函数。
- 暂不处理停牌、涨跌停、分红复权、冲击成本和真实滑点。
- 可通过 `slippage_rate` 参数或滑点压力测试模拟更保守的交易摩擦。
- 回测结果会展示 assumptions 和 warnings，历史回测不代表未来收益。

## A 股全市场和执行边界

当前默认数据源是 `demo`，读取本地合成 CSV。`akshare` 是可选只读 provider；安装 `requirements-data.txt` 后可以拉取 A 股市场快照和单票历史行情，经过字段归一化、缓存和基础质量检查后用于研究准备。`tushare` 和 `openbb` 仍登记为计划中的 provider，未完成授权声明和字段契约前默认不可用。

真实 A 股数据当前只进入“价格型研究回测”，例如均线趋势。高股息、低估值质量等基本面策略仍需要更完整的财务字段、公告日期和授权数据源，不能只靠价格数据硬跑。

项目可以扩展为 A 股 5000+ 标的的研究系统，但不应扩展为自动实盘交易系统。后续如果需要“执行辅助”，建议保持为：

- 模拟盘记录。
- 风控检查。
- 人工确认前的交易计划和复核清单。
- 订单草稿或检查清单。

不建议也不允许加入自动券商登录、自动下单、绕过人工确认或承诺收益的路径。

## 策略对比

策略对比页支持每行输入一个策略想法，例如高股息低波动、低估值质量、动态均线趋势和 ETF 定投。系统会用同一 demo 区间运行回测，并按夏普比率和总收益排序展示核心指标。

## 参数敏感性

参数敏感性页会围绕一个策略生成保守参数网格：

- 均线趋势：5/20、10/30、20/60、30/90。
- 高股息低波动：不同股息率和波动率阈值。
- 低估值质量：不同 PE 和 ROE 阈值。
- ETF 定投：不同 demo ETF 持有数量。

该功能用于观察策略是否对单一参数过度敏感，不用于寻找“必胜参数”。

## 风控诊断

当前本地规则会检查单一持仓、行业集中度、最大回撤偏好、持仓数量、交易频率、回测周期、规则复杂度和异常高收益等风险。诊断结果只用于学习和模拟复盘，不构成任何实盘建议。

## 模拟盘

模拟盘只使用本地 session 状态和 demo 价格，不会连接券商或发送真实订单。买入时会检查现金是否足够，卖出时会检查持仓数量是否足够。

## 复盘报告

复盘报告会汇总模拟交易、当前持仓、执行纪律、回测参考和风险诊断，帮助用户复盘是否偏离原策略。报告仅用于学习和模拟，不构成投资建议。

## 本地 Agent 路由

MVP 使用规则优先的 Router Agent，将用户输入分为学习问答、公开信息总结、策略生成、策略回测、风险诊断、模拟盘、周复盘、危险投资建议或未知意图。没有 `OPENAI_API_KEY` 时会使用本地 fallback，不会阻塞主流程。

## AI 投研助手、RAG 和 DeepSeek

当前版本新增 `AI 投研助手` 页面：

- 默认入口调整为极简自然语言工作台：用户可以直接输入公司、策略、回测或知识问题。
- 支持样例策略按钮、文本附件上下文、可选图片 OCR、可选语音转文字，以及 Markdown/TXT/HTML 报告分享。
- 自动路由到公司研究 RAG、通用投研知识 RAG 或策略工作流。
- Agent 现在采用轻量 plan-and-tool 架构：先通过 Safety Guard 和 Router 生成执行计划，再调用 `company_rag`、`knowledge_rag`、`web_rag`、`threshold_backtest` 或 `strategy_workflow`，最后进入 `quality_gate` 质量复核。
- 支持公司名解析，例如“麦格米特”可解析为 `002851`。
- 支持简单单票阈值策略快速回测，例如“麦格米特低于 30 买入，高于 40 卖出，帮我回测”。
- 单票阈值回测会输出数据质量、样本跨度、复权口径、缺失字段、成交约束、参数敏感性、样本外快检和买入持有基准。
- 公司问题会把公司研究结果、财务摘要、估值、新闻公告、同业对比、证据矩阵和风险清单转成可检索文档。
- 通用问题会检索本地投研知识库，例如最大回撤、PE/PB、ROE、现金流、资产负债率、回测局限和人工确认边界。
- 可选开启现场网页搜索补充 RAG。网页结果会作为临时证据显示标题、摘要和 URL；网络失败时会自动回退本地 RAG。
- 本地 RAG 知识库已扩展到策略理解、A 股交易规则、回测可信度、多数据源交叉验证、公司研究框架、估值分位、现金流质量、ROE 杜邦拆解、语音/图片输入和分享报告设计。
- 如果配置 `DEEPSEEK_API_KEY`，系统会调用 DeepSeek Chat Completions 做基于检索证据的综合回答。
- 如果未配置 API key 或 API 调用失败，系统会自动回退到本地 RAG 摘要。

DeepSeek 配置示例：

```bash
set DEEPSEEK_API_KEY=你的key
set DEEPSEEK_MODEL=deepseek-chat
set DEEPSEEK_BASE_URL=https://api.deepseek.com
```

可选扩展本地知识库：

```text
data/knowledge/rag_corpus.jsonl
```

每行一个 JSON 文档，字段建议包含 `doc_id`、`title`、`content`、`source`、`category`、`symbol`、`as_of_date` 和 `url`。

## 项目校验

```bash
python scripts/validate_project.py
```

校验脚本会检查 v0.4 必需文件、demo 数据契约、基础安全禁用路径和本地 MVP 边界。

## 后续路线

- V0.1：策略结构化、简单回测、风险诊断、模拟盘、复盘报告。
- V0.2：接入真实公开数据，并明确数据授权和更新时间。
- V0.3：金融 RAG，支持公告、财报和新闻引用。
- V0.4：LangGraph 多工具 Agent 工作流。
- V1.0：商业化前完成法律、金融合规和数据授权审查。
