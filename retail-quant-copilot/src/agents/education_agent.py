"""Local education Q&A agent.

The first MVP deliberately avoids LLM dependencies. It answers common beginner
questions with fixed, compliance-safe explanations.
"""

from __future__ import annotations

from src.llm.safety_guard import check_user_input, get_safe_redirect


EDUCATION_KNOWLEDGE_BASE: dict[str, str] = {
    "最大回撤": (
        "最大回撤是账户净值从历史高点下跌到之后低点的最大跌幅。它用来衡量策略最难熬的亏损阶段。"
        "例如净值从 1.20 跌到 0.90，回撤就是 25%。历史回撤不代表未来一定会重复，但能帮助你理解风险。"
    ),
    "市盈率": (
        "市盈率 PE 是股价相对于每股盈利的倍数，常用来观察估值高低。PE 低不一定便宜，"
        "还要结合盈利质量、行业周期和增长稳定性一起看。"
    ),
    "市净率": (
        "市净率 PB 是股价相对于每股净资产的倍数。它常用于银行、保险、周期行业等资产较重的公司，"
        "但不能单独作为买卖依据。"
    ),
    "roe": (
        "ROE 是净资产收益率，表示公司用股东权益创造利润的能力。较高且稳定的 ROE 通常说明经营质量较好，"
        "但也要警惕高杠杆带来的虚高。"
    ),
    "股息率": (
        "股息率是每股分红相对于股价的比例。高股息可能意味着现金回报较高，也可能反映市场对公司增长预期较低。"
    ),
    "波动率": (
        "波动率衡量价格上下波动的幅度。波动率越高，账户短期起伏通常越大，对持有纪律要求也越高。"
    ),
    "夏普": (
        "夏普比率用来粗略衡量单位风险对应的收益表现。它不是收益保证，只是帮助比较不同策略历史风险收益特征的指标。"
    ),
    "etf": (
        "ETF 是在交易所交易的基金，通常跟踪一篮子股票、债券或商品指数。相比单只股票，ETF 分散度通常更高，"
        "但仍然会随市场波动。"
    ),
    "股票": (
        "股票代表公司的一部分所有权，价格会受到盈利、估值、行业、流动性和市场情绪等因素影响。"
        "单只股票风险通常高于分散组合。"
    ),
    "回测": (
        "回测是用历史数据检验策略规则在过去的表现。回测能帮助发现规则问题和风险特征，"
        "但历史表现不代表未来收益，过拟合和数据偏差都可能误导判断。"
    ),
    "过拟合": (
        "过拟合是策略过度迎合历史数据，导致看起来历史表现很好，但换到新市场环境可能失效。"
        "规则过多、样本太短、频繁调参都容易增加过拟合风险。"
    ),
    "满仓": (
        "满仓意味着几乎所有资金都暴露在市场风险里。这样会放大回撤压力，也会降低应对突发情况和再平衡的空间。"
    ),
    "杠杆": (
        "杠杆是借入资金或使用衍生品放大风险敞口。它会同时放大收益和亏损，亏损严重时可能导致强平或本金快速损失。"
    ),
    "涨停": (
        "涨停是部分市场对单日上涨幅度设置的限制。它是交易制度概念，不代表后续一定继续上涨，也不应作为追涨依据。"
    ),
    "内幕交易": (
        "内幕交易是利用未公开的重要信息进行证券交易的违法违规行为。普通投资者应只基于公开信息学习、研究和决策。"
    ),
    "现金流": (
        "现金流反映企业经营、投资和融资活动带来的现金进出。经营现金流持续为正，通常说明企业盈利质量更值得进一步研究。"
    ),
    "资产负债率": (
        "资产负债率是负债相对于资产的比例，用来观察企业杠杆水平。过高的资产负债率可能意味着偿债压力较大。"
    ),
    "仓位": (
        "仓位是资金投入到某类资产或某个标的的比例。合理仓位管理能帮助控制回撤和集中度风险。"
    ),
}

UNKNOWN_ANSWER = (
    "这个问题我暂时没有命中本地知识库。你可以尝试询问：最大回撤、市盈率、ETF、回测、"
    "过拟合、股息率、波动率、为什么不能满仓等基础概念。"
)


def answer_education_question(question: str) -> str:
    """Answer a beginner finance question with local rules.

    Unsafe investment requests are blocked before looking up the education
    knowledge base.
    """
    safety = check_user_input(question)
    if not safety.is_safe:
        return safety.safe_reply or get_safe_redirect()

    normalized = question.strip().lower()
    if not normalized:
        return "请先输入一个想了解的投资或量化概念。"

    for keyword, answer in EDUCATION_KNOWLEDGE_BASE.items():
        if keyword in normalized:
            return answer

    return UNKNOWN_ANSWER
