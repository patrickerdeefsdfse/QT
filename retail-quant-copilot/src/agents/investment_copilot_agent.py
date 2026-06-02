"""Higher-level investing copilot with a small plan-and-tool architecture."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import pandas as pd

from src.agents.router_agent import IntentClassification, classify_intent
from src.backtesting.threshold_strategy import (
    PriceThresholdBacktestResult,
    parse_price_threshold_strategy,
    run_price_threshold_backtest,
)
from src.data_layer.store import MarketDataStore
from src.data_layer.providers.akshare_provider import (
    AkShareDataFetchError,
    AkShareDataProvider,
    AkShareProviderNotConfigured,
)
from config.settings import EXTERNAL_DATA_DIR
from src.llm.safety_guard import check_user_input
from src.rag.company_rag import answer_company_question, answer_with_rag
from src.rag.schema import RetrievedDocument
from src.rag.web_rag import answer_with_web_rag
from src.research.symbol_resolver import resolve_a_share_mention
from src.workflow.strategy_workflow import build_strategy_workflow


_A_SHARE_SYMBOL_RE = re.compile(r"(?<!\d)(?:sh|sz)?(\d{6})(?!\d)", re.IGNORECASE)

AgentTarget = Literal[
    "blocked",
    "clarification",
    "company_rag",
    "threshold_backtest",
    "strategy_workflow",
    "web_rag",
    "knowledge_rag",
]


@dataclass(frozen=True)
class AgentToolSpec:
    """One callable capability exposed to the copilot planner."""

    name: str
    description: str
    evidence_policy: str


@dataclass
class AgentPlan:
    """Transparent execution plan."""

    target: AgentTarget
    reason: str
    tools: list[str] = field(default_factory=list)
    symbol: str | None = None
    use_web: bool = False


@dataclass
class AgentStep:
    """One transparent agent step."""

    name: str
    status: str
    detail: str


@dataclass
class InvestmentCopilotResult:
    """Result returned by the automatic copilot agent."""

    user_input: str
    route: IntentClassification
    answer: str
    plan: AgentPlan
    steps: list[AgentStep] = field(default_factory=list)
    retrieved_documents: list[RetrievedDocument] = field(default_factory=list)
    payload: dict[str, Any] = field(default_factory=dict)
    used_llm: bool = False
    provider: str = "local"
    warnings: list[str] = field(default_factory=list)

    def step_rows(self) -> list[dict[str, str]]:
        """Return UI-friendly step rows."""
        return [step.__dict__ for step in self.steps]

    def plan_rows(self) -> list[dict[str, str]]:
        """Return UI-friendly plan rows."""
        return [
            {"项目": "目标", "结果": self.plan.target},
            {"项目": "原因", "结果": self.plan.reason},
            {"项目": "工具", "结果": " -> ".join(self.plan.tools)},
            {"项目": "股票代码", "结果": self.plan.symbol or ""},
            {"项目": "网页增强", "结果": "开启" if self.plan.use_web else "关闭"},
        ]

    def evidence_rows(self) -> list[dict[str, Any]]:
        """Return UI-friendly evidence rows."""
        return [
            {
                "title": document.title,
                "category": document.category,
                "source": document.source,
                "symbol": document.symbol or "",
                "score": document.score,
                "as_of_date": document.as_of_date or "",
                "url": document.url or document.metadata.get("url", ""),
                "content": document.content[:260],
            }
            for document in self.retrieved_documents
        ]


TOOL_REGISTRY: dict[str, AgentToolSpec] = {
    "safety_guard": AgentToolSpec(
        name="safety_guard",
        description="检查荐股、收益承诺、内幕消息、杠杆和实盘自动交易请求。",
        evidence_policy="任何工具执行前必须通过。",
    ),
    "intent_router": AgentToolSpec(
        name="intent_router",
        description="识别学习、研究、策略、回测、风控等用户意图。",
        evidence_policy="输出意图和置信度。",
    ),
    "company_rag": AgentToolSpec(
        name="company_rag",
        description="基于公司研究管线、公告新闻、财务估值、同业和证据矩阵回答。",
        evidence_policy="回答必须带结构化证据。",
    ),
    "web_rag": AgentToolSpec(
        name="web_rag",
        description="现场搜索网页，提取标题、摘要和 URL 作为临时证据。",
        evidence_policy="网页证据必须显示 URL，且提示需要打开原文核验。",
    ),
    "knowledge_rag": AgentToolSpec(
        name="knowledge_rag",
        description="检索本地投研知识库。",
        evidence_policy="回答投资知识和方法论问题。",
    ),
    "strategy_workflow": AgentToolSpec(
        name="strategy_workflow",
        description="生成策略、回测、风险诊断和人工确认计划。",
        evidence_policy="输出结构化策略和风险提醒，不给实盘建议。",
    ),
    "threshold_backtest": AgentToolSpec(
        name="threshold_backtest",
        description="把单票价格阈值想法转成快速历史回测。",
        evidence_policy="仅做历史模拟，提示缺少卖出阈值、交易成本和真实成交限制。",
    ),
    "clarification": AgentToolSpec(
        name="clarification",
        description="当用户目标太模糊时，先提出少量澄清问题并给出可点击样例。",
        evidence_policy="不编造策略，不强行给买卖结论。",
    ),
    "quality_gate": AgentToolSpec(
        name="quality_gate",
        description="检查回答是否包含证据、数据可信度、回测假设、局限和下一步复核。",
        evidence_policy="所有面向用户的结果都必须经过质量复核。",
    ),
}


def _tools(*names: str) -> list[str]:
    """Attach the quality gate to every non-blocked tool plan."""
    return [*names, "quality_gate"]


def extract_a_share_symbol(text: str) -> str | None:
    """Extract the first six-digit A-share symbol from text."""
    resolution = resolve_a_share_mention(text)
    if resolution:
        return resolution.symbol
    match = _A_SHARE_SYMBOL_RE.search(text or "")
    return match.group(1) if match else None


def _has_any(text: str, keywords: list[str]) -> bool:
    lowered = (text or "").lower()
    return any(keyword.lower() in lowered for keyword in keywords)


def _is_company_research_request(text: str, route: IntentClassification) -> bool:
    """Return whether the request should use company RAG."""
    keywords = ["公司", "个股", "财务", "估值", "公告", "新闻", "同业", "主营", "风险", "研究", "分析"]
    return bool(extract_a_share_symbol(text)) and (
        route.intent in {"research_summary", "unknown", "education_question"}
        or _has_any(text, keywords)
    )


def _needs_fresh_web(text: str) -> bool:
    """Detect requests that benefit from live web evidence."""
    fresh_keywords = [
        "最新",
        "最近",
        "今天",
        "昨日",
        "全网",
        "搜索",
        "现场",
        "实时",
        "刚刚",
        "新闻",
        "公告",
        "监管",
        "问询函",
        "处罚",
        "减持",
        "诉讼",
    ]
    return _has_any(text, fresh_keywords)


def _looks_like_threshold_strategy(text: str) -> bool:
    """Detect single-stock threshold strategy wording."""
    has_threshold = _has_any(text, ["低于", "跌破", "小于", "高于", "超过", "涨到"])
    has_action = _has_any(text, ["买入", "卖出", "止盈", "止损", "交易", "回测"])
    return has_threshold and has_action


def _needs_clarification(text: str, route: IntentClassification, symbol: str | None) -> bool:
    """Detect inputs that should ask a follow-up question before running tools."""
    cleaned = re.sub(r"\s+", "", text or "")
    vague_strategy = route.intent == "strategy_generation" and len(cleaned) <= 12
    vague_stock = _has_any(text, ["分析一下", "看看", "怎么样"]) and not symbol and len(cleaned) <= 18
    vague_backtest = route.intent == "strategy_backtest" and not symbol and not _has_any(
        text, ["高股息", "低估值", "均线", "ETF", "定投", "低波动", "质量"]
    )
    return vague_strategy or vague_stock or vague_backtest


def _clarification_answer(text: str) -> str:
    """Return a beginner-friendly clarification prompt."""
    return (
        "我还需要多一点信息，才能把你的想法转成可回测的策略。\n\n"
        "你可以直接补充下面任意一种：\n\n"
        "1. 单票阈值策略：`麦格米特低于 30 买入，高于 40 卖出，帮我回测`\n"
        "2. 选股策略：`帮我做一个保守的低估值质量策略，最多持有 6 只，每月调仓`\n"
        "3. 趋势策略：`20 日均线上穿 60 日均线，每周检查一次`\n"
        "4. 公司研究：`分析 002851 的主营业务、财务质量、估值和风险`\n\n"
        "如果你不确定策略，我建议先从“低估值质量”或“均线趋势”两个样例里选一个。"
    )


def build_agent_plan(
    text: str,
    route: IntentClassification,
    *,
    allow_web: bool = False,
) -> AgentPlan:
    """Plan which tools should answer the request."""
    symbol = extract_a_share_symbol(text)
    use_web = allow_web or _needs_fresh_web(text)
    if _needs_clarification(text, route, symbol):
        return AgentPlan(
            target="clarification",
            reason="用户表达较短或缺少关键参数，需要先追问。",
            tools=_tools("safety_guard", "intent_router", "clarification"),
            symbol=symbol,
            use_web=False,
        )
    if _looks_like_threshold_strategy(text) and symbol:
        return AgentPlan(
            target="threshold_backtest",
            reason="检测到单票价格阈值策略意图。",
            tools=_tools("safety_guard", "intent_router", "threshold_backtest"),
            symbol=symbol,
            use_web=False,
        )
    if _is_company_research_request(text, route):
        tools = ["safety_guard", "intent_router", "company_rag"]
        if use_web:
            tools.append("web_rag")
        return AgentPlan(
            target="company_rag",
            reason="检测到 A 股代码和公司研究意图。",
            tools=_tools(*tools),
            symbol=symbol,
            use_web=use_web,
        )
    if route.intent in {"strategy_generation", "strategy_backtest"}:
        return AgentPlan(
            target="strategy_workflow",
            reason="检测到策略生成或回测意图。",
            tools=_tools("safety_guard", "intent_router", "strategy_workflow"),
            use_web=False,
        )
    if use_web:
        return AgentPlan(
            target="web_rag",
            reason="用户请求包含时效性或网页搜索线索。",
            tools=_tools("safety_guard", "intent_router", "web_rag", "knowledge_rag"),
            symbol=symbol,
            use_web=True,
        )
    return AgentPlan(
        target="knowledge_rag",
        reason="未检测到明确公司代码或策略请求，使用本地知识 RAG。",
        tools=_tools("safety_guard", "intent_router", "knowledge_rag"),
        symbol=symbol,
        use_web=False,
    )


def _merge_answers(primary: str, secondary: str) -> str:
    """Merge local and web evidence summaries without hiding provenance."""
    return f"{primary}\n\n---\n\n现场网页补充：\n\n{secondary}"


def _quality_gate_result(result: InvestmentCopilotResult) -> InvestmentCopilotResult:
    """Add a final quality review so users see what is strong and what needs checking."""
    findings: list[str] = []
    score = 100
    payload = result.payload if isinstance(result.payload, dict) else {}
    has_metrics = bool(payload.get("metrics") or payload.get("backtest_metrics"))
    has_data_quality = bool(payload.get("data_quality"))
    has_beginner_summary = bool(payload.get("beginner_result"))
    has_evidence = bool(result.retrieved_documents)

    if result.plan.target in {"company_rag", "web_rag", "knowledge_rag"} and not has_evidence:
        findings.append("缺少可展示 RAG 证据，需要补充本地知识、公司资料或网页搜索。")
        score -= 25
    if result.plan.target == "threshold_backtest":
        if not has_metrics:
            findings.append("未形成回测指标，说明策略参数或行情数据仍不完整。")
            score -= 35
        if not has_data_quality:
            findings.append("未形成数据可信度说明，需要补充行情来源、复权和样本跨度。")
            score -= 20
    if result.plan.target == "strategy_workflow" and not payload:
        findings.append("策略工作流没有结构化载荷，需要复核策略解析结果。")
        score -= 25
    if not result.warnings:
        findings.append("没有额外局限提示；仍默认适用投资风险声明。")
    if has_metrics and not has_beginner_summary:
        findings.append("有回测指标但缺少小白摘要，建议补一句话结论和下一步复核。")
        score -= 10

    score = max(0, min(100, score))
    status = "通过" if score >= 80 else "需复核"
    detail = f"质量评分 {score}/100；" + ("；".join(findings[:3]) if findings else "证据、指标和局限说明较完整。")
    result.steps.append(AgentStep("质量复核", status, detail))
    result.payload = dict(payload)
    result.payload["quality_gate"] = {
        "score": score,
        "status": status,
        "findings": findings,
        "has_evidence": has_evidence,
        "has_metrics": has_metrics,
        "has_data_quality": has_data_quality,
        "requires_human_review": result.plan.target != "blocked",
    }
    return result


def _market_db_mtime() -> float:
    """Return market-data db mtime for cache invalidation."""
    db_path = EXTERNAL_DATA_DIR / "market_data.sqlite3"
    return Path(db_path).stat().st_mtime if db_path.exists() else 0.0


@lru_cache(maxsize=128)
def _load_symbol_prices_cached(symbol: str, db_mtime: float) -> pd.DataFrame:
    """Load local prices with mtime-based cache invalidation."""
    _ = db_mtime
    return MarketDataStore().load_prices(symbols=[symbol])


def _load_or_fetch_symbol_prices(symbol: str) -> tuple[pd.DataFrame, list[str]]:
    """Load prices locally, then try a public-data refresh if the local store is empty."""
    prices = _load_symbol_prices_cached(symbol, _market_db_mtime()).copy()
    if not prices.empty:
        return prices, []

    warnings: list[str] = []
    try:
        end_date = pd.Timestamp.today().strftime("%Y%m%d")
        fetched = AkShareDataProvider().stock_history(
            symbol,
            start_date="20100101",
            end_date=end_date,
            adjust="qfq",
            refresh=False,
        )
        if fetched.empty:
            warnings.append("本地行情缺失，公开行情接口也暂未返回可用历史价格。")
            return prices, warnings

        rows = MarketDataStore().upsert_prices(fetched)
        _load_symbol_prices_cached.cache_clear()
        refreshed = _load_symbol_prices_cached(symbol, _market_db_mtime()).copy()
        warnings.append(f"本地行情缺失，已自动尝试从公开行情接口补齐 {rows} 行历史价格。")
        return refreshed, warnings
    except (AkShareProviderNotConfigured, AkShareDataFetchError) as exc:
        warnings.append(f"本地行情缺失，自动补齐失败：{exc}")
    except Exception as exc:  # pragma: no cover - external data libraries can fail in many ways.
        warnings.append(f"本地行情缺失，自动补齐遇到异常：{exc}")
    return prices, warnings


def _available_price_bounds(prices: pd.DataFrame) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    """Return available min/max price dates."""
    if prices.empty or "date" not in prices.columns:
        return None, None
    dates = pd.to_datetime(prices["date"], errors="coerce").dropna()
    if dates.empty:
        return None, None
    return dates.min(), dates.max()


def _parse_year_count(text: str) -> int | None:
    """Parse Arabic or common Chinese year counts from phrases like 近三年."""
    match = re.search(r"(?:近|最近|过去)\s*(\d{1,2}|一|二|两|三|四|五|六|七|八|九|十)\s*年", text or "")
    if not match:
        return None
    token = match.group(1)
    if token.isdigit():
        return int(token)
    return {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}.get(token)


def _parse_date_token(token: str, *, is_end: bool = False) -> str | None:
    """Parse a loose date token into ISO date text."""
    cleaned = (token or "").strip()
    cleaned = cleaned.replace("年", "-").replace("月", "-").replace("日", "")
    cleaned = cleaned.replace("/", "-").replace(".", "-")
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    if re.fullmatch(r"(?:19|20)\d{2}", cleaned):
        return f"{cleaned}-12-31" if is_end else f"{cleaned}-01-01"
    if re.fullmatch(r"(?:19|20)\d{2}-\d{1,2}", cleaned):
        parsed = pd.to_datetime(cleaned + "-01", errors="coerce")
        if pd.isna(parsed):
            return None
        if is_end:
            parsed = parsed + pd.offsets.MonthEnd(0)
        return parsed.date().isoformat()
    if re.fullmatch(r"(?:19|20)\d{6}", cleaned):
        parsed = pd.to_datetime(cleaned, format="%Y%m%d", errors="coerce")
    else:
        parsed = pd.to_datetime(cleaned, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed.date().isoformat()


def _parse_backtest_window(text: str, prices: pd.DataFrame) -> dict[str, Any]:
    """Infer an optional backtest window from natural language."""
    available_start, available_end = _available_price_bounds(prices)
    window: dict[str, Any] = {
        "requested_start_date": None,
        "requested_end_date": None,
        "source": "available_history",
        "description": "使用本地可用的完整历史区间",
    }
    if available_start is not None:
        window["available_start_date"] = available_start.date().isoformat()
    if available_end is not None:
        window["available_end_date"] = available_end.date().isoformat()

    normalized = (text or "").replace("—", "到").replace("－", "到").replace("~", "到")
    token = r"(?:19|20)\d{2}(?:[./\-年]\d{1,2}(?:[./\-月]\d{1,2}日?)?)?"
    range_match = re.search(fr"({token})\s*(?:到|至|--)\s*({token})", normalized)
    year_dash_match = re.search(r"((?:19|20)\d{2})\s*-\s*((?:19|20)\d{2})(?!\d)", normalized)
    if range_match:
        start = _parse_date_token(range_match.group(1), is_end=False)
        end = _parse_date_token(range_match.group(2), is_end=True)
        if start and end:
            window.update(
                {
                    "requested_start_date": start,
                    "requested_end_date": end,
                    "source": "user_text",
                    "description": f"按用户指定区间 {start} 至 {end}",
                }
            )
            return window
    if year_dash_match:
        start = _parse_date_token(year_dash_match.group(1), is_end=False)
        end = _parse_date_token(year_dash_match.group(2), is_end=True)
        if start and end:
            window.update(
                {
                    "requested_start_date": start,
                    "requested_end_date": end,
                    "source": "user_text",
                    "description": f"按用户指定区间 {start} 至 {end}",
                }
            )
            return window

    years = _parse_year_count(normalized)
    if years and available_end is not None:
        start_ts = available_end - pd.DateOffset(years=years)
        start = start_ts.date().isoformat()
        end = available_end.date().isoformat()
        window.update(
            {
                "requested_start_date": start,
                "requested_end_date": end,
                "source": "recent_years",
                "description": f"按可用行情末日回看近 {years} 年：{start} 至 {end}",
            }
        )
    elif "今年" in normalized and available_end is not None:
        start = f"{available_end.year}-01-01"
        end = available_end.date().isoformat()
        window.update(
            {
                "requested_start_date": start,
                "requested_end_date": end,
                "source": "this_year",
                "description": f"按今年区间 {start} 至 {end}",
            }
        )
    elif "去年" in normalized and available_end is not None:
        year = available_end.year - 1
        window.update(
            {
                "requested_start_date": f"{year}-01-01",
                "requested_end_date": f"{year}-12-31",
                "source": "last_year",
                "description": f"按去年区间 {year}-01-01 至 {year}-12-31",
            }
        )
    return window


def _buy_rule_text(spec: Any) -> str:
    """Describe buy thresholds for beginner-facing output."""
    if spec.buy_above is not None and spec.buy_below is not None:
        return f"收盘价在 {spec.buy_above:.2f} 到 {spec.buy_below:.2f} 之间"
    if spec.buy_below is not None:
        return f"收盘价低于或等于 {spec.buy_below:.2f}"
    if spec.buy_above is not None:
        return f"收盘价高于或等于 {spec.buy_above:.2f}"
    return "未识别到买入阈值"


def _threshold_risk_level(result: PriceThresholdBacktestResult) -> str:
    """Return a beginner-friendly risk level for a threshold backtest."""
    if result.data_quality.get("quality_score", 100) < 70:
        return "数据可信度不足：历史样本或数据源质量不够，先不要根据这次回测下判断"
    if result.execution_quality.get("execution_rate", 1.0) < 0.8:
        return "成交约束偏强：部分信号在停牌、涨跌停或无成交量约束下无法成交，需要先复核执行可行性"
    if result.trade_count == 0:
        return "无交易：历史区间内没有触发买入，暂时不能评价规则有效性"
    if result.max_drawdown >= 0.45:
        return "高风险：历史最大回撤很大，普通用户需要先降低仓位或继续改规则"
    if result.max_drawdown >= 0.25 or result.sharpe_ratio < 0.5:
        return "中高风险：收益和波动不够稳定，需要做参数敏感性和样本外验证"
    if result.total_return > 0 and result.sharpe_ratio >= 1.0:
        return "相对稳健：历史表现较好，但仍需要验证滑点、停牌和未来样本"
    return "需复核：历史表现一般，建议先调整规则再观察"


def _threshold_one_line(result: PriceThresholdBacktestResult) -> str:
    """Summarize the backtest in one plain sentence."""
    benchmark_gap = result.total_return - result.benchmark_return
    if result.trade_count == 0:
        return "这条规则在当前历史区间没有真正触发交易，不能直接判断好坏。"
    if result.data_quality.get("quality_score", 100) < 70:
        return "这次回测可以作为试算，但数据可信度不足，还不能作为正式策略判断。"
    if result.execution_quality.get("rejected_signals", 0) > 0:
        return "这条规则有历史交易信号被停牌、涨跌停或无成交量约束拦截，收益结果已经按更保守的未成交口径处理。"
    if result.total_return > 0 and result.max_drawdown >= 0.35:
        return "历史收益为正，但中途回撤很深，说明规则可能能抓到机会，也可能让用户承受很大波动。"
    if result.total_return > 0 and benchmark_gap < 0:
        return "策略历史收益为正，但没有跑赢同区间买入持有，说明择时规则价值还需要复核。"
    if result.total_return > 0:
        return "这条规则在当前历史区间收益为正，但还不能代表未来会赚钱。"
    return "这条规则在当前历史区间没有跑赢成本和波动考验，暂不适合作为自动化执行规则。"


def _threshold_next_steps(result: PriceThresholdBacktestResult) -> list[str]:
    """Return concrete follow-up checks for a retail user."""
    steps = [
        "把买入区间和卖出阈值上下浮动 5%-10%，看结果是否仍然稳定。",
        "加入最大持有期、止损线或单笔仓位上限，避免一次信号占用全部资金。",
        "用更长历史区间和样本外区间复核，不只看一次回测结果。",
    ]
    if result.max_drawdown >= 0.35:
        steps.insert(0, "优先处理最大回撤过大的问题，否则即使历史收益为正也很难长期坚持。")
    if result.trade_count <= 2:
        steps.append("交易次数较少，样本太小，建议换更多股票或更长区间验证。")
    if result.total_return < result.benchmark_return:
        steps.append("和买入持有基准相比没有优势，建议复核这条规则是否真的有择时价值。")
    if result.execution_quality.get("rejected_signals", 0) > 0:
        steps.append("打开成交失败记录，逐条检查是否发生在停牌、涨停买入或跌停卖出附近。")
    return steps[:5]


def _threshold_data_label(result: PriceThresholdBacktestResult) -> str:
    """Describe data credibility for the user."""
    quality = result.data_quality
    real_ratio = float(quality.get("real_data_ratio", 0.0))
    source_text = "、".join(result.data_sources) if result.data_sources else "未标注"
    adjust_text = "、".join(quality.get("adjusts", [])) or "未标注"
    real_text = "真实公开行情" if real_ratio >= 0.99 else f"真实行情占比 {real_ratio:.0%}"
    return (
        f"{real_text}；来源：{source_text}；复权：{adjust_text}；"
        f"样本：{result.data_rows} 个交易日，约 {quality.get('coverage_years', 0):.1f} 年；"
        f"质量评分：{quality.get('quality_score', 0)}/100；"
        f"{quality.get('credibility_label', '可信度待复核')}"
    )


def _threshold_execution_label(result: PriceThresholdBacktestResult) -> str:
    """Describe execution quality for the user."""
    quality = result.execution_quality
    return (
        f"识别信号 {quality.get('total_signals', 0)} 个，实际成交 {quality.get('executed_trades', 0)} 笔，"
        f"约束拦截 {quality.get('rejected_signals', 0)} 个；"
        f"成交率 {float(quality.get('execution_rate', 1.0)):.2%}；"
        f"涨停日 {quality.get('limit_up_days', 0)} 天，跌停日 {quality.get('limit_down_days', 0)} 天，"
        f"停牌/无成交量 {quality.get('suspended_days', 0)} 天"
    )


def _scale_threshold(value: float | None, scale: float) -> float | None:
    """Scale a price threshold while keeping None intact."""
    if value is None:
        return None
    return max(0.01, round(float(value) * scale, 4))


def _scale_threshold_spec(
    spec: Any,
    *,
    buy_scale: float = 1.0,
    sell_scale: float = 1.0,
) -> Any:
    """Create a slightly perturbed threshold spec."""
    return type(spec)(
        buy_below=_scale_threshold(spec.buy_below, buy_scale),
        buy_above=_scale_threshold(spec.buy_above, buy_scale),
        sell_above=_scale_threshold(spec.sell_above, sell_scale),
    )


def _threshold_result_row(label: str, result: PriceThresholdBacktestResult) -> dict[str, Any]:
    """Compress a backtest result for UI/report tables."""
    return {
        "场景": label,
        "区间": f"{result.start_date} 至 {result.end_date}",
        "总收益": result.total_return,
        "最大回撤": result.max_drawdown,
        "夏普": result.sharpe_ratio,
        "交易次数": result.trade_count,
        "买入持有": result.benchmark_return,
        "相对基准": result.total_return - result.benchmark_return,
        "成交率": result.execution_quality.get("execution_rate", 1.0),
    }


def _run_threshold_sensitivity(
    prices: pd.DataFrame,
    *,
    symbol: str,
    spec: Any,
    start_date: str | None,
    end_date: str | None,
) -> dict[str, Any]:
    """Run a compact parameter sensitivity check."""
    scenarios = [
        ("原始参数", 1.00, 1.00),
        ("整体下移 5%", 0.95, 0.95),
        ("整体上移 5%", 1.05, 1.05),
        ("更保守：买入低 5% / 卖出高 5%", 0.95, 1.05),
        ("更积极：买入高 5% / 卖出低 5%", 1.05, 0.95),
    ]
    rows: list[dict[str, Any]] = []
    seen: set[tuple[float | None, float | None, float | None]] = set()
    warnings: list[str] = []
    for label, buy_scale, sell_scale in scenarios:
        candidate = _scale_threshold_spec(spec, buy_scale=buy_scale, sell_scale=sell_scale)
        key = (candidate.buy_below, candidate.buy_above, candidate.sell_above)
        if key in seen:
            continue
        seen.add(key)
        try:
            result = run_price_threshold_backtest(
                prices,
                symbol=symbol,
                spec=candidate,
                start_date=start_date,
                end_date=end_date,
            )
        except ValueError as exc:
            warnings.append(f"{label} 未能完成：{exc}")
            continue
        row = _threshold_result_row(label, result)
        row.update(
            {
                "买入下限": candidate.buy_above,
                "买入上限": candidate.buy_below,
                "卖出阈值": candidate.sell_above,
            }
        )
        rows.append(row)

    positive_count = sum(1 for row in rows if float(row["总收益"]) > 0)
    outperform_count = sum(1 for row in rows if float(row["相对基准"]) > 0)
    worst_return = min((float(row["总收益"]) for row in rows), default=0.0)
    best_return = max((float(row["总收益"]) for row in rows), default=0.0)
    worst_drawdown = max((float(row["最大回撤"]) for row in rows), default=0.0)
    scenario_count = len(rows)
    if scenario_count == 0:
        conclusion = "参数敏感性未能运行，需先补齐数据或放宽区间。"
    elif positive_count >= max(1, int(scenario_count * 0.6)) and worst_drawdown < 0.45:
        conclusion = "参数扰动后多数场景仍能维持正收益，但仍需结合样本外结果复核。"
    elif positive_count == 0:
        conclusion = "参数扰动后没有场景获得正收益，当前规则稳定性较弱。"
    else:
        conclusion = "参数变化会明显影响结果，当前规则可能依赖单一阈值。"
    return {
        "rows": rows,
        "summary": {
            "scenario_count": scenario_count,
            "positive_count": positive_count,
            "outperform_count": outperform_count,
            "worst_return": worst_return,
            "best_return": best_return,
            "worst_drawdown": worst_drawdown,
            "conclusion": conclusion,
        },
        "warnings": warnings,
    }


def _price_window_dates(
    prices: pd.DataFrame,
    *,
    start_date: str | None,
    end_date: str | None,
) -> pd.Series:
    """Return sorted unique dates after the requested window."""
    dates = pd.to_datetime(prices.get("date", pd.Series(dtype=str)), errors="coerce").dropna()
    if start_date:
        dates = dates[dates >= pd.to_datetime(start_date)]
    if end_date:
        dates = dates[dates <= pd.to_datetime(end_date)]
    return pd.Series(sorted(dates.dt.normalize().unique()))


def _run_threshold_sample_split(
    prices: pd.DataFrame,
    *,
    symbol: str,
    spec: Any,
    start_date: str | None,
    end_date: str | None,
) -> dict[str, Any]:
    """Run a simple train/test split to avoid judging only by one full-period result."""
    dates = _price_window_dates(prices, start_date=start_date, end_date=end_date)
    if len(dates) < 240:
        return {
            "available": False,
            "reason": "样本少于约 1 年交易日，暂不做样本外拆分。",
            "rows": [],
        }
    split_index = max(120, min(len(dates) - 60, int(len(dates) * 0.7)))
    if split_index >= len(dates) - 1:
        return {
            "available": False,
            "reason": "样本外区间太短，暂不做样本外拆分。",
            "rows": [],
        }
    train_start = dates.iloc[0].date().isoformat()
    train_end = dates.iloc[split_index - 1].date().isoformat()
    test_start = dates.iloc[split_index].date().isoformat()
    test_end = dates.iloc[-1].date().isoformat()
    try:
        train = run_price_threshold_backtest(
            prices,
            symbol=symbol,
            spec=spec,
            start_date=train_start,
            end_date=train_end,
        )
        test = run_price_threshold_backtest(
            prices,
            symbol=symbol,
            spec=spec,
            start_date=test_start,
            end_date=test_end,
        )
    except ValueError as exc:
        return {"available": False, "reason": str(exc), "rows": []}

    rows = [
        _threshold_result_row("训练段 70%", train),
        _threshold_result_row("样本外 30%", test),
    ]
    test_return = float(rows[1]["总收益"])
    train_return = float(rows[0]["总收益"])
    if test_return > 0 and train_return > 0:
        conclusion = "训练段和样本外段均为正收益，规则没有只在前半段有效。"
    elif train_return > 0 and test_return <= 0:
        conclusion = "训练段为正但样本外转弱，需要警惕过拟合或市场环境变化。"
    else:
        conclusion = "训练段表现也不强，当前规则需要重新设计或加入更多风控。"
    return {
        "available": True,
        "rows": rows,
        "summary": {
            "train_start": train_start,
            "train_end": train_end,
            "test_start": test_start,
            "test_end": test_end,
            "train_total_return": train.total_return,
            "test_total_return": test.total_return,
            "test_max_drawdown": test.max_drawdown,
            "conclusion": conclusion,
        },
    }


def _build_threshold_robustness(
    prices: pd.DataFrame,
    *,
    symbol: str,
    spec: Any,
    start_date: str | None,
    end_date: str | None,
) -> dict[str, Any]:
    """Build sensitivity and out-of-sample checks for a threshold strategy."""
    sensitivity = _run_threshold_sensitivity(
        prices,
        symbol=symbol,
        spec=spec,
        start_date=start_date,
        end_date=end_date,
    )
    sample_split = _run_threshold_sample_split(
        prices,
        symbol=symbol,
        spec=spec,
        start_date=start_date,
        end_date=end_date,
    )
    scenario_count = int(sensitivity["summary"].get("scenario_count", 0))
    positive_ratio = (
        float(sensitivity["summary"].get("positive_count", 0)) / scenario_count
        if scenario_count
        else 0.0
    )
    outperform_ratio = (
        float(sensitivity["summary"].get("outperform_count", 0)) / scenario_count
        if scenario_count
        else 0.0
    )
    drawdown_penalty = min(35.0, float(sensitivity["summary"].get("worst_drawdown", 0.0)) * 70)
    score = 45 * positive_ratio + 25 * outperform_ratio + 30 - drawdown_penalty
    if sample_split.get("available"):
        test_return = float(sample_split.get("summary", {}).get("test_total_return", 0.0))
        score += 10 if test_return > 0 else -15
    score = int(max(0, min(100, round(score))))
    if score >= 75:
        label = "较稳健"
    elif score >= 55:
        label = "可继续复核"
    else:
        label = "稳定性不足"
    return {
        "robustness_score": score,
        "robustness_label": label,
        "sensitivity": sensitivity,
        "sample_split": sample_split,
    }


def _threshold_robustness_text(robustness: dict[str, Any]) -> str:
    """Render robustness checks into compact Markdown."""
    sensitivity_summary = robustness.get("sensitivity", {}).get("summary", {})
    sample_summary = robustness.get("sample_split", {}).get("summary", {})
    lines = [
        f"- 稳健性评分：{robustness.get('robustness_score', 0)}/100，{robustness.get('robustness_label', '暂无')}",
        f"- 参数敏感性：{sensitivity_summary.get('conclusion', '暂无结论')}",
    ]
    if robustness.get("sample_split", {}).get("available"):
        lines.append(f"- 样本外快检：{sample_summary.get('conclusion', '暂无结论')}")
    else:
        lines.append(f"- 样本外快检：{robustness.get('sample_split', {}).get('reason', '暂无样本外拆分')}")
    return "\n".join(lines)


def _threshold_backtest_answer(text: str, symbol: str) -> tuple[str, dict[str, Any], list[str]]:
    """Run or explain a single-stock threshold backtest."""
    started = perf_counter()
    spec = parse_price_threshold_strategy(text)
    if spec is None:
        return (
            "我识别到你想做单票价格阈值策略，但还缺少明确数字。\n\n"
            "你可以这样说：`麦格米特低于 30 买入，高于 40 卖出，帮我回测`。\n\n"
            "我需要至少一个买入阈值；如果没有卖出阈值，会按买入后持有到区间结束做历史模拟。",
            {},
            ["缺少明确买入阈值，未运行回测。"],
        )
    prices, load_warnings = _load_or_fetch_symbol_prices(symbol)
    if prices.empty:
        return (
            f"已识别股票代码 {symbol} 和阈值策略，但本地行情库里没有这只股票的历史价格。\n\n"
            "系统已经尝试自动补齐公开行情，但仍未拿到可用数据。你可以稍后重试，或在 `A 股只读数据` 页面手动更新该股票行情。",
            {
                "symbol": symbol,
                "buy_below": spec.buy_below,
                "buy_above": spec.buy_above,
                "sell_above": spec.sell_above,
            },
            [*load_warnings, "本地行情库缺少该股票价格数据。"],
        )
    date_window = _parse_backtest_window(text, prices)
    start_date = date_window.get("requested_start_date")
    end_date = date_window.get("requested_end_date")
    try:
        result = run_price_threshold_backtest(
            prices,
            symbol=symbol,
            spec=spec,
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as exc:
        return (
            f"已识别股票代码 {symbol} 和阈值策略，但回测区间无法运行：{exc}\n\n"
            "你可以换一个更宽的历史区间，例如 `2020 到 2025`，或先在数据页补齐这只股票的历史行情。",
            {
                "symbol": symbol,
                "buy_below": spec.buy_below,
                "buy_above": spec.buy_above,
                "sell_above": spec.sell_above,
                "date_window": date_window,
            },
            [*load_warnings, str(exc)],
        )
    robustness = _build_threshold_robustness(
        prices,
        symbol=symbol,
        spec=spec,
        start_date=start_date,
        end_date=end_date,
    )
    elapsed_ms = int((perf_counter() - started) * 1000)
    sell_text = f"{result.sell_above:.2f}" if result.sell_above is not None else "未设置，持有到区间结束"
    risk_level = _threshold_risk_level(result)
    one_line = _threshold_one_line(result)
    next_steps = _threshold_next_steps(result)
    if robustness.get("robustness_label") == "稳定性不足":
        next_steps.insert(0, "先不要只看单次收益，优先处理参数扰动或样本外转弱的问题。")
        next_steps = next_steps[:5]
    data_label = _threshold_data_label(result)
    execution_label = _threshold_execution_label(result)
    win_rate_text = f"{result.win_rate:.2%}" if result.win_rate is not None else "暂无已完成买卖闭环"
    strategy_interpretation = {
        "策略类型": "单票价格阈值/区间策略",
        "标的": symbol,
        "买入规则": _buy_rule_text(spec),
        "卖出规则": sell_text,
        "回测口径": "使用日线收盘价触发，全仓买入/卖出，仅做历史模拟",
        "回测区间": date_window.get("description", "使用本地可用历史区间"),
        "成本假设": "单边交易成本 0.1%，未模拟逐笔盘口冲击",
        "数据口径": data_label,
        "成交约束": result.execution_quality.get("constraint_model", "日线近似成交约束"),
    }
    beginner_result = {
        "一句话结论": one_line,
        "风险等级": risk_level,
        "数据可信度": data_label,
        "成交质量": execution_label,
        "稳健性快检": f"{robustness.get('robustness_score', 0)}/100，{robustness.get('robustness_label', '暂无')}",
        "下一步复核": next_steps,
    }
    answer = (
        "已按你的自然语言策略做快速历史回测。\n\n"
        "#### 我理解的策略\n\n"
        f"- 标的：{symbol}\n"
        f"- 买入：{strategy_interpretation['买入规则']}\n"
        f"- 卖出：{strategy_interpretation['卖出规则']}\n"
        f"- 口径：{strategy_interpretation['回测口径']}\n\n"
        f"- 区间：{strategy_interpretation['回测区间']}\n\n"
        "#### 数据可信度\n\n"
        f"- {data_label}\n"
        f"- 基准：同区间买入并持有 {symbol}\n"
        f"- 重要限制：已用日线近似处理停牌、无成交量、涨停追买和跌停卖出失败，但仍未模拟盘口排队、逐笔冲击和分红税费。\n\n"
        "#### 成交质量\n\n"
        f"- {execution_label}\n"
        f"- 约束口径：{result.execution_quality.get('constraint_model', '日线近似成交约束')}\n\n"
        "#### 稳健性快检\n\n"
        f"{_threshold_robustness_text(robustness)}\n\n"
        "#### 回测结果\n\n"
        f"- 区间：{result.start_date} 至 {result.end_date}\n"
        f"- 历史总收益：{result.total_return:.2%}\n"
        f"- 年化收益：{result.annualized_return:.2%}\n"
        f"- 最大回撤：{result.max_drawdown:.2%}\n"
        f"- 年化波动：{result.volatility:.2%}\n"
        f"- 夏普比率：{result.sharpe_ratio:.2f}\n"
        f"- 买入持有收益：{result.benchmark_return:.2%}\n"
        f"- 相对买入持有：{result.total_return - result.benchmark_return:.2%}\n"
        f"- 交易次数：{result.trade_count}\n"
        f"- 完整交易胜率：{win_rate_text}\n"
        f"- 持仓时间占比：{result.exposure_ratio:.2%}\n"
        f"- 运行耗时：约 {elapsed_ms} 毫秒\n\n"
        "#### 小白结论\n\n"
        f"{one_line}\n\n"
        f"风险判断：{risk_level}\n\n"
        "下一步建议先复核：\n"
        + "\n".join(f"- {item}" for item in next_steps)
    )
    payload = {
        "symbol": result.symbol,
        "buy_below": result.buy_below,
        "buy_above": result.buy_above,
        "sell_above": result.sell_above,
        "elapsed_ms": elapsed_ms,
        "metrics": {
            "total_return": result.total_return,
            "annualized_return": result.annualized_return,
            "max_drawdown": result.max_drawdown,
            "volatility": result.volatility,
            "sharpe_ratio": result.sharpe_ratio,
            "trade_count": result.trade_count,
            "benchmark_return": result.benchmark_return,
            "benchmark_max_drawdown": result.benchmark_max_drawdown,
            "benchmark_sharpe_ratio": result.benchmark_sharpe_ratio,
            "exposure_ratio": result.exposure_ratio,
            "win_rate": result.win_rate,
            "data_quality_score": result.data_quality.get("quality_score", 0),
            "execution_rate": result.execution_quality.get("execution_rate", 1.0),
            "rejected_signal_count": result.execution_quality.get("rejected_signals", 0),
            "limit_up_days": result.execution_quality.get("limit_up_days", 0),
            "limit_down_days": result.execution_quality.get("limit_down_days", 0),
            "suspended_days": result.execution_quality.get("suspended_days", 0),
            "robustness_score": robustness.get("robustness_score", 0),
        },
        "date_window": date_window,
        "trades": result.trades,
        "rejected_signals": result.rejected_signals,
        "equity_curve": result.equity_curve,
        "strategy_interpretation": strategy_interpretation,
        "beginner_result": beginner_result,
        "data_quality": result.data_quality,
        "execution_quality": result.execution_quality,
        "robustness_checks": robustness,
        "assumptions": result.assumptions,
        "data_notes": [*load_warnings, *result.data_quality.get("notes", [])],
    }
    return answer, payload, [*load_warnings, *result.warnings]


def run_investment_copilot(
    text: str,
    *,
    prefer_llm: bool = True,
    refresh_company: bool = False,
    allow_web: bool = False,
) -> InvestmentCopilotResult:
    """Run a controlled multi-tool investing copilot workflow."""
    safety = check_user_input(text)
    route = classify_intent(text)
    if not safety.is_safe:
        plan = AgentPlan(
            target="blocked",
            reason=safety.reason,
            tools=["safety_guard"],
        )
        return _quality_gate_result(InvestmentCopilotResult(
            user_input=text,
            route=route,
            answer=safety.safe_reply or safety.reason,
            plan=plan,
            steps=[AgentStep("安全检查", "拦截", safety.reason)],
            warnings=[safety.reason],
        ))

    plan = build_agent_plan(text, route, allow_web=allow_web)
    steps = [
        AgentStep("安全检查", "通过", "未发现需要拦截的荐股、收益承诺、内幕消息或实盘交易请求。"),
        AgentStep("意图识别", "完成", f"{route.intent}，置信度 {route.confidence:.2f}。"),
        AgentStep("执行计划", "完成", f"{plan.reason} 工具链：{' -> '.join(plan.tools)}"),
    ]

    if plan.target == "clarification":
        steps.append(AgentStep("澄清问题", "完成", "已生成少量追问和可复制样例。"))
        return _quality_gate_result(InvestmentCopilotResult(
            user_input=text,
            route=route,
            answer=_clarification_answer(text),
            plan=plan,
            steps=steps,
            provider="local_clarification",
            warnings=["问题信息不足，尚未运行回测或公司研究。"],
        ))

    if plan.target == "company_rag":
        assert plan.symbol is not None
        company_answer = answer_company_question(
            plan.symbol,
            text,
            refresh=refresh_company,
            prefer_llm=prefer_llm,
        )
        answer = company_answer.answer
        documents = list(company_answer.documents)
        warnings = list(company_answer.warnings)
        provider = company_answer.provider
        used_llm = company_answer.used_llm
        if plan.use_web:
            web_answer = answer_with_web_rag(
                f"{plan.symbol} {text}",
                prefer_llm=prefer_llm,
            )
            answer = _merge_answers(answer, web_answer.answer)
            documents.extend(web_answer.documents)
            warnings.extend(web_answer.warnings)
            provider = f"{provider}+{web_answer.provider}"
            used_llm = used_llm or web_answer.used_llm
        steps.append(
            AgentStep(
                "证据检索",
                "完成",
                f"累计检索到 {len(documents)} 条证据，回答由 {provider} 生成。",
            )
        )
        return _quality_gate_result(InvestmentCopilotResult(
            user_input=text,
            route=route,
            answer=answer,
            plan=plan,
            steps=steps,
            retrieved_documents=documents,
            used_llm=used_llm,
            provider=provider,
            warnings=warnings,
        ))

    if plan.target == "strategy_workflow":
        workflow = build_strategy_workflow(text)
        steps.append(
            AgentStep(
                "策略工作流",
                "完成",
                f"{workflow.strategy.strategy_name}，成熟度 {workflow.readiness_score}/100。",
            )
        )
        answer = (
            f"已自动生成策略工作流：{workflow.strategy.strategy_name}\n\n"
            f"- 策略类型：{workflow.strategy.strategy_type}\n"
            f"- 回测区间：{workflow.backtest.start_date} 至 {workflow.backtest.end_date}\n"
            f"- 总收益：{workflow.backtest.metrics.total_return:.2%}\n"
            f"- 最大回撤：{workflow.backtest.metrics.max_drawdown:.2%}\n"
            f"- 成熟度：{workflow.readiness_score}/100，{workflow.readiness_label}\n\n"
            "下一步建议：\n"
            + "\n".join(f"- {item}" for item in workflow.next_steps[:5])
        )
        return _quality_gate_result(InvestmentCopilotResult(
            user_input=text,
            route=route,
            answer=answer,
            plan=plan,
            steps=steps,
            payload=workflow.to_payload(),
            warnings=workflow.warnings,
        ))

    if plan.target == "threshold_backtest":
        assert plan.symbol is not None
        answer, payload, warnings = _threshold_backtest_answer(text, plan.symbol)
        steps.append(
            AgentStep(
                "阈值回测",
                "完成" if payload else "需要补充",
                f"标的 {plan.symbol}，根据价格阈值规则尝试快速回测。",
            )
        )
        return _quality_gate_result(InvestmentCopilotResult(
            user_input=text,
            route=route,
            answer=answer,
            plan=plan,
            steps=steps,
            payload=payload,
            provider="local_threshold_backtest",
            warnings=warnings,
        ))

    if plan.target == "web_rag":
        rag_answer = answer_with_web_rag(text, prefer_llm=prefer_llm)
    else:
        rag_answer = answer_with_rag(text, prefer_llm=prefer_llm)
    steps.append(
        AgentStep(
            "RAG 检索",
            "完成",
            f"检索到 {len(rag_answer.documents)} 条证据，回答由 {rag_answer.provider} 生成。",
        )
    )
    return _quality_gate_result(InvestmentCopilotResult(
        user_input=text,
        route=route,
        answer=rag_answer.answer,
        plan=plan,
        steps=steps,
        retrieved_documents=rag_answer.documents,
        used_llm=rag_answer.used_llm,
        provider=rag_answer.provider,
        warnings=rag_answer.warnings,
    ))
