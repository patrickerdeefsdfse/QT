"""Structured A-share company research helpers."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from src.backtesting.metrics import (
    calculate_drawdown_curve,
    calculate_max_drawdown,
    calculate_total_return,
    calculate_volatility,
)
from src.data_layer.providers.akshare_provider import AkShareDataProvider


class CompanyResearchResult(BaseModel):
    """Structured company research output for the UI."""

    symbol: str
    name: str = ""
    industry: str = ""
    as_of_date: str
    data_sources: list[str] = Field(default_factory=list)
    business_summary: str
    financial_summary: str
    valuation_summary: str
    industry_summary: str
    historical_summary: str
    news_summary: str
    announcement_summary: str
    executive_summary: list[str] = Field(default_factory=list)
    evidence_matrix: list[dict[str, Any]] = Field(default_factory=list)
    data_quality: dict[str, Any] = Field(default_factory=dict)
    review_checklist: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    valuation: dict[str, Any] = Field(default_factory=dict)
    financial_snapshot: dict[str, Any] = Field(default_factory=dict)
    financial_trends: dict[str, Any] = Field(default_factory=dict)
    capital_structure: dict[str, Any] = Field(default_factory=dict)
    history_metrics: dict[str, Any] = Field(default_factory=dict)
    peer_comparison: dict[str, Any] = Field(default_factory=dict)
    news_topics: dict[str, Any] = Field(default_factory=dict)
    announcement_topics: dict[str, Any] = Field(default_factory=dict)
    scorecard: dict[str, Any] = Field(default_factory=dict)
    report_markdown: str = ""
    tables: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)


SOURCE_DISPLAY_NAMES = {
    "akshare.stock_info_a_code_name": "东方财富 A 股代码表（AkShare 封装）",
    "akshare.stock_zh_a_spot_em": "东方财富实时行情快照（AkShare 封装）",
    "akshare.stock_zh_a_hist": "东方财富历史行情（AkShare 封装）",
    "akshare.stock_zh_a_daily": "新浪历史行情（AkShare 封装）",
    "akshare.stock_zh_a_hist_tx": "腾讯历史行情（AkShare 封装）",
    "akshare.stock_individual_info_em": "东方财富公司资料（AkShare 封装）",
    "akshare.stock_profile_cninfo": "巨潮资讯公司概况（AkShare 封装）",
    "akshare.stock_financial_analysis_indicator": "东方财富财务指标（AkShare 封装）",
    "akshare.stock_news_em": "东方财富个股新闻（AkShare 封装）",
    "akshare.stock_notice_report": "东方财富公告大全（AkShare 封装）",
    "akshare.stock_zh_a_disclosure_report_cninfo": "巨潮资讯信披公告（AkShare 封装）",
    "akshare.stock_board_industry_cons_em": "东方财富行业板块成份（AkShare 封装）",
    "akshare.stock_zh_valuation_comparison_em": "东方财富 F10 同行比较（AkShare 封装）",
}


def _display_source(source: str) -> str:
    """Return a user-facing data source name."""
    return SOURCE_DISPLAY_NAMES.get(source, source)


def normalize_a_share_symbol(symbol: str) -> str:
    """Normalize user input into a six-digit A-share code."""
    normalized = "".join(ch for ch in str(symbol).strip() if ch.isdigit())
    if not normalized:
        raise ValueError("请输入 6 位 A 股股票代码。")
    if len(normalized) > 6:
        normalized = normalized[-6:]
    return normalized.zfill(6)


def _frame_records(frame: pd.DataFrame, limit: int | None = None) -> list[dict[str, Any]]:
    """Convert a DataFrame to JSON-friendly records."""
    if frame.empty:
        return []
    view = frame.head(limit).copy() if limit else frame.copy()
    records = view.where(pd.notna(view), None).to_dict(orient="records")
    return [_json_ready(record) for record in records]


def _json_ready(value: Any) -> Any:
    """Convert pandas/numpy scalar values into JSON-friendly objects."""
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    if isinstance(value, tuple):
        return [_json_ready(item) for item in value]
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(value, "item"):
        try:
            return value.item()
        except ValueError:
            return value
    return value


def _profile_value(profile: pd.DataFrame, candidates: list[str]) -> str:
    """Read the first matching profile item value."""
    if profile.empty or not {"item", "value"}.issubset(profile.columns):
        return ""
    items = profile.copy()
    items["item"] = items["item"].astype(str)
    for candidate in candidates:
        matched = items[items["item"].str.contains(candidate, na=False)]
        if not matched.empty:
            return str(matched.iloc[0]["value"])
    return ""


def _profile_number(profile: pd.DataFrame, candidates: list[str]) -> float | None:
    """Read a numeric company profile value."""
    value = _profile_value(profile, candidates)
    parsed = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    return None if pd.isna(parsed) else float(parsed)


def _format_number(value: Any) -> str:
    """Format numeric values without implying precision that is not present."""
    numeric = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    if pd.isna(numeric):
        return "暂无"
    numeric = float(numeric)
    if abs(numeric) >= 100_000_000:
        return f"{numeric / 100_000_000:.2f} 亿"
    if abs(numeric) >= 10_000:
        return f"{numeric / 10_000:.2f} 万"
    return f"{numeric:.2f}"


def _format_percent(value: Any, *, input_is_percent: bool = False) -> str:
    """Format values as percentages."""
    numeric = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    if pd.isna(numeric):
        return "暂无"
    numeric = float(numeric)
    if not input_is_percent:
        numeric *= 100
    return f"{numeric:.2f}%"


def _extract_spot_row(spot: pd.DataFrame, symbol: str) -> pd.Series | None:
    """Find one symbol in the full A-share spot snapshot."""
    if spot.empty or "symbol" not in spot.columns:
        return None
    matched = spot[spot["symbol"].astype(str).str.zfill(6) == symbol]
    if matched.empty:
        return None
    return matched.iloc[0]


def _build_history_metrics(history: pd.DataFrame) -> dict[str, Any]:
    """Calculate simple historical performance metrics from daily prices."""
    if history.empty or "close" not in history.columns:
        return {}
    frame = history.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    frame = frame.dropna(subset=["date", "close"]).sort_values("date")
    if len(frame) < 2:
        return {}
    equity = pd.Series(frame["close"].values, index=frame["date"])
    returns = equity.pct_change().fillna(0.0)
    drawdown = calculate_drawdown_curve(equity)
    metrics: dict[str, Any] = {
        "start_date": frame["date"].iloc[0].date().isoformat(),
        "end_date": frame["date"].iloc[-1].date().isoformat(),
        "start_close": float(equity.iloc[0]),
        "end_close": float(equity.iloc[-1]),
        "total_return": calculate_total_return(equity),
        "max_drawdown": calculate_max_drawdown(equity),
        "volatility": calculate_volatility(returns),
        "best_day": float(returns.max()),
        "worst_day": float(returns.min()),
        "latest_drawdown": float(drawdown.iloc[-1]),
    }
    for window in [20, 60, 120, 252]:
        if len(equity) > window:
            metrics[f"return_{window}d"] = float(equity.iloc[-1] / equity.iloc[-window - 1] - 1.0)
    for window in [20, 60, 120]:
        if len(equity) >= window:
            metrics[f"ma_{window}"] = float(equity.rolling(window).mean().iloc[-1])
    return metrics


def _latest_close_from_history(history: pd.DataFrame) -> float | None:
    """Return the latest close from a normalized history frame."""
    if history.empty or "close" not in history.columns:
        return None
    frame = history.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    frame = frame.dropna(subset=["date", "close"]).sort_values("date")
    if frame.empty:
        return None
    return float(frame.iloc[-1]["close"])


def _latest_financial_snapshot(financials: pd.DataFrame) -> dict[str, Any]:
    """Extract a compact latest-period financial snapshot."""
    if financials.empty:
        return {}
    latest = financials.iloc[0]
    fields = [
        "report_date",
        "摊薄每股收益(元)",
        "每股净资产_调整后(元)",
        "净资产收益率(%)",
        "销售毛利率(%)",
        "资产负债率(%)",
        "营业收入同比增长率(%)",
        "净利润同比增长率(%)",
        "每股经营性现金流(元)",
    ]
    return _json_ready({field: latest[field] for field in fields if field in latest.index})


def _sum_recent_metric(financials: pd.DataFrame, field: str, periods: int = 4) -> float | None:
    """Sum recent financial rows for a metric such as EPS."""
    if financials.empty or field not in financials.columns:
        return None
    values = pd.to_numeric(financials[field].head(periods), errors="coerce").dropna()
    if values.empty:
        return None
    return float(values.sum())


def _build_capital_structure(profile: pd.DataFrame) -> dict[str, Any]:
    """Build capital and float-share structure from company profile fields."""
    total_shares = _profile_number(profile, ["总股本"])
    float_shares = _profile_number(profile, ["流通股"])
    total_market_cap = _profile_number(profile, ["总市值"])
    float_market_cap = _profile_number(profile, ["流通市值"])
    float_ratio = (
        float_shares / total_shares
        if total_shares is not None and total_shares > 0 and float_shares is not None
        else None
    )
    return _json_ready(
        {
            "total_shares": total_shares,
            "float_shares": float_shares,
            "float_ratio": float_ratio,
            "total_market_cap": total_market_cap,
            "float_market_cap": float_market_cap,
        }
    )


def _enrich_valuation(
    valuation: dict[str, Any],
    *,
    profile: pd.DataFrame,
    financials: pd.DataFrame,
    history: pd.DataFrame,
) -> dict[str, Any]:
    """Fill valuation gaps from profile, latest close, and recent financial rows."""
    enriched = dict(valuation)
    basis: list[str] = []

    profile_close = _profile_number(profile, ["最新"])
    history_close = _latest_close_from_history(history)
    close = _numeric_value(enriched.get("close")) or profile_close or history_close
    if close is not None:
        enriched["close"] = close
        basis.append("价格来自实时快照、公司资料或最近历史收盘价。")

    profile_market_cap = _profile_number(profile, ["总市值"])
    profile_float_market_cap = _profile_number(profile, ["流通市值"])
    if _numeric_value(enriched.get("market_cap")) is None and profile_market_cap is not None:
        enriched["market_cap"] = profile_market_cap
        basis.append("总市值来自公司资料接口。")
    if (
        _numeric_value(enriched.get("float_market_cap")) is None
        and profile_float_market_cap is not None
    ):
        enriched["float_market_cap"] = profile_float_market_cap

    eps_ttm = _sum_recent_metric(financials, "摊薄每股收益(元)", periods=4)
    if eps_ttm is not None:
        enriched["eps_ttm_estimated"] = eps_ttm
    if _numeric_value(enriched.get("pe_ttm")) is None and close is not None and eps_ttm and eps_ttm > 0:
        enriched["pe_ttm"] = close / eps_ttm
        enriched["pe_ttm_is_estimated"] = True
        basis.append("PE(TTM) 使用最近收盘价 / 最近四期摊薄 EPS 合计估算。")

    latest_bps = None
    if not financials.empty and "每股净资产_调整后(元)" in financials.columns:
        latest_bps = _numeric_value(financials.iloc[0].get("每股净资产_调整后(元)"))
    if latest_bps is not None:
        enriched["book_value_per_share"] = latest_bps
    if _numeric_value(enriched.get("pb")) is None and close is not None and latest_bps and latest_bps > 0:
        enriched["pb"] = close / latest_bps
        enriched["pb_is_estimated"] = True
        basis.append("PB 使用最近收盘价 / 最新每股净资产估算。")

    enriched["valuation_basis"] = basis
    return _json_ready(enriched)


def _numeric_value(value: Any) -> float | None:
    """Return a float when a value can be parsed."""
    parsed = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    return None if pd.isna(parsed) else float(parsed)


def _change_text(current: float | None, previous: float | None) -> str:
    """Describe the direction of a metric change."""
    if current is None or previous is None:
        return "暂无"
    delta = current - previous
    if abs(delta) < 1e-9:
        return "基本持平"
    return "改善" if delta > 0 else "走弱"


def _build_financial_trends(financials: pd.DataFrame) -> dict[str, Any]:
    """Build compact multi-period financial trend diagnostics."""
    if financials.empty:
        return {}

    frame = financials.copy()
    if "report_date" in frame.columns:
        frame["report_date"] = frame["report_date"].astype(str)
        frame = frame.sort_values("report_date", ascending=False)
    recent = frame.head(5).copy()
    fields = [
        "净资产收益率(%)",
        "销售毛利率(%)",
        "资产负债率(%)",
        "营业收入同比增长率(%)",
        "净利润同比增长率(%)",
        "每股经营性现金流(元)",
    ]
    trends: dict[str, Any] = {"period_count": int(len(recent))}
    for field in fields:
        if field not in recent.columns:
            continue
        values = pd.to_numeric(recent[field], errors="coerce")
        latest = None if values.empty or pd.isna(values.iloc[0]) else float(values.iloc[0])
        previous = None if len(values) < 2 or pd.isna(values.iloc[1]) else float(values.iloc[1])
        valid_values = values.dropna()
        trends[field] = {
            "latest": latest,
            "previous": previous,
            "change": None if latest is None or previous is None else latest - previous,
            "direction": _change_text(latest, previous),
            "recent_average": float(valid_values.mean()) if not valid_values.empty else None,
        }
    return _json_ready(trends)


def _peer_summary(peers: pd.DataFrame, symbol: str, spot_row: pd.Series | None) -> dict[str, Any]:
    """Build same-industry comparison statistics."""
    if peers.empty:
        return {}
    peer_frame = peers.copy()
    for column in ["pe_ttm", "pb", "market_cap"]:
        if column in peer_frame.columns:
            peer_frame[column] = pd.to_numeric(peer_frame[column], errors="coerce")
    own = peer_frame[peer_frame["symbol"].astype(str).str.zfill(6) == symbol]
    if own.empty and spot_row is not None:
        own_values = {
            "symbol": symbol,
            "name": spot_row.get("name", ""),
            "pe_ttm": spot_row.get("pe_ttm"),
            "pb": spot_row.get("pb"),
            "market_cap": spot_row.get("market_cap"),
        }
    else:
        own_values = own.iloc[0].to_dict() if not own.empty else {}
    return {
        "peer_count": int(len(peer_frame)),
        "median_pe_ttm": float(peer_frame["pe_ttm"].median()) if "pe_ttm" in peer_frame else None,
        "median_pb": float(peer_frame["pb"].median()) if "pb" in peer_frame else None,
        "median_market_cap": (
            float(peer_frame["market_cap"].median()) if "market_cap" in peer_frame else None
        ),
        "own": _json_ready(own_values),
    }


def _rank_percentile(series: pd.Series, value: Any) -> float | None:
    """Return percentile position of value in a peer series."""
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    parsed = _numeric_value(value)
    if parsed is None or numeric.empty:
        return None
    return float((numeric <= parsed).mean())


def _build_peer_comparison(
    peers: pd.DataFrame,
    symbol: str,
    spot_row: pd.Series | None,
) -> dict[str, Any]:
    """Build own-vs-peer valuation and size percentiles."""
    summary = _peer_summary(peers, symbol, spot_row)
    if not summary:
        return {}

    own = summary.get("own", {})
    if not isinstance(own, dict):
        own = {}
    peer_frame = peers.copy()
    for column in ["pe_ttm", "pb", "market_cap", "change_pct"]:
        if column in peer_frame.columns:
            peer_frame[column] = pd.to_numeric(peer_frame[column], errors="coerce")

    pe_percentile = _rank_percentile(peer_frame.get("pe_ttm", pd.Series(dtype=float)), own.get("pe_ttm"))
    pb_percentile = _rank_percentile(peer_frame.get("pb", pd.Series(dtype=float)), own.get("pb"))
    market_cap_percentile = _rank_percentile(
        peer_frame.get("market_cap", pd.Series(dtype=float)),
        own.get("market_cap"),
    )
    labels: list[str] = []
    if pe_percentile is not None:
        labels.append("PE 高于较多同业" if pe_percentile >= 0.75 else "PE 位于同业中低区间")
    if pb_percentile is not None:
        labels.append("PB 高于较多同业" if pb_percentile >= 0.75 else "PB 位于同业中低区间")
    if market_cap_percentile is not None:
        labels.append("市值处于行业较大梯队" if market_cap_percentile >= 0.75 else "市值未处于行业头部")

    comparison = {
        **summary,
        "pe_percentile": pe_percentile,
        "pb_percentile": pb_percentile,
        "market_cap_percentile": market_cap_percentile,
        "labels": labels,
    }
    return _json_ready(comparison)


def _value_from_snapshot(snapshot: dict[str, Any], field: str) -> float | None:
    """Return a numeric field from a financial snapshot."""
    if field not in snapshot:
        return None
    value = pd.to_numeric(pd.Series([snapshot[field]]), errors="coerce").iloc[0]
    return None if pd.isna(value) else float(value)


def _build_risks(
    *,
    valuation: dict[str, Any],
    financial_snapshot: dict[str, Any],
    financial_trends: dict[str, Any],
    history_metrics: dict[str, Any],
    peers: dict[str, Any],
    news_topics: dict[str, Any],
    announcement_topics: dict[str, Any],
    warnings: list[str],
) -> list[str]:
    """Generate rule-based research risk observations."""
    risks: list[str] = [
        "本分析仅整理公开数据和历史指标，不构成证券投资建议，也不预测未来涨跌。"
    ]
    pe = pd.to_numeric(pd.Series([valuation.get("pe_ttm")]), errors="coerce").iloc[0]
    pb = pd.to_numeric(pd.Series([valuation.get("pb")]), errors="coerce").iloc[0]
    if pd.notna(pe) and pe > 50:
        risks.append("动态市盈率较高，需要进一步核实盈利可持续性和估值消化风险。")
    if pd.notna(pb) and pb > 5:
        risks.append("市净率较高，资产定价对成长预期或盈利能力较敏感。")

    roe = _value_from_snapshot(financial_snapshot, "净资产收益率(%)")
    leverage = _value_from_snapshot(financial_snapshot, "资产负债率(%)")
    operating_cashflow = _value_from_snapshot(financial_snapshot, "每股经营性现金流(元)")
    if roe is not None and roe < 5:
        risks.append("最近一期 ROE 偏低，需要关注盈利质量和资本回报。")
    if leverage is not None and leverage > 70:
        risks.append("资产负债率较高，需要关注债务、利息费用和现金流压力。")
    if operating_cashflow is not None and operating_cashflow < 0:
        risks.append("每股经营性现金流为负，需要关注利润与现金流背离。")

    profit_growth = financial_trends.get("净利润同比增长率(%)", {})
    if isinstance(profit_growth, dict):
        latest_profit_growth = profit_growth.get("latest")
        if isinstance(latest_profit_growth, (int, float)) and latest_profit_growth < 0:
            risks.append("最近一期净利润同比增速为负，需要核实行业周期、费用或一次性因素。")

    drawdown = history_metrics.get("max_drawdown")
    volatility = history_metrics.get("volatility")
    if isinstance(drawdown, float) and drawdown > 0.30:
        risks.append("历史最大回撤较大，说明股价波动和持有体验风险较高。")
    if isinstance(volatility, float) and volatility > 0.40:
        risks.append("年化波动率较高，短期价格扰动可能显著。")

    peer_count = peers.get("peer_count")
    if not peer_count:
        risks.append("同业对比数据不足，估值和行业位置需要结合更多数据源复核。")
    sensitive_news = news_topics.get("风险/监管", 0) if news_topics else 0
    sensitive_announcements = announcement_topics.get("风险/监管", 0) if announcement_topics else 0
    if sensitive_news or sensitive_announcements:
        risks.append("近期新闻或公告包含风险/监管类关键词，需要人工打开原文核验。")
    if warnings:
        risks.append("部分数据接口未返回结果，业务、公告或新闻结论需要人工补充核验。")
    return risks


TOPIC_KEYWORDS = {
    "业绩/财报": ["业绩", "财报", "年报", "半年报", "季报", "利润", "收入", "增长", "亏损"],
    "分红/回购": ["分红", "派息", "回购", "股息"],
    "融资/股东": ["定增", "配股", "可转债", "减持", "增持", "质押", "解禁"],
    "经营/订单": ["订单", "合同", "项目", "产能", "中标", "合作"],
    "风险/监管": ["诉讼", "处罚", "立案", "监管", "问询", "风险", "退市", "违规"],
}


def _topic_counts(frame: pd.DataFrame, text_columns: list[str]) -> dict[str, Any]:
    """Count coarse topics in news or announcements."""
    if frame.empty:
        return {}
    text = ""
    for column in text_columns:
        if column in frame.columns:
            text += " ".join(frame[column].fillna("").astype(str).to_list()) + " "
    counts = {
        topic: sum(text.count(keyword) for keyword in keywords)
        for topic, keywords in TOPIC_KEYWORDS.items()
    }
    highlights: list[str] = []
    title_column = "title" if "title" in frame.columns else None
    if title_column:
        for _, row in frame.head(5).iterrows():
            title = str(row.get(title_column, ""))
            matched_topics = [
                topic
                for topic, keywords in TOPIC_KEYWORDS.items()
                if any(keyword in title for keyword in keywords)
            ]
            if matched_topics:
                highlights.append(f"{title}（{', '.join(matched_topics)}）")
    return _json_ready({**counts, "highlights": highlights})


def _latest_date_value(frame: pd.DataFrame, candidates: list[str]) -> str | None:
    """Return the latest parseable date across candidate columns."""
    if frame.empty:
        return None
    for column in candidates:
        if column not in frame.columns:
            continue
        dates = pd.to_datetime(frame[column], errors="coerce").dropna()
        if not dates.empty:
            return dates.max().date().isoformat()
    return None


def _source_name(frame: pd.DataFrame, fallback: str) -> str:
    """Read the source column when present, otherwise use a stable fallback."""
    if frame.empty or "source" not in frame.columns:
        return _display_source(fallback)
    sources = frame["source"].dropna().astype(str)
    if sources.empty:
        return _display_source(fallback)
    unique_sources = list(dict.fromkeys(sources.to_list()))
    return "、".join(_display_source(source) for source in unique_sources[:3])


def _evidence_row(
    *,
    block: str,
    frame: pd.DataFrame,
    source: str,
    use: str,
    limitation: str,
    date_columns: list[str],
    min_rows: int = 1,
) -> dict[str, Any]:
    """Build one source-evidence row for the research report."""
    rows = int(len(frame))
    latest_date = _latest_date_value(frame, date_columns)
    age_days = None
    if latest_date:
        parsed = pd.to_datetime(pd.Series([latest_date]), errors="coerce").iloc[0]
        if pd.notna(parsed):
            age_days = int((pd.Timestamp.today().normalize() - parsed.normalize()).days)
    return _json_ready(
        {
            "信息模块": block,
            "状态": "可用" if rows >= min_rows else "缺失",
            "来源": _source_name(frame, source),
            "记录数": rows,
            "最新日期": latest_date or "暂无",
            "距今天数": age_days,
            "用于判断": use,
            "局限": limitation,
        }
    )


def _build_evidence_matrix(
    *,
    profile: pd.DataFrame,
    financials: pd.DataFrame,
    history: pd.DataFrame,
    news: pd.DataFrame,
    announcements: pd.DataFrame,
    peers: pd.DataFrame,
) -> list[dict[str, Any]]:
    """Build a multi-source evidence matrix for professional report output."""
    rows = [
        _evidence_row(
            block="公司基础资料",
            frame=profile,
            source="akshare.stock_individual_info_em",
            date_columns=[],
            use="识别公司名称、行业、上市时间、主营业务等基础画像",
            limitation="基础资料字段较短，主营业务和收入结构仍应以年报原文复核",
        ),
        _evidence_row(
            block="财务指标",
            frame=financials,
            source="akshare.stock_financial_analysis_indicator",
            date_columns=["report_date", "日期", "报告期"],
            use="观察 ROE、毛利率、负债率、收入增速、利润增速和经营现金流",
            limitation="公开接口字段口径可能与专业终端不同，且财务数据天然滞后",
        ),
        _evidence_row(
            block="历史行情",
            frame=history,
            source="akshare.stock_zh_a_hist",
            date_columns=["date", "日期"],
            use="计算区间收益、最大回撤、波动率和均线位置",
            limitation="价格历史不代表未来表现，且暂未处理停牌、涨跌停和真实冲击成本",
            min_rows=20,
        ),
        _evidence_row(
            block="新闻",
            frame=news,
            source="akshare.stock_news_em",
            date_columns=["date", "发布时间"],
            use="识别近期经营、业绩、监管、分红回购等公开信息主题",
            limitation="新闻覆盖不完整，标题级摘要不能替代原文阅读",
        ),
        _evidence_row(
            block="公告",
            frame=announcements,
            source="akshare.stock_notice_report",
            date_columns=["date", "公告日期"],
            use="跟踪年报、业绩、融资、股东、监管问询等正式披露",
            limitation="当前只做公告列表级聚合，关键事项需要打开公告原文核验",
        ),
        _evidence_row(
            block="同业对比",
            frame=peers,
            source="akshare.stock_board_industry_cons_em",
            date_columns=[],
            use="横向观察同业 PE、PB、市值和涨跌幅分布",
            limitation="行业名称映射依赖公开接口，申万/中证/东财口径可能不完全一致",
            min_rows=2,
        ),
    ]
    return rows


def _build_data_quality(
    *,
    evidence_matrix: list[dict[str, Any]],
    warnings: list[str],
    history: pd.DataFrame,
    peers: pd.DataFrame,
) -> dict[str, Any]:
    """Summarize research input quality and known gaps."""
    total_blocks = len(evidence_matrix)
    usable_blocks = sum(1 for row in evidence_matrix if row.get("状态") == "可用")
    missing_blocks = [str(row["信息模块"]) for row in evidence_matrix if row.get("状态") != "可用"]
    limitations: list[str] = []
    if missing_blocks:
        limitations.append(f"缺失模块：{'、'.join(missing_blocks)}。")
    if len(history) < 120:
        limitations.append("历史行情样本少于 120 条，收益、回撤和波动结论稳定性不足。")
    if len(peers) < 5:
        limitations.append("可比公司少于 5 家，同业估值分位的参考性有限。")
    limitations.extend(warnings[:4])
    quality_score = round(usable_blocks / total_blocks * 100) if total_blocks else 0
    return _json_ready(
        {
            "quality_score": quality_score,
            "usable_blocks": usable_blocks,
            "total_blocks": total_blocks,
            "missing_blocks": missing_blocks,
            "limitations": limitations,
            "source_policy": "仅聚合公开只读数据；不连接券商、不下单、不输出买卖建议。",
        }
    )


def _percentile_text(value: Any) -> str:
    """Format a percentile for natural-language summaries."""
    parsed = _numeric_value(value)
    if parsed is None:
        return "暂无"
    return f"{parsed * 100:.0f}%"


def _topic_summary(topics: dict[str, Any]) -> str:
    """Return a compact topic distribution sentence."""
    if not topics:
        return "暂无明显主题"
    counted = [
        (topic, int(count))
        for topic, count in topics.items()
        if topic != "highlights" and isinstance(count, (int, float)) and count > 0
    ]
    if not counted:
        return "暂无明显主题"
    counted.sort(key=lambda item: item[1], reverse=True)
    return "、".join(f"{topic} {count} 次" for topic, count in counted[:3])


def _build_executive_summary(
    *,
    symbol: str,
    name: str,
    industry: str,
    valuation: dict[str, Any],
    financial_snapshot: dict[str, Any],
    financial_trends: dict[str, Any],
    history_metrics: dict[str, Any],
    peer_comparison: dict[str, Any],
    news_topics: dict[str, Any],
    announcement_topics: dict[str, Any],
    data_quality: dict[str, Any],
    scorecard: dict[str, Any],
) -> list[str]:
    """Build non-advisory top-level research conclusions."""
    company_label = f"{name or symbol}（{symbol}）"
    summary = [
        (
            f"{company_label} 所属行业为 {industry or '暂未识别'}；"
            f"本次研究输入覆盖 {data_quality.get('usable_blocks', 0)}/"
            f"{data_quality.get('total_blocks', 0)} 个信息模块，"
            f"研究可用性为 {scorecard.get('research_readiness', '暂无')}。"
        )
    ]

    roe = _value_from_snapshot(financial_snapshot, "净资产收益率(%)")
    leverage = _value_from_snapshot(financial_snapshot, "资产负债率(%)")
    cashflow = _value_from_snapshot(financial_snapshot, "每股经营性现金流(元)")
    profit_growth = financial_trends.get("净利润同比增长率(%)", {})
    if financial_snapshot:
        growth_text = ""
        if isinstance(profit_growth, dict) and isinstance(profit_growth.get("latest"), (int, float)):
            growth_text = f"净利润同比增速 {_format_percent(profit_growth['latest'], input_is_percent=True)}；"
        summary.append(
            "财务观察："
            f"ROE {_format_percent(roe, input_is_percent=True)}，"
            f"资产负债率 {_format_percent(leverage, input_is_percent=True)}，"
            f"{growth_text}"
            f"每股经营现金流 {_format_number(cashflow)}。"
        )
    else:
        summary.append("财务观察：暂未取得可用财务指标，不能对盈利质量、现金流和杠杆做充分判断。")

    valuation_notes = [
        f"PE(TTM) {_format_number(valuation.get('pe_ttm'))}",
        f"PB {_format_number(valuation.get('pb'))}",
    ]
    if peer_comparison:
        valuation_notes.append(f"PE 同业分位 {_percentile_text(peer_comparison.get('pe_percentile'))}")
        valuation_notes.append(f"PB 同业分位 {_percentile_text(peer_comparison.get('pb_percentile'))}")
    summary.append(
        "估值观察："
        + "，".join(valuation_notes)
        + "；估值高低需要结合行业周期、盈利质量和财务口径复核。"
    )

    if history_metrics:
        ma_20 = history_metrics.get("ma_20")
        ma_60 = history_metrics.get("ma_60")
        close = valuation.get("close") or history_metrics.get("end_close")
        ma_text = ""
        if _numeric_value(close) is not None and _numeric_value(ma_20) is not None:
            ma_text += "收盘价高于 20 日均线" if float(close) >= float(ma_20) else "收盘价低于 20 日均线"
        if _numeric_value(close) is not None and _numeric_value(ma_60) is not None:
            ma_text += "，高于 60 日均线" if float(close) >= float(ma_60) else "，低于 60 日均线"
        summary.append(
            "价格风险："
            f"区间涨跌 {_format_percent(history_metrics.get('total_return'))}，"
            f"最大回撤 {_format_percent(history_metrics.get('max_drawdown'))}，"
            f"年化波动 {_format_percent(history_metrics.get('volatility'))}"
            f"{'；' + ma_text if ma_text else ''}。"
        )
    else:
        summary.append("价格风险：历史行情不足，暂不能形成稳定的收益、回撤和波动观察。")

    summary.append(
        "信息流观察："
        f"新闻主题为 {_topic_summary(news_topics)}；"
        f"公告主题为 {_topic_summary(announcement_topics)}。"
    )
    if data_quality.get("limitations"):
        summary.append(
            "数据质量：存在 "
            f"{len(data_quality.get('limitations', []))} 条数据缺口或口径限制，"
            "结论应以公告、年报和授权数据源进一步复核。"
        )
    return summary


def _build_review_checklist(
    *,
    data_quality: dict[str, Any],
    peer_comparison: dict[str, Any],
    news_topics: dict[str, Any],
    announcement_topics: dict[str, Any],
) -> list[str]:
    """Build a human review checklist before users act on the research."""
    checklist = [
        "打开最近年报、半年报或季报原文，核验主营业务、收入结构、毛利率和现金流口径。",
        "复核 PE、PB、市值和财务指标是否采用同一报告期、复权口径和 TTM 口径。",
        "把同业公司按同一行业口径重新筛选，排除业务差异过大的公司后再看分位。",
        "检查最近公告中的减持、质押、定增、可转债、问询、诉讼、处罚和退市风险。",
        "把任何策略想法先做回测、滑点压力测试和样本外验证，再进入人工确认清单。",
    ]
    if data_quality.get("missing_blocks"):
        checklist.insert(0, f"优先补齐缺失数据模块：{'、'.join(data_quality['missing_blocks'])}。")
    if peer_comparison and peer_comparison.get("peer_count", 0) < 5:
        checklist.append("同业样本偏少时，额外使用申万/中证/东财行业表人工补充 5-10 家可比公司。")
    sensitive_news = news_topics.get("风险/监管", 0) if news_topics else 0
    sensitive_announcements = announcement_topics.get("风险/监管", 0) if announcement_topics else 0
    if sensitive_news or sensitive_announcements:
        checklist.append("近期信息流出现风险/监管主题，必须打开原文确认事件性质、金额、进展和影响范围。")
    return checklist[:8]


def _markdown_table(rows: list[dict[str, Any]], columns: list[str]) -> list[str]:
    """Render simple Markdown table lines."""
    if not rows:
        return ["暂无"]
    table = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for row in rows:
        table.append("| " + " | ".join(str(row.get(column, "暂无")) for column in columns) + " |")
    return table


BUSINESS_KEYWORDS = [
    "数据中心",
    "电源",
    "HVDC",
    "服务器",
    "光伏",
    "储能",
    "新能源汽车",
    "电控",
    "海外",
    "出海",
    "订单",
    "产能",
    "芯片",
    "AI",
    "机器人",
]


def _business_clues(news: pd.DataFrame, profile: pd.DataFrame) -> list[str]:
    """Extract conservative business clues from public profile/news text."""
    text = " ".join(
        [
            _profile_value(profile, ["主营业务", "经营范围", "业务"]),
            " ".join(news.get("title", pd.Series(dtype=str)).fillna("").astype(str).head(10)),
            " ".join(news.get("content", pd.Series(dtype=str)).fillna("").astype(str).head(10)),
        ]
    )
    clues = [keyword for keyword in BUSINESS_KEYWORDS if keyword.lower() in text.lower()]
    return list(dict.fromkeys(clues))[:8]


def _build_scorecard(
    *,
    profile: pd.DataFrame,
    financials: pd.DataFrame,
    news: pd.DataFrame,
    announcements: pd.DataFrame,
    peers: pd.DataFrame,
    financial_snapshot: dict[str, Any],
    financial_trends: dict[str, Any],
    valuation: dict[str, Any],
    history_metrics: dict[str, Any],
    peer_comparison: dict[str, Any],
) -> dict[str, Any]:
    """Build an explanatory non-advisory research scorecard."""
    available_blocks = {
        "基础资料": not profile.empty,
        "财务指标": not financials.empty,
        "新闻": not news.empty,
        "公告": not announcements.empty,
        "同业": not peers.empty,
        "历史行情": bool(history_metrics),
    }
    completeness = round(sum(available_blocks.values()) / len(available_blocks) * 100)

    financial_score = 50
    roe = _value_from_snapshot(financial_snapshot, "净资产收益率(%)")
    leverage = _value_from_snapshot(financial_snapshot, "资产负债率(%)")
    cashflow = _value_from_snapshot(financial_snapshot, "每股经营性现金流(元)")
    revenue_growth = financial_trends.get("营业收入同比增长率(%)", {})
    profit_growth = financial_trends.get("净利润同比增长率(%)", {})
    if isinstance(roe, float):
        financial_score += 20 if roe >= 15 else 10 if roe >= 8 else -10
    if isinstance(leverage, float):
        financial_score += 10 if leverage <= 60 else -10 if leverage >= 80 else 0
    if isinstance(cashflow, float):
        financial_score += 10 if cashflow > 0 else -15
    if isinstance(revenue_growth, dict) and isinstance(revenue_growth.get("latest"), (int, float)):
        financial_score += 10 if revenue_growth["latest"] > 0 else -5
    if isinstance(profit_growth, dict) and isinstance(profit_growth.get("latest"), (int, float)):
        financial_score += 10 if profit_growth["latest"] > 0 else -10
    financial_score = max(0, min(100, financial_score))

    pe_percentile = peer_comparison.get("pe_percentile")
    pb_percentile = peer_comparison.get("pb_percentile")
    pe = _numeric_value(valuation.get("pe_ttm"))
    if isinstance(pe_percentile, float):
        valuation_temperature = "偏热" if pe_percentile >= 0.75 else "偏冷" if pe_percentile <= 0.25 else "中性"
    elif pe is not None:
        valuation_temperature = "偏热" if pe >= 50 else "偏冷" if pe <= 15 else "中性"
    else:
        valuation_temperature = "暂无"

    drawdown = history_metrics.get("max_drawdown")
    volatility = history_metrics.get("volatility")
    if isinstance(drawdown, (int, float)) and isinstance(volatility, (int, float)):
        price_risk = "高" if drawdown >= 0.35 or volatility >= 0.45 else "中" if drawdown >= 0.2 else "低"
    else:
        price_risk = "暂无"

    return _json_ready(
        {
            "data_completeness_score": completeness,
            "available_blocks": available_blocks,
            "financial_quality_score": financial_score,
            "valuation_temperature": valuation_temperature,
            "price_risk": price_risk,
            "pe_percentile": pe_percentile,
            "pb_percentile": pb_percentile,
            "research_readiness": "可做初步研究" if completeness >= 70 else "需要补充数据",
        }
    )


def _summaries(
    *,
    symbol: str,
    name: str,
    industry: str,
    profile: pd.DataFrame,
    valuation: dict[str, Any],
    financial_snapshot: dict[str, Any],
    history_metrics: dict[str, Any],
    peers: dict[str, Any],
    news: pd.DataFrame,
    announcements: pd.DataFrame,
) -> dict[str, str]:
    """Build plain-language structured summaries."""
    listed_date = _profile_value(profile, ["上市时间", "上市日期"])
    business_text = _profile_value(profile, ["主营业务", "经营范围", "业务"])
    business_summary = (
        f"{name or symbol} 属于 {industry or '暂未识别行业'}。"
        f"{'上市时间：' + listed_date + '。' if listed_date else ''}"
    )
    if business_text:
        business_summary += f"公开资料中的业务描述：{business_text}"
    else:
        clues = _business_clues(news, profile)
        if clues:
            business_summary += (
                "当前公司资料接口未返回主营业务长文本；从近期公开新闻中可观察到的业务线索包括："
                f"{'、'.join(clues)}。这些线索需要结合年报/公告原文进一步核验。"
            )
        else:
            business_summary += "当前公开基础资料未返回主营业务长文本，后续可接公告/年报 RAG 补齐。"

    if financial_snapshot:
        financial_summary = (
            f"最近一期报告期：{financial_snapshot.get('report_date', '暂无')}；"
            f"ROE：{_format_percent(financial_snapshot.get('净资产收益率(%)'), input_is_percent=True)}；"
            f"毛利率：{_format_percent(financial_snapshot.get('销售毛利率(%)'), input_is_percent=True)}；"
            f"资产负债率：{_format_percent(financial_snapshot.get('资产负债率(%)'), input_is_percent=True)}；"
            f"每股经营现金流：{_format_number(financial_snapshot.get('每股经营性现金流(元)'))}。"
        )
    else:
        financial_summary = "暂未取得财务指标表，不能仅凭价格数据判断财务质量。"

    valuation_summary = (
        f"当前快照 PE(TTM)：{_format_number(valuation.get('pe_ttm'))}；"
        f"PB：{_format_number(valuation.get('pb'))}；"
        f"总市值：{_format_number(valuation.get('market_cap'))}。"
    )
    if valuation.get("pe_ttm_is_estimated") or valuation.get("pb_is_estimated"):
        valuation_summary += " 其中部分估值指标为基于公开价格与财务指标的近似估算，需以专业终端或公司公告复核。"
    if peers:
        valuation_summary += (
            f" 同业中位 PE(TTM)：{_format_number(peers.get('median_pe_ttm'))}；"
            f"同业中位 PB：{_format_number(peers.get('median_pb'))}。"
        )

    industry_summary = (
        f"行业：{industry or '暂无'}；"
        f"可比公司数量：{peers.get('peer_count', 0) if peers else 0}。"
        "同业对比只用于横向观察估值、规模和涨跌幅，不代表优劣排序。"
    )

    if history_metrics:
        historical_summary = (
            f"历史区间 {history_metrics['start_date']} 至 {history_metrics['end_date']}，"
            f"区间涨跌幅 {_format_percent(history_metrics['total_return'])}，"
            f"最大回撤 {_format_percent(history_metrics['max_drawdown'])}，"
            f"年化波动 {_format_percent(history_metrics['volatility'])}。"
        )
    else:
        historical_summary = "暂未取得足够历史行情，无法计算历史表现。"

    if news.empty:
        news_summary = "暂未取得个股新闻数据。"
    else:
        news_summary = "近期新闻标题：" + "；".join(news["title"].head(3).astype(str).to_list())

    if announcements.empty:
        announcement_summary = "暂未取得公告数据。"
    else:
        announcement_summary = "近期公告标题：" + "；".join(
            announcements["title"].head(3).astype(str).to_list()
        )
    return {
        "business_summary": business_summary,
        "financial_summary": financial_summary,
        "valuation_summary": valuation_summary,
        "industry_summary": industry_summary,
        "historical_summary": historical_summary,
        "news_summary": news_summary,
        "announcement_summary": announcement_summary,
    }


def format_company_research_markdown(result: CompanyResearchResult) -> str:
    """Render a structured Markdown research report."""
    lines = [
        f"# {result.name or result.symbol}（{result.symbol}）公司研究",
        "",
        f"- 生成日期：{result.as_of_date}",
        f"- 行业：{result.industry or '暂无'}",
        f"- 数据完整度：{result.scorecard.get('data_completeness_score', '暂无')}",
        f"- 财务质量评分：{result.scorecard.get('financial_quality_score', '暂无')}",
        f"- 估值温度：{result.scorecard.get('valuation_temperature', '暂无')}",
        f"- 价格风险：{result.scorecard.get('price_risk', '暂无')}",
        "",
        "## 核心结论",
    ]
    lines.extend(f"- {item}" for item in result.executive_summary)
    lines.extend(
        [
            "",
            "## 证据矩阵",
        ]
    )
    lines.extend(
        _markdown_table(
            result.evidence_matrix,
            ["信息模块", "状态", "来源", "记录数", "最新日期", "用于判断", "局限"],
        )
    )
    lines.extend(
        [
            "",
            "## 研究质量",
            f"- 质量评分：{result.data_quality.get('quality_score', '暂无')} / 100",
            f"- 可用模块：{result.data_quality.get('usable_blocks', '暂无')} / {result.data_quality.get('total_blocks', '暂无')}",
            f"- 数据边界：{result.data_quality.get('source_policy', '暂无')}",
        ]
    )
    limitations = result.data_quality.get("limitations", [])
    if limitations:
        lines.extend(["- 主要限制：" + "；".join(str(item) for item in limitations)])
    lines.extend(
        [
            "",
            "## 业务",
            result.business_summary,
            "",
            "## 财务",
            result.financial_summary,
            "",
            "## 估值",
            result.valuation_summary,
            "",
            "## 行业与同业",
            result.industry_summary,
            "",
            "## 历史表现",
            result.historical_summary,
            "",
            "## 新闻",
            result.news_summary,
            "",
            "## 公告",
            result.announcement_summary,
            "",
            "## 人工复核清单",
        ]
    )
    lines.extend(f"- {item}" for item in result.review_checklist)
    lines.extend(
        [
            "",
            "## 风险观察",
        ]
    )
    lines.extend(f"- {risk}" for risk in result.risks)
    lines.extend(["", "## 数据来源"])
    lines.extend(f"- {_display_source(source)}" for source in result.data_sources)
    if result.warnings:
        lines.extend(["", "## 数据缺口"])
        lines.extend(f"- {warning}" for warning in result.warnings)
    lines.extend(
        [
            "",
            "> 本报告仅用于公开信息整理、学习和研究辅助，不构成证券投资建议。",
            "",
        ]
    )
    return "\n".join(lines)


def build_company_research(
    symbol: str,
    *,
    provider: AkShareDataProvider | None = None,
    refresh: bool = False,
    history_days: int = 365,
) -> CompanyResearchResult:
    """Fetch public A-share data and build a structured company research report."""
    normalized_symbol = normalize_a_share_symbol(symbol)
    data_provider = provider or AkShareDataProvider()
    warnings: list[str] = []
    data_sources: set[str] = set()

    try:
        spot = data_provider.stock_spot(refresh=refresh)
        if not spot.empty and "source" in spot.columns:
            data_sources.add(str(spot["source"].iloc[0]))
        else:
            data_sources.add("akshare.stock_zh_a_spot_em")
    except Exception as exc:  # pragma: no cover - UI safety for external endpoint failures
        spot = pd.DataFrame()
        warnings.append(f"全市场股票池或快照接口未返回可用数据：{exc}")
    spot_row = _extract_spot_row(spot, normalized_symbol)
    if spot_row is None:
        warnings.append("全市场快照中未找到该股票代码，请确认代码是否为 6 位 A 股代码。")

    end_date = datetime.today().strftime("%Y%m%d")
    start_date = (datetime.today() - timedelta(days=history_days)).strftime("%Y%m%d")
    try:
        history = data_provider.stock_history(
            normalized_symbol,
            start_date=start_date,
            end_date=end_date,
            adjust="qfq",
            refresh=refresh,
        )
        if not history.empty and "source" in history.columns:
            data_sources.add(str(history["source"].iloc[0]))
        else:
            data_sources.add("akshare.stock_zh_a_hist")
    except Exception as exc:  # pragma: no cover - UI safety for external endpoint failures
        history = pd.DataFrame()
        warnings.append(f"历史行情接口未返回可用数据：{exc}")

    optional_frames: dict[str, pd.DataFrame] = {}
    for key, fetcher, source in [
        ("profile", data_provider.stock_individual_info, "akshare.stock_individual_info_em"),
        (
            "financials",
            data_provider.stock_financial_indicators,
            "akshare.stock_financial_analysis_indicator",
        ),
        ("news", data_provider.stock_news, "akshare.stock_news_em"),
        ("announcements", data_provider.stock_announcements, "akshare.stock_notice_report"),
    ]:
        try:
            frame = fetcher(normalized_symbol, refresh=refresh)
        except Exception as exc:  # pragma: no cover - UI safety for external endpoint failures
            frame = pd.DataFrame()
            warnings.append(f"{source} 未返回可用数据：{exc}")
        if frame.empty:
            warnings.append(f"{source} 暂无可展示数据。")
        else:
            if "source" in frame.columns:
                data_sources.update(str(item) for item in frame["source"].dropna().unique())
            else:
                data_sources.add(source)
        optional_frames[key] = frame

    profile = optional_frames["profile"]
    financials = optional_frames["financials"]
    news = optional_frames["news"]
    announcements = optional_frames["announcements"]

    name = ""
    industry = ""
    valuation: dict[str, Any] = {}
    if spot_row is not None:
        name = str(spot_row.get("name", "") or "")
        valuation = {
            "close": spot_row.get("close"),
            "change_pct": spot_row.get("change_pct"),
            "pe_ttm": spot_row.get("pe_ttm"),
            "pb": spot_row.get("pb"),
            "market_cap": spot_row.get("market_cap"),
            "float_market_cap": spot_row.get("float_market_cap"),
            "turnover_rate": spot_row.get("turnover_rate"),
        }
    if profile.empty is False:
        name = name or _profile_value(profile, ["股票简称", "简称", "名称"])
        industry = _profile_value(profile, ["行业", "所属行业"])

    peer_errors: list[str] = []
    try:
        peers = data_provider.industry_peers(industry, refresh=refresh) if industry else pd.DataFrame()
    except Exception as exc:  # pragma: no cover - UI safety for external endpoint failures
        peers = pd.DataFrame()
        peer_errors.append(f"行业成份接口未返回可用数据：{exc}")
    if peers.empty:
        try:
            peers = data_provider.stock_peer_comparison(normalized_symbol, refresh=refresh)
        except Exception as exc:  # pragma: no cover - UI safety for external endpoint failures
            peer_errors.append(f"同行比较接口未返回可用数据：{exc}")
    if peers.empty and peer_errors:
        warnings.extend(peer_errors)
    if not peers.empty:
        if "source" in peers.columns:
            data_sources.update(str(item) for item in peers["source"].dropna().unique())
        else:
            data_sources.add("akshare.stock_board_industry_cons_em")

    valuation = _enrich_valuation(
        valuation,
        profile=profile,
        financials=financials,
        history=history,
    )
    capital_structure = _build_capital_structure(profile)
    history_metrics = _build_history_metrics(history)
    financial_snapshot = _latest_financial_snapshot(financials)
    financial_trends = _build_financial_trends(financials)
    peer_comparison = _build_peer_comparison(peers, normalized_symbol, spot_row)
    news_topics = _topic_counts(news, ["title", "content"])
    announcement_topics = _topic_counts(announcements, ["title", "category"])
    evidence_matrix = _build_evidence_matrix(
        profile=profile,
        financials=financials,
        history=history,
        news=news,
        announcements=announcements,
        peers=peers,
    )
    data_quality = _build_data_quality(
        evidence_matrix=evidence_matrix,
        warnings=warnings,
        history=history,
        peers=peers,
    )
    summaries = _summaries(
        symbol=normalized_symbol,
        name=name,
        industry=industry,
        profile=profile,
        valuation=valuation,
        financial_snapshot=financial_snapshot,
        history_metrics=history_metrics,
        peers=peer_comparison,
        news=news,
        announcements=announcements,
    )
    scorecard = _build_scorecard(
        profile=profile,
        financials=financials,
        news=news,
        announcements=announcements,
        peers=peers,
        financial_snapshot=financial_snapshot,
        financial_trends=financial_trends,
        valuation=valuation,
        history_metrics=history_metrics,
        peer_comparison=peer_comparison,
    )
    risks = _build_risks(
        valuation=valuation,
        financial_snapshot=financial_snapshot,
        financial_trends=financial_trends,
        history_metrics=history_metrics,
        peers=peer_comparison,
        news_topics=news_topics,
        announcement_topics=announcement_topics,
        warnings=warnings,
    )
    executive_summary = _build_executive_summary(
        symbol=normalized_symbol,
        name=name,
        industry=industry,
        valuation=valuation,
        financial_snapshot=financial_snapshot,
        financial_trends=financial_trends,
        history_metrics=history_metrics,
        peer_comparison=peer_comparison,
        news_topics=news_topics,
        announcement_topics=announcement_topics,
        data_quality=data_quality,
        scorecard=scorecard,
    )
    review_checklist = _build_review_checklist(
        data_quality=data_quality,
        peer_comparison=peer_comparison,
        news_topics=news_topics,
        announcement_topics=announcement_topics,
    )

    result = CompanyResearchResult(
        symbol=normalized_symbol,
        name=name,
        industry=industry,
        as_of_date=datetime.today().date().isoformat(),
        data_sources=sorted(data_sources),
        warnings=warnings,
        risks=risks,
        valuation=_json_ready(valuation),
        financial_snapshot=_json_ready(financial_snapshot),
        financial_trends=_json_ready(financial_trends),
        capital_structure=_json_ready(capital_structure),
        history_metrics=_json_ready(history_metrics),
        peer_comparison=_json_ready(peer_comparison),
        news_topics=_json_ready(news_topics),
        announcement_topics=_json_ready(announcement_topics),
        scorecard=_json_ready(scorecard),
        executive_summary=_json_ready(executive_summary),
        evidence_matrix=_json_ready(evidence_matrix),
        data_quality=_json_ready(data_quality),
        review_checklist=_json_ready(review_checklist),
        tables={
            "spot": _frame_records(pd.DataFrame([spot_row]) if spot_row is not None else pd.DataFrame()),
            "profile": _frame_records(profile, limit=80),
            "financials": _frame_records(financials, limit=8),
            "history": _frame_records(history.tail(260)),
            "peers": _frame_records(peers, limit=80),
            "news": _frame_records(news, limit=10),
            "announcements": _frame_records(announcements, limit=10),
        },
        **summaries,
    )
    result.report_markdown = format_company_research_markdown(result)
    return result
