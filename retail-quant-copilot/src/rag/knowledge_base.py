"""Local knowledge base for retail investing and project operations."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config.settings import DATA_DIR
from src.rag.schema import RagDocument


DEFAULT_KNOWLEDGE_DOCUMENTS = [
    {
        "doc_id": "project-positioning",
        "title": "项目定位",
        "category": "project",
        "content": (
            "天元是面向个人投资者的 AI 投研、策略研究、回测、风险诊断和模拟复盘工作台。"
            "系统用于公开信息整理、投资知识学习、策略结构化和人工复核，不连接券商账户，不自动下单，不构成证券投资建议。"
        ),
    },
    {
        "doc_id": "research-data-sources",
        "title": "公司研究数据源",
        "category": "data_source",
        "content": (
            "A 股公司研究优先汇总公开行情、公司资料、财务指标、新闻、公告、历史价格和同业对比。"
            "当前主要通过 AkShare 封装东方财富、巨潮资讯、新浪、腾讯等公开来源，并记录证据矩阵和数据质量。"
        ),
    },
    {
        "doc_id": "rag-company-research",
        "title": "RAG 公司研究方法",
        "category": "rag_method",
        "content": (
            "公司查询适合使用 RAG：先检索公司公告、年报、财务摘要、新闻主题、同业比较和风险清单，"
            "再由模型基于检索证据组织回答。回答需要显示来源、日期、局限性和人工复核事项。"
        ),
    },
    {
        "doc_id": "max-drawdown",
        "title": "最大回撤",
        "category": "education",
        "content": (
            "最大回撤表示账户或策略净值从历史高点下跌到之后低点的最大跌幅。它衡量投资者可能经历的最难受亏损区间，"
            "不能代表未来一定会重复，但能帮助理解策略风险承受要求。"
        ),
    },
    {
        "doc_id": "pe-pb-valuation",
        "title": "PE 和 PB 估值",
        "category": "education",
        "content": (
            "PE 观察价格相对盈利的倍数，PB 观察价格相对净资产的倍数。低 PE 或低 PB 不必然便宜，"
            "需要结合行业周期、盈利质量、资产质量、成长性、现金流和会计口径一起看。"
        ),
    },
    {
        "doc_id": "roe-quality",
        "title": "ROE 与盈利质量",
        "category": "education",
        "content": (
            "ROE 衡量公司用股东权益创造利润的能力。较高且稳定的 ROE 通常值得关注，但需要拆分利润率、周转率和杠杆，"
            "避免把高负债推高的 ROE 误认为真实经营质量。"
        ),
    },
    {
        "doc_id": "cash-flow-quality",
        "title": "经营现金流质量",
        "category": "education",
        "content": (
            "经营现金流可以辅助判断利润含金量。净利润增长但经营现金流长期偏弱时，需要关注应收账款、存货、收入确认和回款风险。"
        ),
    },
    {
        "doc_id": "debt-risk",
        "title": "资产负债率和偿债风险",
        "category": "education",
        "content": (
            "资产负债率反映负债相对于资产的比例。高负债可能放大盈利，也可能带来偿债压力、利率敏感性和再融资风险，"
            "需要结合行业特征和现金流稳定性判断。"
        ),
    },
    {
        "doc_id": "announcement-risk",
        "title": "公告风险线索",
        "category": "research",
        "content": (
            "公司公告中需要重点关注业绩预告、重大合同、诉讼仲裁、监管处罚、问询函、减持计划、股权质押、商誉减值、"
            "关联交易、资产重组和退市风险提示。"
        ),
    },
    {
        "doc_id": "peer-comparison",
        "title": "同业对比方法",
        "category": "research",
        "content": (
            "同业对比可观察公司在行业中的估值、规模、盈利能力、成长性和财务质量位置。常见指标包括 PE、PB、ROE、"
            "毛利率、收入增速、市值分位和涨跌幅分位。"
        ),
    },
    {
        "doc_id": "backtest-limitations",
        "title": "回测局限",
        "category": "strategy",
        "content": (
            "回测是用历史数据检验规则，不代表未来收益。应关注样本外验证、滑点、交易成本、停牌、涨跌停、ST、退市、"
            "复权口径、幸存者偏差、未来函数和过拟合风险。"
        ),
    },
    {
        "doc_id": "moving-average-strategy",
        "title": "均线趋势策略",
        "category": "strategy",
        "content": (
            "均线趋势策略常用短期均线上穿长期均线识别趋势，但容易在震荡市场反复交易。需要配合交易成本、参数敏感性、"
            "样本外验证和仓位上限做风险控制。"
        ),
    },
    {
        "doc_id": "dividend-strategy",
        "title": "高股息策略",
        "category": "strategy",
        "content": (
            "高股息策略关注分红回报和经营稳定性，但高股息可能来自股价下跌或成长性下降。需要检查分红可持续性、现金流、"
            "负债水平、行业周期和利润波动。"
        ),
    },
    {
        "doc_id": "manual-review-boundary",
        "title": "人工确认边界",
        "category": "safety",
        "content": (
            "任何策略信号、公司研究和回测结果都应进入人工确认清单。系统不能替用户做真实交易决策，不能承诺收益，"
            "不能根据内幕消息或未公开信息操作。"
        ),
    },
]


def _document_from_mapping(item: dict[str, Any]) -> RagDocument:
    """Validate one mapping as a RAG document."""
    return RagDocument(
        doc_id=str(item["doc_id"]),
        title=str(item["title"]),
        content=str(item["content"]),
        source=str(item.get("source", "local_knowledge")),
        category=str(item.get("category", "general")),
        symbol=item.get("symbol"),
        as_of_date=item.get("as_of_date"),
        url=item.get("url"),
        metadata=dict(item.get("metadata") or {}),
    )


def load_jsonl_documents(path: Path) -> list[RagDocument]:
    """Load optional user-maintained JSONL knowledge documents."""
    if not path.exists():
        return []
    documents: list[RagDocument] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        documents.append(_document_from_mapping(json.loads(line)))
    return documents


def load_knowledge_documents(extra_paths: list[Path] | None = None) -> list[RagDocument]:
    """Load built-in and optional local knowledge documents."""
    documents = [_document_from_mapping(item) for item in DEFAULT_KNOWLEDGE_DOCUMENTS]
    paths = extra_paths or [DATA_DIR / "knowledge" / "rag_corpus.jsonl"]
    for path in paths:
        documents.extend(load_jsonl_documents(path))
    return documents
