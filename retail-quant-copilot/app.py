"""Streamlit entrypoint for 天元."""

from __future__ import annotations

import hmac
import html
import json
import os

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from config.constants import (
    APP_NAME,
    APP_SUBTITLE,
    DEMO_DATA_NOTICE,
    GLOBAL_RISK_DISCLOSURE,
    STRATEGY_RISK_DISCLOSURE,
)
from src.agents.attachments import build_attachment_context
from src.agents.education_agent import answer_education_question
from src.agents.investment_copilot_agent import run_investment_copilot
from src.agents.router_agent import classify_intent
from src.backtesting.comparison import compare_strategies, comparison_rows_to_frame
from src.backtesting.engine import run_backtest
from src.backtesting.external import run_price_only_backtest
from src.backtesting.reports import explain_backtest_result, format_percent
from src.backtesting.robustness import friction_rows_to_frame, run_friction_stress
from src.backtesting.sensitivity import run_parameter_sensitivity, sensitivity_rows_to_frame
from src.backtesting.walk_forward import run_walk_forward_validation, walk_forward_rows_to_frame
from src.data_layer.loaders import load_fundamentals, load_news, load_prices, load_trades
from src.data_layer.providers.akshare_provider import (
    AkShareDataFetchError,
    AkShareDataProvider,
    AkShareProviderNotConfigured,
)
from src.data_layer.providers.registry import list_provider_status
from src.data_layer.quality import (
    classify_market_frame,
    summarize_frame,
    validate_price_frame,
    validate_universe_frame,
)
from src.data_layer.store import MarketDataStore
from src.data_layer.universe import get_universe_profile, list_universe_profiles
from src.execution.manual_plan import build_manual_review_plan, manual_plan_to_markdown
from src.llm.safety_guard import check_user_input, sanitize_investment_output
from src.llm.client import configured_llm_provider, generate_response, has_configured_llm
from src.portfolio.paper_trading import add_paper_trade, build_portfolio_snapshot
from src.portfolio.transactions import PaperTrade, trade_to_dict
from src.risk.diagnostics import diagnose_strategy_risk
from src.risk.schema import diagnostic_to_dict
from src.research.company_analysis import build_company_research
from src.research.company_analysis import _display_source
from src.research.experiment import build_experiment_record, save_experiment_record
from src.review.weekly_report import generate_weekly_review_report
from src.sharing.report_share import (
    build_copilot_share_html,
    build_copilot_share_markdown,
    build_copilot_share_text,
    save_share_html,
    save_share_report,
    save_share_text,
)
from src.strategy.parser import UnsafeStrategyRequest, parse_strategy_text
from src.strategy.examples import STRATEGY_EXAMPLES, strategy_examples_as_rows
from src.strategy.schema import StrategySpec, model_to_dict
from src.strategy.templates import list_template_names
from src.strategy.validator import explain_strategy_for_beginner
from src.workflow.strategy_workflow import build_strategy_workflow
from src.workflow.signal_scanner import scan_payload_with_strategy, scan_strategy_signals
from src.workflow.a_share_universe import parse_symbol_text, refresh_a_share_price_universe


st.set_page_config(
    page_title=APP_NAME,
    page_icon="TY",
    layout="wide",
    initial_sidebar_state="collapsed",
)


DEFAULT_PAGE = "AI 投研助手"

NAVIGATION_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("总览", ("首页",)),
    ("数据与研究", ("Demo 数据预览", "A 股只读数据", "A 股公司研究", "A 股价格回测")),
    ("AI 策略工作流", ("AI 投研助手", "AI 小白问答", "自然语言策略生成", "策略上手工作流", "策略信号扫描")),
    ("回测与稳健性", ("策略回测", "策略对比", "参数敏感性", "风险诊断")),
    ("复盘与边界", ("模拟盘", "人工确认计划", "复盘报告", "本地 Agent 路由", "Safety Guard 检查")),
)

PAGE_META: dict[str, dict[str, object]] = {
    "首页": {
        "kicker": "Overview",
        "description": "查看项目能力、数据边界和最常用的投研路径。",
        "chips": ("能力地图", "数据边界", "常用入口"),
    },
    "Demo 数据预览": {
        "kicker": "Data",
        "description": "检查本地演示数据、字段结构和数据源状态，适合验证系统链路。",
        "chips": ("本地样本", "字段预览", "数据状态"),
    },
    "A 股只读数据": {
        "kicker": "A-share Data",
        "description": "从公开数据源拉取 A 股行情并缓存到本地，供研究、扫描和回测使用。",
        "chips": ("公开数据", "本地缓存", "不连接券商"),
    },
    "A 股公司研究": {
        "kicker": "Research",
        "description": "汇总公司基础资料、财务、估值、行情、新闻公告和同业对比，形成证据矩阵。",
        "chips": ("公司画像", "多源证据", "同业比较", "研究报告"),
    },
    "A 股价格回测": {
        "kicker": "A-share Backtest",
        "description": "基于本地 A 股价格库做价格策略验证，并观察回撤、波动和压力测试。",
        "chips": ("历史行情", "交易成本", "样本外验证"),
    },
    "AI 投研助手": {
        "kicker": "RAG Agent",
        "description": "一句话自动路由到公司研究 RAG、通用知识 RAG、现场 Web RAG 或策略工作流，并可使用 DeepSeek 综合回答。",
        "chips": ("计划执行", "Web RAG 可选", "DeepSeek 可选", "证据可查"),
    },
    "AI 小白问答": {
        "kicker": "Education",
        "description": "用更容易理解的语言解释投资、量化和风控概念。",
        "chips": ("投资学习", "概念解释", "安全边界"),
    },
    "自然语言策略生成": {
        "kicker": "Strategy Builder",
        "description": "把自然语言投资想法整理为可检查、可回测、可复盘的结构化策略。",
        "chips": ("自然语言", "StrategySpec", "规则解释"),
    },
    "策略上手工作流": {
        "kicker": "Workflow",
        "description": "串联策略生成、回测、风险诊断和人工确认，让新手按步骤上手。",
        "chips": ("一站式流程", "回测摘要", "人工复核"),
    },
    "策略信号扫描": {
        "kicker": "Signal Scanner",
        "description": "用策略规则扫描候选池，输出信号、证据和可复查的排序结果。",
        "chips": ("候选池", "信号识别", "证据排序"),
    },
    "策略回测": {
        "kicker": "Backtest",
        "description": "用历史样本验证策略表现，观察净值、持仓、现金流和重要假设。",
        "chips": ("净值曲线", "持仓记录", "假设说明"),
    },
    "策略对比": {
        "kicker": "Comparison",
        "description": "并排比较多个策略的收益、回撤、夏普和持仓路径。",
        "chips": ("多策略", "指标对比", "净值比较"),
    },
    "参数敏感性": {
        "kicker": "Robustness",
        "description": "观察策略参数变化后的表现，避免只依赖单一最优参数。",
        "chips": ("参数网格", "稳定性", "过拟合提醒"),
    },
    "风险诊断": {
        "kicker": "Risk",
        "description": "检查集中度、回撤、交易频率、数据质量和策略脆弱点。",
        "chips": ("风险项", "可解释", "复核清单"),
    },
    "模拟盘": {
        "kicker": "Paper Portfolio",
        "description": "记录纸面交易和持仓，不接券商账户，不产生真实交易。",
        "chips": ("纸面交易", "持仓快照", "无实盘"),
    },
    "人工确认计划": {
        "kicker": "Review Plan",
        "description": "把策略、回测和风险诊断汇总为执行前人工复核清单。",
        "chips": ("确认清单", "风险提示", "人工决策"),
    },
    "复盘报告": {
        "kicker": "Review",
        "description": "整理本周模拟交易、策略表现和风险暴露，帮助形成复盘纪律。",
        "chips": ("周复盘", "交易记录", "纪律训练"),
    },
    "本地 Agent 路由": {
        "kicker": "Agent",
        "description": "查看本地任务路由结果，帮助理解系统如何拆解用户请求。",
        "chips": ("任务识别", "路由透明", "可调试"),
    },
    "Safety Guard 检查": {
        "kicker": "Safety",
        "description": "测试投资安全边界，拦截荐股、收益承诺、内幕消息和真实交易请求。",
        "chips": ("安全检查", "合规边界", "不荐股"),
    },
}


def configure_plotly_theme() -> None:
    """Use one chart style across all Plotly figures."""
    pio.templates["rqc_workspace"] = go.layout.Template(
        layout=go.Layout(
            font=dict(family="Arial, Microsoft YaHei, sans-serif", color="#111827"),
            colorway=("#2563eb", "#059669", "#b7791f", "#475569", "#dc2626", "#0891b2"),
            paper_bgcolor="rgba(255,255,255,0)",
            plot_bgcolor="#ffffff",
            xaxis=dict(gridcolor="#e5e7eb", linecolor="#d1d5db", zerolinecolor="#e5e7eb"),
            yaxis=dict(gridcolor="#e5e7eb", linecolor="#d1d5db", zerolinecolor="#e5e7eb"),
            hoverlabel=dict(bgcolor="#111827", font=dict(color="#ffffff")),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
    )
    pio.templates.default = "rqc_workspace"


def apply_global_theme() -> None:
    """Apply a polished workspace skin on top of Streamlit defaults."""
    st.markdown(
        """
        <style>
        :root {
            --rqc-bg: #f8f5ff;
            --rqc-surface: #fffefe;
            --rqc-surface-soft: #fbf8ff;
            --rqc-border: #e8ddf8;
            --rqc-text: #241a35;
            --rqc-muted: #6f617f;
            --rqc-blue: #6d28d9;
            --rqc-blue-soft: #ede9fe;
            --rqc-emerald: #0f766e;
            --rqc-amber: #b7791f;
            --rqc-sidebar: #101827;
            --rqc-sidebar-soft: #172033;
            --rqc-search-width: min(820px, 92vw);
            --rqc-tool-collapsed-width: min(300px, 68vw);
            --rqc-home-radius: 30px;
        }

        .stApp {
            background:
                radial-gradient(circle at 50% 0%, rgba(125, 92, 255, 0.10), transparent 38%),
                linear-gradient(180deg, #fbf8ff 0%, #f5efff 100%);
            color: var(--rqc-text);
        }

        .block-container {
            max-width: 860px;
            padding-top: 2.2rem;
            padding-bottom: 3rem;
        }

        section[data-testid="stSidebar"],
        div[data-testid="collapsedControl"],
        #MainMenu,
        footer,
        header[data-testid="stHeader"] {
            display: none !important;
        }

        h1, h2, h3, h4, h5, h6, p, li, label, span, div {
            letter-spacing: 0;
        }

        h1 {
            font-size: 2rem;
            font-weight: 760;
            color: var(--rqc-text);
            margin-bottom: 0.35rem;
        }

        h2, h3 {
            color: var(--rqc-text);
            font-weight: 720;
        }

        section[data-testid="stSidebar"] {
            background: var(--rqc-sidebar);
            border-right: 1px solid rgba(255, 255, 255, 0.08);
        }

        section[data-testid="stSidebar"] > div {
            padding-top: 1.2rem;
        }

        section[data-testid="stSidebar"] label,
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span,
        section[data-testid="stSidebar"] div {
            color: #e5e7eb;
        }

        section[data-testid="stSidebar"] [role="radiogroup"] label {
            min-height: 34px;
            padding: 6px 8px;
            border-radius: 8px;
            margin-bottom: 2px;
        }

        section[data-testid="stSidebar"] [role="radiogroup"] label:hover {
            background: rgba(255, 255, 255, 0.07);
        }

        section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
            background: rgba(37, 99, 235, 0.22);
            border: 1px solid rgba(147, 197, 253, 0.28);
        }

        .rqc-sidebar-brand {
            background: var(--rqc-sidebar-soft);
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 8px;
            padding: 14px 14px 12px;
            margin-bottom: 14px;
        }

        .rqc-sidebar-title {
            color: #ffffff;
            font-size: 1rem;
            font-weight: 760;
            line-height: 1.25;
        }

        .rqc-sidebar-subtitle {
            color: #a7b0c0;
            font-size: 0.78rem;
            margin-top: 5px;
            line-height: 1.45;
        }

        .rqc-nav-heading {
            color: #ffffff;
            font-size: 0.78rem;
            font-weight: 760;
            margin: 16px 0 8px;
        }

        .rqc-nav-section {
            color: #94a3b8;
            font-size: 0.72rem;
            font-weight: 760;
            text-transform: uppercase;
            margin: 13px 0 5px;
        }

        section[data-testid="stSidebar"] .stButton > button {
            width: 100%;
            justify-content: flex-start;
            min-height: 34px;
            padding: 7px 10px;
            background: transparent;
            border: 1px solid transparent;
            color: #cbd5e1;
            box-shadow: none;
            font-weight: 650;
        }

        section[data-testid="stSidebar"] .stButton > button:hover {
            background: rgba(255, 255, 255, 0.07);
            border-color: rgba(255, 255, 255, 0.1);
            color: #ffffff;
        }

        section[data-testid="stSidebar"] .stButton > button[kind="primary"],
        section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] {
            background: #2563eb;
            border-color: rgba(147, 197, 253, 0.36);
            color: #ffffff;
        }

        .rqc-sidebar-status {
            margin-top: 18px;
            padding: 12px;
            border-radius: 8px;
            background: rgba(255, 255, 255, 0.06);
            border: 1px solid rgba(255, 255, 255, 0.08);
        }

        .rqc-sidebar-status-title {
            color: #93c5fd;
            font-size: 0.72rem;
            font-weight: 760;
        }

        .rqc-sidebar-status-body {
            color: #e5e7eb;
            font-size: 0.78rem;
            line-height: 1.5;
            margin-top: 5px;
        }

        .rqc-workspace-header {
            background: rgba(255, 253, 252, 0.9);
            border: 1px solid var(--rqc-border);
            border-radius: 18px;
            padding: 18px 20px;
            margin: 0 0 18px;
            box-shadow: 0 18px 46px rgba(73, 42, 118, 0.08);
        }

        .rqc-workspace-kicker {
            color: var(--rqc-blue);
            font-size: 0.78rem;
            font-weight: 760;
            text-transform: uppercase;
            line-height: 1.2;
        }

        .rqc-workspace-title {
            color: var(--rqc-text);
            font-size: 1.55rem;
            font-weight: 780;
            margin-top: 6px;
            line-height: 1.25;
        }

        .rqc-workspace-subtitle {
            color: var(--rqc-muted);
            font-size: 0.95rem;
            margin-top: 6px;
            line-height: 1.55;
        }

        .rqc-chip-row {
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
            margin-top: 13px;
        }

        .rqc-chip {
            display: inline-flex;
            align-items: center;
            min-height: 26px;
            padding: 4px 9px;
            border-radius: 999px;
            border: 1px solid #ded2f3;
            background: #fbf8ff;
            color: #4b3b63;
            font-size: 0.8rem;
            font-weight: 650;
        }

        .rqc-minimal-hero {
            max-width: 860px;
            margin: clamp(7.5rem, 13vh, 10rem) auto 3.15rem;
            text-align: center;
        }

        .rqc-google-title {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 0.06em;
            color: #32195d;
            font-size: clamp(4.1rem, 8vw, 6.35rem);
            font-weight: 760;
            line-height: 1;
            margin: 0;
            letter-spacing: 0;
            text-shadow: 0 1px 0 rgba(255, 255, 255, 0.8);
        }

        .rqc-google-title span {
            color: #3b235f;
        }

        .rqc-minimal-subtitle {
            color: #5f5271;
            font-size: 0.98rem;
            line-height: 1.75;
            margin: 0 auto 1.9rem;
            max-width: 590px;
        }

        .rqc-search-note {
            color: #746683;
            font-size: 0.82rem;
            line-height: 1.65;
            text-align: center;
            margin: 0.65rem auto 0.8rem;
            max-width: 640px;
        }

        .rqc-tool-hint {
            color: #7a6b8c;
            font-size: 0.82rem;
            text-align: center;
            margin: 0.25rem auto 0.6rem;
        }

        .rqc-compact-result {
            margin: 1.4rem 0 0.6rem;
            padding: 16px 18px;
            border: 1px solid var(--rqc-border);
            border-radius: 8px;
            background: rgba(255,255,255,0.72);
            box-shadow: 0 12px 28px rgba(76, 44, 121, 0.06);
        }

        .rqc-example-row {
            display: flex;
            justify-content: center;
            gap: 8px;
            flex-wrap: wrap;
            margin: 0.8rem 0 1rem;
        }

        .rqc-pill {
            display: inline-flex;
            align-items: center;
            border: 1px solid #ded2f3;
            background: #fbf8ff;
            border-radius: 999px;
            padding: 6px 11px;
            color: #4b3b63;
            font-size: 0.82rem;
            font-weight: 650;
        }

        .rqc-subtle-tools {
            max-width: 860px;
            margin: 0.8rem auto 0;
        }

        div[data-testid="stTextInput"] {
            max-width: 780px;
            margin: 0 auto 2.25rem;
        }

        div[data-testid="stTextInput"] input {
            min-height: 68px;
            border-radius: 999px;
            border: 1px solid #e4d7f7;
            background: rgba(255,255,255,0.92);
            box-shadow: 0 14px 34px rgba(74, 38, 124, 0.10);
            padding: 0 30px;
            font-size: 1.08rem;
        }

        div[data-testid="stButton"] {
            margin-bottom: 1.15rem;
        }

        div[data-testid="stExpander"] {
            margin-top: 0.9rem;
        }

        body:has(.rqc-minimal-hero) div[data-testid="stExpander"] {
            max-width: 300px !important;
            width: var(--rqc-tool-collapsed-width) !important;
            margin: 2.05rem auto 0 !important;
            border-radius: 18px !important;
            overflow: hidden !important;
            box-shadow: 0 12px 28px rgba(74, 38, 124, 0.07) !important;
            transition: width 180ms ease, max-width 180ms ease, box-shadow 180ms ease !important;
        }

        body:has(.rqc-minimal-hero) div[data-testid="stExpander"]:has(details[open]) {
            max-width: 820px !important;
            width: var(--rqc-search-width) !important;
            box-shadow: 0 16px 36px rgba(74, 38, 124, 0.10) !important;
        }

        body:has(.rqc-minimal-hero) div[data-testid="stExpander"] details {
            width: 100% !important;
        }

        body:has(.rqc-minimal-hero) div[data-testid="stExpander"] summary {
            min-height: 56px !important;
            padding: 0 20px !important;
        }

        body:has(.rqc-minimal-hero) div[data-testid="stExpander"] div[data-testid="stVerticalBlock"] {
            max-width: 100% !important;
        }

        div[data-testid="stTextInput"] input:focus {
            border-color: #8b5cf6;
            box-shadow: 0 16px 38px rgba(109, 40, 217, 0.16);
        }

        .rqc-home-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 12px;
            margin: 14px 0 22px;
        }

        .rqc-home-card {
            background: var(--rqc-surface);
            border: 1px solid var(--rqc-border);
            border-radius: 16px;
            padding: 15px;
            min-height: 126px;
            box-shadow: 0 12px 30px rgba(73, 42, 118, 0.06);
        }

        .rqc-home-card-title {
            color: var(--rqc-text);
            font-size: 1rem;
            font-weight: 760;
            line-height: 1.3;
        }

        .rqc-home-card-body {
            color: var(--rqc-muted);
            font-size: 0.88rem;
            line-height: 1.55;
            margin-top: 8px;
        }

        .rqc-home-card-accent {
            width: 32px;
            height: 3px;
            border-radius: 8px;
            background: var(--rqc-emerald);
            margin-bottom: 11px;
        }

        .rqc-path-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 12px;
            margin: 10px 0 12px;
        }

        .rqc-path-step {
            background: var(--rqc-surface);
            border: 1px solid var(--rqc-border);
            border-radius: 16px;
            padding: 13px 14px;
            min-height: 112px;
        }

        .rqc-path-index {
            color: var(--rqc-blue);
            font-size: 0.76rem;
            font-weight: 760;
        }

        .rqc-path-title {
            color: var(--rqc-text);
            font-size: 0.96rem;
            font-weight: 760;
            margin-top: 6px;
        }

        .rqc-path-body {
            color: var(--rqc-muted);
            font-size: 0.84rem;
            line-height: 1.5;
            margin-top: 6px;
        }

        div[data-testid="stMetric"] {
            background: var(--rqc-surface);
            border: 1px solid var(--rqc-border);
            border-radius: 16px;
            padding: 14px 16px;
            box-shadow: 0 12px 30px rgba(73, 42, 118, 0.06);
        }

        div[data-testid="stMetricLabel"] p {
            color: var(--rqc-muted);
            font-weight: 650;
        }

        div[data-testid="stMetricValue"] {
            color: var(--rqc-text);
            font-weight: 760;
        }

        div[data-testid="stAlert"] {
            border-radius: 16px;
            border: 1px solid rgba(126, 87, 194, 0.22);
        }

        .stButton > button,
        .stDownloadButton > button,
        div[data-testid="stFormSubmitButton"] button {
            border-radius: 999px;
            border: 1px solid #d8c8f0;
            font-weight: 700;
            min-height: 40px;
            box-shadow: none;
            background: rgba(255, 253, 252, 0.88);
            color: #3b235f;
        }

        .stButton > button[kind="primary"],
        .stDownloadButton > button[kind="primary"],
        div[data-testid="stFormSubmitButton"] button[kind="primary"] {
            background: var(--rqc-blue);
            border-color: var(--rqc-blue);
            color: #ffffff;
            box-shadow: 0 10px 24px rgba(109, 40, 217, 0.25);
        }

        .stButton > button:hover,
        .stDownloadButton > button:hover,
        div[data-testid="stFormSubmitButton"] button:hover {
            border-color: #b99ee8;
            background: #ffffff;
        }

        .stTextInput input,
        .stTextArea textarea,
        .stNumberInput input,
        .stSelectbox div[data-baseweb="select"] > div,
        .stDateInput input {
            border-radius: 16px;
            border-color: #d8c8f0;
            background: var(--rqc-surface);
            color: var(--rqc-text);
        }

        .stTextArea textarea {
            border-radius: 24px;
            border: 1px solid #d8c8f0;
            box-shadow:
                0 18px 44px rgba(73, 42, 118, 0.11),
                inset 0 1px 0 rgba(255, 255, 255, 0.8);
            padding: 20px 22px;
            font-size: 1rem;
            line-height: 1.65;
            background: rgba(255, 253, 252, 0.96);
        }

        div[data-testid="stTextInput"] {
            max-width: 820px !important;
            width: var(--rqc-search-width) !important;
            margin: 0 auto 2.55rem !important;
            overflow: visible !important;
        }

        div[data-testid="stTextInput"] div[data-baseweb="input"] {
            width: 100% !important;
            min-height: 72px !important;
            height: 72px !important;
            border-radius: 999px !important;
            border: 1px solid #dfd0f5 !important;
            background: rgba(255, 255, 255, 0.96) !important;
            box-shadow: 0 16px 38px rgba(74, 38, 124, 0.12) !important;
            overflow: visible !important;
        }

        div[data-testid="stTextInput"] div[data-baseweb="input"]:focus-within {
            border-color: #8b5cf6 !important;
            box-shadow: 0 18px 44px rgba(109, 40, 217, 0.18) !important;
        }

        div[data-testid="stTextInput"] input {
            width: 100% !important;
            min-height: 70px !important;
            height: 70px !important;
            line-height: 70px !important;
            border: 0 !important;
            outline: 0 !important;
            border-radius: 999px !important;
            background: transparent !important;
            box-shadow: none !important;
            padding: 0 32px !important;
            font-size: 1.08rem !important;
            color: #241a35 !important;
        }

        div[data-testid="stTextArea"] {
            max-width: 820px !important;
            width: var(--rqc-search-width) !important;
            margin: 0 auto 2.45rem !important;
            overflow: visible !important;
        }

        div[data-testid="stTextArea"] textarea {
            width: 100% !important;
            min-height: 112px !important;
            height: 112px !important;
            border-radius: var(--rqc-home-radius) !important;
            border: 1px solid #dfd0f5 !important;
            background: rgba(255, 255, 255, 0.96) !important;
            box-shadow: 0 16px 38px rgba(74, 38, 124, 0.12) !important;
            padding: 24px 30px !important;
            font-size: 1.06rem !important;
            line-height: 1.55 !important;
            color: #241a35 !important;
            resize: none !important;
        }

        div[data-testid="stTextArea"] textarea:focus {
            border-color: #8b5cf6 !important;
            box-shadow: 0 18px 44px rgba(109, 40, 217, 0.18) !important;
        }

        div[data-testid="stPopover"] > button {
            border-radius: 999px;
            border: 1px solid #d8c8f0;
            background: rgba(255, 253, 252, 0.84);
            color: #3b235f;
            min-height: 38px;
            box-shadow: none;
        }

        div[data-testid="stPopover"] > button:hover {
            border-color: #b99ee8;
            background: #ffffff;
        }

        .stTabs [data-baseweb="tab-list"] {
            gap: 6px;
            border-bottom: 1px solid var(--rqc-border);
        }

        .stTabs [data-baseweb="tab"] {
            border-radius: 8px 8px 0 0;
            padding: 9px 13px;
            font-weight: 700;
        }

        div[data-testid="stDataFrame"],
        div[data-testid="stTable"] {
            border: 1px solid var(--rqc-border);
            border-radius: 16px;
            overflow: hidden;
            box-shadow: 0 12px 30px rgba(73, 42, 118, 0.06);
        }

        hr {
            border-color: var(--rqc-border);
            margin: 1.6rem 0;
        }

        div[data-testid="stExpander"] {
            border: 1px solid var(--rqc-border);
            border-radius: 16px;
            background: var(--rqc-surface);
        }

        @media (max-width: 900px) {
            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
            }
            .rqc-minimal-hero {
                margin-top: 7rem;
                margin-bottom: 2.5rem;
            }
            .rqc-google-title {
                font-size: clamp(3.45rem, 18vw, 4.8rem);
            }
            div[data-testid="stTextArea"] textarea {
                min-height: 104px !important;
                height: 104px !important;
                padding: 22px 24px !important;
            }
            .rqc-workspace-header {
                padding: 15px;
            }
            .rqc-workspace-title {
                font-size: 1.28rem;
            }
            .rqc-home-grid {
                grid-template-columns: 1fr;
            }
            .rqc-path-grid {
                grid-template-columns: 1fr;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_brand() -> None:
    """Render the compact app identity in the sidebar."""
    st.sidebar.markdown(
        f"""
        <div class="rqc-sidebar-brand">
            <div class="rqc-sidebar-title">{html.escape(APP_NAME)}</div>
            <div class="rqc-sidebar-subtitle">AI 投研、策略研究、风险复核和模拟盘工作台</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def all_navigation_pages() -> list[str]:
    """Return the flattened page list in display order."""
    return [page for _, pages in NAVIGATION_GROUPS for page in pages]


def navigate_to(page: str) -> None:
    """Move to a different app page from a quick action."""
    if page in all_navigation_pages():
        st.session_state["current_page"] = page
        st.rerun()


def render_sidebar_navigation() -> str:
    """Render grouped navigation with persistent active state."""
    pages = all_navigation_pages()
    if st.session_state.get("current_page") not in pages:
        st.session_state["current_page"] = DEFAULT_PAGE

    st.sidebar.markdown('<div class="rqc-nav-heading">功能导航</div>', unsafe_allow_html=True)
    for group_name, group_pages in NAVIGATION_GROUPS:
        st.sidebar.markdown(
            f'<div class="rqc-nav-section">{html.escape(group_name)}</div>',
            unsafe_allow_html=True,
        )
        for page_name in group_pages:
            is_active = st.session_state["current_page"] == page_name
            if st.sidebar.button(
                page_name,
                key=f"nav_{page_name}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                st.session_state["current_page"] = page_name

    st.sidebar.markdown(
        """
        <div class="rqc-sidebar-status">
            <div class="rqc-sidebar-status-title">执行边界</div>
            <div class="rqc-sidebar-status-body">
                研究、回测、模拟盘和人工确认；不连接券商账户，不做实盘自动下单。
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    return str(st.session_state["current_page"])


def render_workspace_header(page: str) -> None:
    """Render a consistent workspace header for every page."""
    safe_page = html.escape(page)
    meta = PAGE_META.get(page, {})
    kicker = html.escape(str(meta.get("kicker", "Workspace")))
    description = html.escape(
        str(
            meta.get(
                "description",
                "面向个人投资者的研究、策略、回测、风控与人工确认工作台。",
            )
        )
    )
    chips = tuple(meta.get("chips", ("多源公开数据", "策略识别", "风险诊断", "人工确认")))
    chip_html = "\n".join(
        f'<span class="rqc-chip">{html.escape(str(chip))}</span>' for chip in chips
    )
    st.markdown(
        f"""
        <div class="rqc-workspace-header">
            <div class="rqc-workspace-kicker">{kicker} · {html.escape(APP_NAME)}</div>
            <div class="rqc-workspace-title">{safe_page}</div>
            <div class="rqc-workspace-subtitle">{description}</div>
            <div class="rqc-chip-row">
                {chip_html}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def show_risk_footer() -> None:
    """Render the required global risk disclosure."""
    st.divider()
    st.warning(GLOBAL_RISK_DISCLOSURE)


def enforce_optional_share_access() -> bool:
    """Require a simple access code when the app is launched in share mode."""
    share_code = os.getenv("TIANYUAN_SHARE_CODE", "").strip()
    if not share_code:
        return True
    if st.session_state.get("tianyuan_share_access_ok"):
        return True

    st.markdown(
        """
        <div class="rqc-minimal-hero">
            <div class="rqc-google-title">
                <span>天</span><span>元</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    entered = st.text_input(
        "访问码",
        type="password",
        placeholder="输入访问码",
        label_visibility="collapsed",
    )
    cols = st.columns([2.15, 1, 2.15])
    with cols[1]:
        unlock = st.button("进入", type="primary", use_container_width=True)
    if unlock:
        if hmac.compare_digest(entered.strip(), share_code):
            st.session_state["tianyuan_share_access_ok"] = True
            st.rerun()
        st.error("访问码不正确。")
    with st.expander("说明", expanded=False):
        st.caption("这是临时分享模式。链接和访问码只发给可信朋友；演示结束后请关闭隧道窗口。")
    return False


def load_demo_tables() -> dict[str, pd.DataFrame]:
    """Load all demo tables for UI preview."""
    return {
        "价格数据": load_prices(),
        "基本面数据": load_fundamentals(),
        "新闻数据": load_news(),
        "模拟交易": load_trades(),
    }


def load_latest_demo_prices() -> dict[str, float]:
    """Load latest close prices from local demo data."""
    prices = load_prices().sort_values("date")
    latest = prices.groupby("symbol", as_index=False).tail(1)
    return dict(zip(latest["symbol"], latest["close"]))


def format_optional_number(value: object, digits: int = 2) -> str:
    """Format an optional numeric value for Streamlit metrics."""
    numeric = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    if pd.isna(numeric):
        return "暂无"
    return f"{float(numeric):.{digits}f}"


def format_optional_percent(value: object, *, input_is_percent: bool = False) -> str:
    """Format an optional percentage value."""
    numeric = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    if pd.isna(numeric):
        return "暂无"
    number = float(numeric)
    if not input_is_percent:
        number *= 100
    return f"{number:.2f}%"


def format_money_cn(value: object) -> str:
    """Format large CNY-like values for display."""
    numeric = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    if pd.isna(numeric):
        return "暂无"
    number = float(numeric)
    if abs(number) >= 100_000_000:
        return f"{number / 100_000_000:.2f} 亿"
    if abs(number) >= 10_000:
        return f"{number / 10_000:.2f} 万"
    return f"{number:.2f}"


def format_backtest_rows(rows: list[dict[str, object]]) -> pd.DataFrame:
    """Format compact backtest rows for UI tables."""
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows).copy()
    for column in ["总收益", "最大回撤", "买入持有", "相对基准", "成交率"]:
        if column in frame.columns:
            frame[column] = frame[column].map(format_optional_percent)
    if "夏普" in frame.columns:
        frame["夏普"] = frame["夏普"].map(format_optional_number)
    for column in ["买入下限", "买入上限", "卖出阈值"]:
        if column in frame.columns:
            frame[column] = frame[column].map(format_optional_number)
    return frame


def clean_symbol_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Keep stock-code columns readable in Streamlit tables."""
    cleaned = frame.copy()
    for column in ["symbol", "股票代码", "代码"]:
        if column in cleaned.columns:
            cleaned[column] = cleaned[column].astype(str).str.replace(",", "", regex=False).str.zfill(6)
    return cleaned


def render_home() -> None:
    """Render the homepage and demo positioning."""
    st.markdown("### 工作台概览")
    st.caption(DEMO_DATA_NOTICE)
    st.markdown(
        """
        <div class="rqc-home-grid">
            <div class="rqc-home-card">
                <div class="rqc-home-card-accent"></div>
                <div class="rqc-home-card-title">公司研究</div>
                <div class="rqc-home-card-body">汇总公开行情、财务、公告、新闻和同业信息，形成可复核的研究结论与证据矩阵。</div>
            </div>
            <div class="rqc-home-card">
                <div class="rqc-home-card-accent" style="background:#2563eb;"></div>
                <div class="rqc-home-card-title">策略识别</div>
                <div class="rqc-home-card-body">把自然语言想法转换为结构化策略规则，并支持候选池信号扫描和参数检查。</div>
            </div>
            <div class="rqc-home-card">
                <div class="rqc-home-card-accent" style="background:#b7791f;"></div>
                <div class="rqc-home-card-title">回测验证</div>
                <div class="rqc-home-card-body">用历史数据观察收益、回撤、换手、滑点压力和样本外表现，避免只看单一收益数字。</div>
            </div>
            <div class="rqc-home-card">
                <div class="rqc-home-card-accent" style="background:#475569;"></div>
                <div class="rqc-home-card-title">风控复核</div>
                <div class="rqc-home-card-body">保留人工确认计划、模拟盘和复盘报告，明确本系统不连接券商、不自动下单。</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### 快速上手路径")
    st.markdown(
        """
        <div class="rqc-path-grid">
            <div class="rqc-path-step">
                <div class="rqc-path-index">STEP 01</div>
                <div class="rqc-path-title">先看公司</div>
                <div class="rqc-path-body">输入股票代码，汇总财务、估值、公告、新闻和同业证据。</div>
            </div>
            <div class="rqc-path-step">
                <div class="rqc-path-index">STEP 02</div>
                <div class="rqc-path-title">生成策略</div>
                <div class="rqc-path-body">把自然语言想法转换为结构化规则，便于回测和复核。</div>
            </div>
            <div class="rqc-path-step">
                <div class="rqc-path-index">STEP 03</div>
                <div class="rqc-path-title">扫描信号</div>
                <div class="rqc-path-body">在候选池里寻找符合规则的股票，并查看证据排序。</div>
            </div>
            <div class="rqc-path-step">
                <div class="rqc-path-index">STEP 04</div>
                <div class="rqc-path-title">复核执行</div>
                <div class="rqc-path-body">用风险诊断和人工确认计划限制冲动交易。</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    quick_cols = st.columns(4)
    if quick_cols[0].button("研究一家公司", use_container_width=True):
        navigate_to("A 股公司研究")
    if quick_cols[1].button("生成一个策略", use_container_width=True):
        navigate_to("自然语言策略生成")
    if quick_cols[2].button("扫描策略信号", use_container_width=True):
        navigate_to("策略信号扫描")
    if quick_cols[3].button("生成复核清单", use_container_width=True):
        navigate_to("人工确认计划")

    st.markdown("### 当前覆盖")
    demo_stock = get_universe_profile("demo_stock_universe")
    a_share = get_universe_profile("a_share_research_universe")
    columns = st.columns(4)
    columns[0].metric("Demo 股票样本", str(demo_stock.current_count))
    columns[1].metric("A 股研究目标", f"{a_share.target_count}+")
    columns[2].metric("策略模板", str(len(list_template_names())))
    columns[3].metric("实盘自动交易", "未开放")

    st.markdown("### 数据与执行边界")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "研究宇宙": item.display_name,
                    "市场": item.market,
                    "当前数量": item.current_count,
                    "目标数量": item.target_count or item.current_count,
                    "数据状态": item.data_status,
                    "允许实盘自动交易": "否",
                }
                for item in list_universe_profiles()
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )


def render_data_preview() -> None:
    """Render local CSV previews."""
    st.header("Demo 数据预览")
    st.caption(DEMO_DATA_NOTICE)
    with st.expander("数据源状态", expanded=False):
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "数据源": item.display_name,
                        "状态": item.status,
                        "市场范围": item.market_scope,
                        "需要授权": "是" if item.requires_authorization else "否",
                        "说明": item.note,
                    }
                    for item in list_provider_status()
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    try:
        tables = load_demo_tables()
    except Exception as exc:  # pragma: no cover - shown in UI
        st.error(str(exc))
        st.code("python scripts/generate_sample_data.py", language="bash")
        return

    selected = st.selectbox("选择数据表", list(tables.keys()))
    frame = tables[selected]
    st.dataframe(frame.head(50), use_container_width=True)
    st.caption(f"共 {len(frame):,} 行，字段：{', '.join(frame.columns)}")


def render_a_share_data_page() -> None:
    """Render optional read-only A-share data fetching."""
    st.header("A 股只读数据")
    st.caption("使用可选 AkShare 适配器拉取公开行情并缓存到本地，仅用于研究和回测准备。")
    st.warning(GLOBAL_RISK_DISCLOSURE)

    st.info("首次使用前请安装：`pip install -r requirements-data.txt`。本页不会连接券商或下单。")
    mode = st.radio("数据类型", ["市场快照", "单票历史行情"], horizontal=True)
    refresh = st.checkbox("忽略缓存重新拉取", value=False)

    provider = AkShareDataProvider()
    frame: pd.DataFrame | None = None
    if mode == "市场快照":
        if st.button("拉取 A 股市场快照", type="primary"):
            try:
                frame = provider.stock_spot(refresh=refresh)
                st.session_state.pop("last_external_fetch_error", None)
            except AkShareProviderNotConfigured as exc:
                st.session_state.pop("last_external_price_frame", None)
                st.error(str(exc))
            except Exception as exc:  # pragma: no cover - external data shown in UI
                st.session_state.pop("last_external_price_frame", None)
                st.error(f"拉取失败：{exc}")
    else:
        col1, col2, col3 = st.columns(3)
        with col1:
            symbol = st.text_input("股票代码", value="600519")
        with col2:
            start_date = st.text_input("开始日期", value="20240101")
        with col3:
            end_date = st.text_input("结束日期", value="20241231")
        adjust = st.selectbox("复权口径", ["qfq", "hfq", ""], index=0)
        if st.button("拉取历史行情", type="primary"):
            try:
                frame = provider.stock_history(
                    symbol,
                    start_date=start_date,
                    end_date=end_date,
                    adjust=adjust,
                    refresh=refresh,
                )
                st.session_state.pop("last_external_fetch_error", None)
            except AkShareProviderNotConfigured as exc:
                st.session_state.pop("last_external_price_frame", None)
                st.error(str(exc))
            except AkShareDataFetchError as exc:
                st.session_state.pop("last_external_price_frame", None)
                st.error(str(exc))
                cached_ranges = provider.history_cache_candidates(symbol, adjust=adjust)
                if cached_ranges:
                    st.info("本地找到同股票的历史行情缓存，可调整日期区间后使用。")
                    st.dataframe(pd.DataFrame(cached_ranges), use_container_width=True, hide_index=True)
            except Exception as exc:  # pragma: no cover - external data shown in UI
                st.session_state.pop("last_external_price_frame", None)
                st.error(f"拉取失败：{exc}")

    if frame is not None:
        st.session_state["last_external_price_frame"] = frame

    cached = st.session_state.get("last_external_price_frame")
    if cached is None:
        return

    summary = summarize_frame(cached)
    data_role = classify_market_frame(cached)
    st.subheader("数据摘要")
    st.json(summary)

    if data_role == "universe_fallback":
        st.info(
            "当前返回的是 A 股股票池代码表，不是实时行情快照。"
            "这通常表示 AkShare 实时行情接口暂不可用，系统已自动降级到代码/名称数据。"
        )
        st.caption(
            "股票池可用于选择标的和公司研究；价格回测请切换到“单票历史行情”拉取 OHLCV 数据。"
        )
        issues = validate_universe_frame(cached)
    else:
        issues = validate_price_frame(cached)

    if issues:
        for issue in issues:
            st.warning(issue)
    else:
        if data_role == "universe_fallback":
            st.success("股票池基础检查通过：代码和名称可用于研究入口。")
        else:
            st.success("价格数据质量检查通过。")
    st.dataframe(cached.head(200), use_container_width=True)
    if data_role == "universe_fallback":
        st.warning("股票池不包含 open/high/low/close，不能保存到本地行情库做价格回测。")
    elif st.button("保存到本地行情库"):
        try:
            inserted = MarketDataStore().upsert_prices(cached)
            st.success(f"已写入或更新 {inserted} 行到本地行情库。")
        except Exception as exc:
            st.error(f"入库失败：{exc}")


def render_a_share_company_research_page() -> None:
    """Render a structured A-share company research page."""
    st.header("A 股公司研究")
    st.caption("输入 A 股代码，聚合公开数据，帮助理解公司业务、财务、估值、行业、风险和历史表现。")
    st.warning(GLOBAL_RISK_DISCLOSURE)
    st.info("本页只做公开信息整理和研究辅助，不给出买入、卖出、目标价或收益承诺。")

    provider = AkShareDataProvider()
    universe_col1, universe_col2 = st.columns([1, 1])
    with universe_col1:
        load_universe = st.button("加载 5000+ A 股股票池")
    with universe_col2:
        refresh_universe = st.checkbox("刷新股票池缓存", value=False)
    if load_universe:
        try:
            universe = provider.stock_spot(refresh=refresh_universe)
            st.session_state["a_share_company_universe"] = universe
            st.success(f"已加载 {len(universe):,} 只 A 股股票。")
        except AkShareProviderNotConfigured as exc:
            st.error(str(exc))
        except Exception as exc:  # pragma: no cover - external data shown in UI
            st.error(f"股票池加载失败：{exc}")

    universe = st.session_state.get("a_share_company_universe")
    selected_universe_symbol = ""
    if isinstance(universe, pd.DataFrame) and not universe.empty:
        option_frame = universe[["symbol", "name"]].copy()
        option_frame["symbol"] = option_frame["symbol"].astype(str).str.zfill(6)
        option_frame["label"] = option_frame["symbol"] + "  " + option_frame["name"].astype(str)
        selected_label = st.selectbox("从全市场股票池选择", option_frame["label"].to_list())
        selected_universe_symbol = selected_label.split()[0]

    col1, col2, col3 = st.columns([1.2, 1, 1])
    with col1:
        symbol = st.text_input(
            "股票代码",
            value=selected_universe_symbol or "600519",
            help="请输入 6 位 A 股代码，例如 600519 或 000001。",
        )
    with col2:
        history_days = st.number_input("历史表现天数", min_value=60, max_value=1825, value=365, step=30)
    with col3:
        refresh = st.checkbox("忽略缓存重新拉取", value=False)

    if not st.button("生成公司研究分析", type="primary"):
        return

    try:
        research = build_company_research(
            symbol,
            provider=provider,
            refresh=refresh,
            history_days=int(history_days),
        )
    except AkShareProviderNotConfigured as exc:
        st.error(str(exc))
        return
    except Exception as exc:  # pragma: no cover - external data shown in UI
        st.error(f"分析失败：{exc}")
        return

    st.session_state["last_company_research"] = research

    title = f"{research.name or research.symbol}（{research.symbol}）"
    st.subheader(title)
    metric_cols = st.columns(5)
    metric_cols[0].metric("行业", research.industry or "暂无")
    metric_cols[1].metric("PE(TTM)", format_optional_number(research.valuation.get("pe_ttm")))
    metric_cols[2].metric("PB", format_optional_number(research.valuation.get("pb")))
    metric_cols[3].metric(
        "区间涨跌",
        format_percent(research.history_metrics.get("total_return", 0.0))
        if research.history_metrics
        else "暂无",
    )
    metric_cols[4].metric(
        "最大回撤",
        format_percent(research.history_metrics.get("max_drawdown", 0.0))
        if research.history_metrics
        else "暂无",
    )
    score_cols = st.columns(4)
    score_cols[0].metric("数据完整度", f"{research.scorecard.get('data_completeness_score', 0)}")
    score_cols[1].metric("财务质量", f"{research.scorecard.get('financial_quality_score', 0)}")
    score_cols[2].metric("估值温度", str(research.scorecard.get("valuation_temperature", "暂无")))
    score_cols[3].metric("价格风险", str(research.scorecard.get("price_risk", "暂无")))

    tab_overview, tab_financial, tab_history, tab_news, tab_peers, tab_risk, tab_report = st.tabs(
        ["结构化分析", "财务与估值", "历史表现", "新闻公告", "同业对比", "风险与来源", "汇总报告"]
    )

    with tab_overview:
        st.markdown("#### 研究仪表盘")
        st.dataframe(
            pd.DataFrame(
                [
                    {"项目": "数据完整度", "结果": f"{research.scorecard.get('data_completeness_score', 0)} / 100"},
                    {"项目": "财务质量", "结果": f"{research.scorecard.get('financial_quality_score', 0)} / 100"},
                    {"项目": "估值温度", "结果": research.scorecard.get("valuation_temperature", "暂无")},
                    {"项目": "价格风险", "结果": research.scorecard.get("price_risk", "暂无")},
                    {"项目": "研究可用性", "结果": research.scorecard.get("research_readiness", "暂无")},
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
        st.markdown("#### 核心结论")
        for item in research.executive_summary:
            st.markdown(f"- {item}")
        st.markdown("#### 证据矩阵")
        evidence_frame = pd.DataFrame(research.evidence_matrix)
        if not evidence_frame.empty:
            visible_columns = [
                column
                for column in ["信息模块", "状态", "来源", "记录数", "最新日期", "用于判断", "局限"]
                if column in evidence_frame.columns
            ]
            st.dataframe(evidence_frame[visible_columns], use_container_width=True, hide_index=True)
        data_quality = research.data_quality
        if data_quality:
            st.markdown("#### 数据质量")
            quality_rows = [
                {"项目": "质量评分", "结果": f"{data_quality.get('quality_score', '暂无')} / 100"},
                {
                    "项目": "可用模块",
                    "结果": f"{data_quality.get('usable_blocks', '暂无')} / {data_quality.get('total_blocks', '暂无')}",
                },
                {"项目": "数据边界", "结果": data_quality.get("source_policy", "暂无")},
            ]
            st.dataframe(pd.DataFrame(quality_rows), use_container_width=True, hide_index=True)
            for limitation in data_quality.get("limitations", [])[:4]:
                st.caption(f"数据限制：{limitation}")
        st.markdown("#### 分项结论")
        conclusion_rows = [
            ("业务定位", research.business_summary),
            ("财务质量", research.financial_summary),
            ("估值状态", research.valuation_summary),
            ("历史表现", research.historical_summary),
        ]
        for label, text in conclusion_rows:
            st.markdown(f"**{label}：** {text}")
        st.markdown("#### 业务")
        st.write(research.business_summary)
        st.markdown("#### 财务")
        st.write(research.financial_summary)
        st.markdown("#### 估值")
        st.write(research.valuation_summary)
        st.markdown("#### 行业")
        st.write(research.industry_summary)
        st.markdown("#### 历史表现")
        st.write(research.historical_summary)

    with tab_financial:
        st.markdown("#### 估值快照")
        valuation_frame = pd.DataFrame(
            [
                {"指标": "最新价", "数值": format_optional_number(research.valuation.get("close"))},
                {"指标": "PE(TTM)", "数值": format_optional_number(research.valuation.get("pe_ttm"))},
                {"指标": "PB", "数值": format_optional_number(research.valuation.get("pb"))},
                {"指标": "总市值", "数值": format_money_cn(research.valuation.get("market_cap"))},
                {"指标": "流通市值", "数值": format_money_cn(research.valuation.get("float_market_cap"))},
                {
                    "指标": "EPS TTM 估算",
                    "数值": format_optional_number(research.valuation.get("eps_ttm_estimated")),
                },
                {
                    "指标": "每股净资产",
                    "数值": format_optional_number(research.valuation.get("book_value_per_share")),
                },
            ]
        )
        st.dataframe(valuation_frame, use_container_width=True, hide_index=True)
        valuation_basis = research.valuation.get("valuation_basis") or []
        for item in valuation_basis:
            st.caption(f"估值口径：{item}")
        capital = research.capital_structure
        capital_frame = pd.DataFrame(
            [
                {"指标": "总股本", "数值": format_money_cn(capital.get("total_shares"))},
                {"指标": "流通股", "数值": format_money_cn(capital.get("float_shares"))},
                {"指标": "流通比例", "数值": format_optional_percent(capital.get("float_ratio"))},
                {"指标": "总市值", "数值": format_money_cn(capital.get("total_market_cap"))},
                {"指标": "流通市值", "数值": format_money_cn(capital.get("float_market_cap"))},
            ]
        )
        st.markdown("#### 股本与市值")
        st.dataframe(capital_frame, use_container_width=True, hide_index=True)
        financial_frame = pd.DataFrame(research.tables.get("financials", []))
        if financial_frame.empty:
            st.info("暂无财务指标表。")
        else:
            st.markdown("#### 财务趋势诊断")
            trend_rows = []
            for metric, values in research.financial_trends.items():
                if metric == "period_count" or not isinstance(values, dict):
                    continue
                trend_rows.append(
                    {
                        "指标": metric,
                        "最新": format_optional_number(values.get("latest")),
                        "上一期": format_optional_number(values.get("previous")),
                        "变化": format_optional_number(values.get("change")),
                        "方向": values.get("direction", "暂无"),
                        "近五期均值": format_optional_number(values.get("recent_average")),
                    }
                )
            st.dataframe(pd.DataFrame(trend_rows), use_container_width=True, hide_index=True)
            st.markdown("#### 财务指标")
            display_columns = [
                column
                for column in [
                    "symbol",
                    "report_date",
                    "摊薄每股收益(元)",
                    "每股净资产_调整后(元)",
                    "净资产收益率(%)",
                    "资产负债率(%)",
                    "营业收入同比增长率(%)",
                    "净利润同比增长率(%)",
                    "每股经营性现金流(元)",
                ]
                if column in financial_frame.columns
            ]
            st.dataframe(
                clean_symbol_columns(financial_frame[display_columns].head(8)),
                use_container_width=True,
                hide_index=True,
            )
        profile_frame = pd.DataFrame(research.tables.get("profile", []))
        if not profile_frame.empty:
            st.markdown("#### 公司基础资料")
            st.dataframe(clean_symbol_columns(profile_frame), use_container_width=True, hide_index=True)

    with tab_history:
        history_frame = pd.DataFrame(research.tables.get("history", []))
        if history_frame.empty:
            st.info("暂无历史行情。")
        else:
            history_frame["date"] = pd.to_datetime(history_frame["date"], errors="coerce")
            history_frame["close"] = pd.to_numeric(history_frame["close"], errors="coerce")
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=history_frame["date"],
                    y=history_frame["close"],
                    mode="lines",
                    name="收盘价",
                )
            )
            fig.update_layout(height=420, margin=dict(l=8, r=8, t=32, b=8), yaxis_title="价格")
            st.plotly_chart(fig, use_container_width=True)
            performance_frame = pd.DataFrame(
                [
                    {"指标": "区间涨跌", "数值": format_optional_percent(research.history_metrics.get("total_return"))},
                    {"指标": "最大回撤", "数值": format_optional_percent(research.history_metrics.get("max_drawdown"))},
                    {"指标": "年化波动", "数值": format_optional_percent(research.history_metrics.get("volatility"))},
                    {"指标": "近20日涨跌", "数值": format_optional_percent(research.history_metrics.get("return_20d"))},
                    {"指标": "近60日涨跌", "数值": format_optional_percent(research.history_metrics.get("return_60d"))},
                    {"指标": "近120日涨跌", "数值": format_optional_percent(research.history_metrics.get("return_120d"))},
                    {"指标": "20日均线", "数值": format_optional_number(research.history_metrics.get("ma_20"))},
                    {"指标": "60日均线", "数值": format_optional_number(research.history_metrics.get("ma_60"))},
                ]
            )
            st.dataframe(performance_frame, use_container_width=True, hide_index=True)
            history_display_columns = [
                column
                for column in ["date", "symbol", "open", "high", "low", "close", "volume", "amount", "turnover_rate"]
                if column in history_frame.columns
            ]
            st.dataframe(
                clean_symbol_columns(history_frame[history_display_columns].tail(80)),
                use_container_width=True,
                hide_index=True,
            )

    with tab_news:
        st.markdown("#### 新闻摘要")
        st.write(research.news_summary)
        news_frame = pd.DataFrame(research.tables.get("news", []))
        if news_frame.empty:
            st.info("暂无新闻列表。")
        else:
            st.markdown("#### 新闻主题")
            topic_rows = [
                {"主题": key, "次数": value}
                for key, value in research.news_topics.items()
                if key != "highlights"
            ]
            st.dataframe(pd.DataFrame(topic_rows), use_container_width=True, hide_index=True)
            for highlight in research.news_topics.get("highlights", []):
                st.caption(f"新闻线索：{highlight}")
            news_display_columns = [
                column
                for column in ["date", "symbol", "title", "source_name", "url"]
                if column in news_frame.columns
            ]
            st.dataframe(
                clean_symbol_columns(news_frame[news_display_columns]),
                use_container_width=True,
                hide_index=True,
            )
        st.markdown("#### 公告摘要")
        st.write(research.announcement_summary)
        announcement_frame = pd.DataFrame(research.tables.get("announcements", []))
        if announcement_frame.empty:
            st.info("暂无公告列表。")
        else:
            st.markdown("#### 公告主题")
            announcement_topic_rows = [
                {"主题": key, "次数": value}
                for key, value in research.announcement_topics.items()
                if key != "highlights"
            ]
            st.dataframe(pd.DataFrame(announcement_topic_rows), use_container_width=True, hide_index=True)
            for highlight in research.announcement_topics.get("highlights", []):
                st.caption(f"公告线索：{highlight}")
            st.dataframe(clean_symbol_columns(announcement_frame), use_container_width=True, hide_index=True)

    with tab_peers:
        peers_frame = pd.DataFrame(research.tables.get("peers", []))
        if peers_frame.empty:
            st.info(
                "暂无同业成份数据。当前公开接口返回的申万/东财行业名称可能不完全一致，"
                "后续可接入行业映射表或 Wind/同花顺/Tushare 授权数据增强同业对比。"
            )
        else:
            st.markdown("#### 同业位置")
            peer_position_frame = pd.DataFrame(
                [
                    {"指标": "可比公司数量", "数值": research.peer_comparison.get("peer_count", 0)},
                    {
                        "指标": "PE 同业分位",
                        "数值": format_optional_percent(research.peer_comparison.get("pe_percentile")),
                    },
                    {
                        "指标": "PB 同业分位",
                        "数值": format_optional_percent(research.peer_comparison.get("pb_percentile")),
                    },
                    {
                        "指标": "市值同业分位",
                        "数值": format_optional_percent(
                            research.peer_comparison.get("market_cap_percentile")
                        ),
                    },
                ]
            )
            st.dataframe(peer_position_frame, use_container_width=True, hide_index=True)
            for label in research.peer_comparison.get("labels", []):
                st.caption(f"同业观察：{label}")
            st.dataframe(clean_symbol_columns(peers_frame), use_container_width=True, hide_index=True)
            if {"pe_ttm", "pb", "name"}.issubset(peers_frame.columns):
                scatter = go.Figure()
                scatter.add_trace(
                    go.Scatter(
                        x=pd.to_numeric(peers_frame["pb"], errors="coerce"),
                        y=pd.to_numeric(peers_frame["pe_ttm"], errors="coerce"),
                        mode="markers+text",
                        text=peers_frame["name"],
                        textposition="top center",
                        marker=dict(size=10),
                    )
                )
                scatter.update_layout(
                    height=420,
                    margin=dict(l=8, r=8, t=32, b=8),
                    xaxis_title="PB",
                    yaxis_title="PE(TTM)",
                )
                st.plotly_chart(scatter, use_container_width=True)

    with tab_risk:
        st.markdown("#### 风险观察")
        for risk in research.risks:
            st.warning(risk)
        st.markdown("#### 人工复核清单")
        for item in research.review_checklist:
            st.markdown(f"- {item}")
        if research.data_quality.get("limitations"):
            st.markdown("#### 数据质量限制")
            for limitation in research.data_quality["limitations"]:
                st.warning(limitation)
        st.markdown("#### 数据来源")
        for source in research.data_sources:
            st.info(_display_source(source))
        if research.warnings:
            st.markdown("#### 数据缺口")
            for warning in research.warnings:
                st.warning(warning)

    with tab_report:
        st.markdown(research.report_markdown)
        payload = research.model_dump_json(indent=2) if hasattr(research, "model_dump_json") else research.json(indent=2)
        st.download_button(
            "下载结构化分析 JSON",
            data=payload,
            file_name=f"a_share_company_research_{research.symbol}.json",
            mime="application/json",
        )
        st.download_button(
            "下载公司研究报告 Markdown",
            data=research.report_markdown,
            file_name=f"a_share_company_research_{research.symbol}.md",
            mime="text/markdown",
        )


def render_a_share_backtest_page() -> None:
    """Render a price-only A-share backtest from the local market-data store."""
    st.header("A 股价格回测")
    st.caption("使用本地行情库中的 A 股价格数据运行均线趋势回测。当前不支持基本面策略。")
    st.warning(STRATEGY_RISK_DISCLOSURE)

    store = MarketDataStore()
    coverage = store.list_symbols()
    if coverage.empty:
        st.info("本地行情库为空。请先到 “A 股只读数据” 页面拉取历史行情并保存入库。")
        return

    st.subheader("本地行情库覆盖")
    st.dataframe(coverage, use_container_width=True, hide_index=True)

    symbols = st.multiselect("选择标的", coverage["symbol"].to_list(), default=coverage["symbol"].head(3).to_list())
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        start_date = st.text_input("开始日期", value=str(coverage["start_date"].min()))
    with col2:
        end_date = st.text_input("结束日期", value=str(coverage["end_date"].max()))
    with col3:
        short_ma = st.number_input("短均线", min_value=2, max_value=120, value=20, step=1)
    with col4:
        long_ma = st.number_input("长均线", min_value=3, max_value=250, value=60, step=1)
    run_stress = st.checkbox("同时运行滑点压力测试", value=True)
    run_walk_forward = st.checkbox("同时运行 Walk-forward 样本外验证", value=False)
    if run_walk_forward:
        wf_col1, wf_col2 = st.columns(2)
        with wf_col1:
            walk_train_size = st.number_input("训练窗口交易日", min_value=20, max_value=500, value=120, step=10)
        with wf_col2:
            walk_test_size = st.number_input("样本外窗口交易日", min_value=5, max_value=120, value=30, step=5)
    else:
        walk_train_size = 120
        walk_test_size = 30
    save_record = st.checkbox("保存实验记录 JSON", value=False)

    if not st.button("运行 A 股价格回测", type="primary"):
        return

    if not symbols:
        st.error("请至少选择一个标的。")
        return
    if short_ma >= long_ma:
        st.error("短均线周期必须小于长均线周期。")
        return

    prices = store.load_prices(
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        source="akshare.stock_zh_a_hist",
        adjust="qfq",
    )
    if prices.empty:
        st.error("所选条件下没有价格数据。")
        return

    try:
        strategy = parse_strategy_text(
            f"{int(short_ma)}日均线上穿{int(long_ma)}日均线的均线趋势策略",
            rebalance_frequency="weekly",
        ).strategy
        strategy.target_holding_count = min(max(len(symbols), 1), 10)
        result = run_price_only_backtest(
            strategy,
            prices,
            start_date=start_date,
            end_date=end_date,
        )
    except Exception as exc:
        st.error(str(exc))
        return

    st.session_state["last_backtest"] = result
    st.session_state["last_strategy"] = strategy
    metric_cols = st.columns(5)
    metric_cols[0].metric("总收益", format_percent(result.metrics.total_return))
    metric_cols[1].metric("年化收益", format_percent(result.metrics.annual_return))
    metric_cols[2].metric("最大回撤", format_percent(result.metrics.max_drawdown))
    metric_cols[3].metric("年化波动", format_percent(result.metrics.volatility))
    metric_cols[4].metric("夏普比率", f"{result.metrics.sharpe_ratio:.2f}")

    equity_frame = pd.DataFrame(result.equity_curve)
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=equity_frame["date"],
            y=equity_frame["equity"],
            mode="lines",
            name="A 股价格策略净值",
        )
    )
    fig.update_layout(height=420, margin=dict(l=8, r=8, t=32, b=8), yaxis_title="净值")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("调仓记录")
    st.dataframe(pd.DataFrame(result.holdings_history), use_container_width=True)
    if run_stress:
        stress = run_friction_stress(
            strategy,
            lambda scenario_strategy: run_price_only_backtest(
                scenario_strategy,
                prices,
                start_date=start_date,
                end_date=end_date,
            ),
        )
        stress_frame = friction_rows_to_frame(stress.rows)
        for column in ["total_return", "annual_return", "max_drawdown", "volatility"]:
            stress_frame[column] = stress_frame[column].map(format_percent)
        stress_frame["sharpe_ratio"] = stress_frame["sharpe_ratio"].map(lambda value: f"{value:.2f}")
        st.subheader("滑点压力测试")
        st.dataframe(stress_frame, use_container_width=True, hide_index=True)

    if run_walk_forward:
        try:
            walk_forward = run_walk_forward_validation(
                strategy,
                lambda variant, split_start, split_end: run_price_only_backtest(
                    variant,
                    prices,
                    start_date=split_start,
                    end_date=split_end,
                ),
                prices["date"],
                train_size=int(walk_train_size),
                test_size=int(walk_test_size),
            )
        except ValueError as exc:
            st.warning(str(exc))
        else:
            st.session_state["last_walk_forward"] = walk_forward
            walk_frame = walk_forward_rows_to_frame(walk_forward.rows)
            walk_display = walk_frame.copy()
            walk_display["selected_params"] = walk_display["selected_params"].map(str)
            for column in [
                "train_total_return",
                "train_max_drawdown",
                "test_total_return",
                "test_annual_return",
                "test_max_drawdown",
                "test_volatility",
            ]:
                walk_display[column] = walk_display[column].map(format_percent)
            for column in ["train_sharpe_ratio", "test_sharpe_ratio"]:
                walk_display[column] = walk_display[column].map(lambda value: f"{value:.2f}")
            st.subheader("Walk-forward 样本外验证")
            st.dataframe(walk_display, use_container_width=True, hide_index=True)
            with st.expander("Walk-forward warnings", expanded=False):
                for warning in walk_forward.warnings:
                    st.warning(warning)

    if save_record:
        record = build_experiment_record(
            name="a_share_price_backtest",
            strategy_name=result.strategy_name,
            data_source="akshare.stock_zh_a_hist",
            symbols=symbols,
            start_date=result.start_date,
            end_date=result.end_date,
            assumptions=result.assumptions,
            warnings=result.warnings,
            metrics={
                "total_return": result.metrics.total_return,
                "annual_return": result.metrics.annual_return,
                "max_drawdown": result.metrics.max_drawdown,
                "volatility": result.metrics.volatility,
                "sharpe_ratio": result.metrics.sharpe_ratio,
            },
        )
        path = save_experiment_record(record)
        st.success(f"实验记录已保存：{path}")
    with st.expander("假设与警告", expanded=True):
        for assumption in result.assumptions:
            st.info(assumption)
        for warning in result.warnings:
            st.warning(warning)


def _legacy_render_ai_copilot_page() -> None:
    """Render the RAG-enabled investing copilot."""
    examples = [
        ("分析 002851", "帮我分析 002851 的主营业务、财务质量、估值和主要风险，列出证据来源"),
        ("回测麦格米特", STRATEGY_EXAMPLES[0].prompt),
        ("解释最大回撤", "什么是最大回撤？为什么回测收益高但仍然可能有风险？"),
        ("生成低估值策略", STRATEGY_EXAMPLES[1].prompt),
    ]
    st.markdown(
        """
        <div class="rqc-minimal-hero">
            <div class="rqc-google-title">
                <span>猴</span><span>哥</span>
            </div>
            <div class="rqc-minimal-subtitle">
                输入一句普通话，系统自动理解策略、补数据、做历史回测，并输出小白能看懂的报告。
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    question = st.text_area(
        "输入你的投研问题",
        value=st.session_state.get("copilot_question", ""),
        height=120,
        placeholder="例如：麦格米特高于20低于30就买入，高于40卖出，帮我回测，并用小白能懂的话解释风险",
        label_visibility="collapsed",
    )
    st.markdown(
        """
        <div class="rqc-search-note">
            输入后会先展示“我理解的策略”，再给回测结果和小白摘要。仅用于研究和模拟复盘；不连接券商账户，不自动下单。
        </div>
        """,
        unsafe_allow_html=True,
    )
    sample_cols = st.columns(2)
    for index, (label, example) in enumerate(examples):
        if sample_cols[index % 2].button(label, use_container_width=True):
            st.session_state["copilot_question"] = example
            st.rerun()

    uploaded_files = []
    camera_capture = None
    prefer_llm = True
    refresh_company = False
    allow_web = False
    use_memory = True
    tool_cols = st.columns([1.4, 1, 1, 1.4])
    with tool_cols[1]:
        examples_popover = st.popover("示例")
    with tool_cols[2]:
        settings_popover = st.popover("设置")
    with examples_popover:
        st.dataframe(pd.DataFrame(strategy_examples_as_rows()), use_container_width=True, hide_index=True)

    with settings_popover:
        st.caption(f"LLM 状态：{configured_llm_provider()}。如需启用 DeepSeek，请设置环境变量 DEEPSEEK_API_KEY。")
        uploaded_files = st.file_uploader(
            "上传补充材料（txt/md/csv/json 会纳入上下文；图片/录音文件先作为附件记录）",
            type=["txt", "md", "csv", "json", "png", "jpg", "jpeg", "webp", "mp3", "wav", "m4a"],
            accept_multiple_files=True,
        )
        if hasattr(st, "camera_input"):
            camera_capture = st.camera_input("拍照上传纸质策略或截图（可选）")
        col1, col2, col3 = st.columns(3)
        with col1:
            prefer_llm = st.checkbox("优先使用 DeepSeek 综合回答", value=True)
        with col2:
            refresh_company = st.checkbox("公司问题忽略缓存重新拉取", value=False)
        with col3:
            allow_web = st.checkbox("允许现场网页搜索补充 RAG", value=False)
        memory_col1, memory_col2 = st.columns(2)
        with memory_col1:
            use_memory = st.checkbox("使用最近对话上下文", value=True)
        with memory_col2:
            if st.button("清空对话记忆", use_container_width=True):
                st.session_state["copilot_history"] = []
                st.success("已清空当前会话记忆。")

    def execute_copilot_query(raw_question: str) -> None:
        """Run the copilot and persist the result in session state."""
        attachment_files = list(uploaded_files or [])
        if camera_capture is not None:
            attachment_files.append(camera_capture)
        attachment_context = build_attachment_context(attachment_files)
        full_question = raw_question
        history = st.session_state.get("copilot_history", [])
        if use_memory and history:
            recent_context = "\n\n".join(
                f"上一轮问题：{item['question']}\n上一轮摘要：{item['answer'][:500]}"
                for item in history[-3:]
            )
            full_question = f"最近对话上下文：\n{recent_context}\n\n当前问题：\n{full_question}"
        if attachment_context.text:
            full_question = f"{full_question}\n\n用户上传附件上下文：\n{attachment_context.text}"
        with st.spinner("正在理解策略、检索证据并生成结果..."):
            result = run_investment_copilot(
                full_question,
                prefer_llm=prefer_llm,
                refresh_company=refresh_company,
                allow_web=allow_web,
            )
        if attachment_context.summary != "无附件":
            result.warnings.extend([f"附件：{attachment_context.summary}", *attachment_context.warnings])
        st.session_state["last_copilot_result"] = result
        st.session_state["last_plain_copilot_question"] = raw_question
        st.session_state["copilot_question"] = raw_question
        history = st.session_state.setdefault("copilot_history", [])
        history.append({"question": raw_question, "answer": result.answer})
        st.session_state["copilot_history"] = history[-8:]

    action_cols = st.columns([1.4, 1, 1, 1.4])
    with action_cols[1]:
        run_clicked = st.button("生成结果", type="primary", use_container_width=True)
    with action_cols[2]:
        if st.button("清空", use_container_width=True):
            st.session_state["copilot_question"] = ""
            st.session_state["last_copilot_result"] = None
            st.rerun()
    if run_clicked:
        if question.strip():
            execute_copilot_query(question)
        else:
            st.warning("先输入一个股票、公司或策略想法；也可以点上面的样例。")

    result = st.session_state.get("last_copilot_result")
    if not result:
        return

    payload = result.payload if isinstance(result.payload, dict) else {}
    interpretation = payload.get("strategy_interpretation") if payload else None
    beginner_result = payload.get("beginner_result") if payload else None
    if isinstance(interpretation, dict) and interpretation:
        st.markdown("### 我理解的策略")
        st.dataframe(
            pd.DataFrame(
                [{"项目": key, "结果": value} for key, value in interpretation.items()]
            ),
            use_container_width=True,
            hide_index=True,
        )
    if isinstance(beginner_result, dict) and beginner_result:
        st.markdown("### 小白摘要")
        if beginner_result.get("一句话结论"):
            st.success(str(beginner_result["一句话结论"]))
        risk_text = str(beginner_result.get("风险等级", ""))
        if risk_text:
            if "高风险" in risk_text or "中高风险" in risk_text:
                st.warning(risk_text)
            else:
                st.info(risk_text)
        next_steps = beginner_result.get("下一步复核")
        if isinstance(next_steps, list) and next_steps:
            st.markdown("**下一步先复核：**")
            for item in next_steps:
                st.markdown(f"- {item}")

    with st.expander("这不是我的意思？修改后重新跑", expanded=False):
        corrected_question = st.text_area(
            "把问题改成你真正想问的",
            value=st.session_state.get("last_plain_copilot_question", question),
            height=100,
            key="copilot_correction_text",
        )
        if st.button("按修改后的问题重新运行", use_container_width=True):
            execute_copilot_query(corrected_question)
            st.rerun()

    st.markdown("### 回答")
    st.markdown(sanitize_investment_output(result.answer))
    metric_cols = st.columns(3)
    metric_cols[0].metric("路由意图", result.route.intent)
    metric_cols[1].metric("回答来源", result.provider)
    metric_cols[2].metric("证据条数", str(len(result.retrieved_documents)))

    quality_gate = payload.get("quality_gate") if payload else None
    if isinstance(quality_gate, dict) and quality_gate:
        st.markdown("### Agent 质量复核")
        quality_cols = st.columns(3)
        quality_cols[0].metric("质量评分", f"{quality_gate.get('score', '暂无')} / 100")
        quality_cols[1].metric("状态", str(quality_gate.get("status", "暂无")))
        quality_cols[2].metric("人工复核", "需要" if quality_gate.get("requires_human_review") else "暂无")
        for finding in (quality_gate.get("findings") or [])[:3]:
            st.caption(finding)

    metrics = {}
    if payload:
        metrics = payload.get("metrics") or payload.get("backtest_metrics") or {}
    if metrics:
        st.markdown("### 小白结果卡")
        card_cols = st.columns(4)
        if "total_return" in metrics:
            card_cols[0].metric("历史总收益", format_percent(float(metrics["total_return"])))
        if "max_drawdown" in metrics:
            card_cols[1].metric("最大回撤", format_percent(float(metrics["max_drawdown"])))
        if "sharpe_ratio" in metrics:
            card_cols[2].metric("夏普比率", f"{float(metrics['sharpe_ratio']):.2f}")
        if "trade_count" in metrics:
            card_cols[3].metric("交易次数", str(metrics["trade_count"]))

        professional_cols = st.columns(4)
        if "annualized_return" in metrics:
            professional_cols[0].metric("年化收益", format_percent(float(metrics["annualized_return"])))
        if "volatility" in metrics:
            professional_cols[1].metric("年化波动", format_percent(float(metrics["volatility"])))
        if "benchmark_return" in metrics:
            professional_cols[2].metric("买入持有收益", format_percent(float(metrics["benchmark_return"])))
        if "exposure_ratio" in metrics:
            professional_cols[3].metric("持仓时间占比", format_percent(float(metrics["exposure_ratio"])))

        compare_cols = st.columns(4)
        if "benchmark_return" in metrics and "total_return" in metrics:
            active_return = float(metrics["total_return"]) - float(metrics["benchmark_return"])
            compare_cols[0].metric("相对买入持有", format_percent(active_return))
        if "benchmark_max_drawdown" in metrics:
            compare_cols[1].metric("买入持有回撤", format_percent(float(metrics["benchmark_max_drawdown"])))
        if "benchmark_sharpe_ratio" in metrics:
            compare_cols[2].metric("买入持有夏普", f"{float(metrics['benchmark_sharpe_ratio']):.2f}")
        win_rate = metrics.get("win_rate")
        compare_cols[3].metric(
            "完整交易胜率",
            format_percent(float(win_rate)) if win_rate is not None else "暂无闭环",
        )

        data_quality = payload.get("data_quality") if payload else None
        if isinstance(data_quality, dict) and data_quality:
            st.markdown("### 回测可信度")
            quality_cols = st.columns(4)
            quality_cols[0].metric("数据质量", f"{data_quality.get('quality_score', '暂无')} / 100")
            quality_cols[1].metric("样本跨度", f"{float(data_quality.get('coverage_years', 0.0)):.1f} 年")
            quality_cols[2].metric("交易日样本", str(data_quality.get("deduped_rows", data_quality.get("raw_rows", "暂无"))))
            quality_cols[3].metric("真实行情占比", format_optional_percent(data_quality.get("real_data_ratio")))
            st.dataframe(
                pd.DataFrame(
                    [
                        {"口径": "起止日期", "说明": f"{data_quality.get('start_date', '暂无')} 至 {data_quality.get('end_date', '暂无')}"},
                        {"口径": "可信度结论", "说明": data_quality.get("credibility_label", "暂无")},
                        {"口径": "数据来源", "说明": "、".join(data_quality.get("sources", [])) or "未标注"},
                        {"口径": "复权口径", "说明": "、".join(data_quality.get("adjusts", [])) or "未标注"},
                        {"口径": "缺失字段", "说明": "、".join(data_quality.get("missing_market_fields", [])) or "无明显缺失"},
                        {"口径": "重复记录处理", "说明": f"原始重复 {data_quality.get('duplicate_rows', 0)} 条，按真实行情、前复权、来源优先级去重"},
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
            notes = data_quality.get("notes") or []
            if notes:
                for note in notes[:4]:
                    st.warning(str(note))

        execution_quality = payload.get("execution_quality") if payload else None
        if isinstance(execution_quality, dict) and execution_quality:
            st.markdown("### 成交执行质量")
            execution_cols = st.columns(4)
            execution_cols[0].metric("信号总数", str(execution_quality.get("total_signals", 0)))
            execution_cols[1].metric("实际成交", str(execution_quality.get("executed_trades", 0)))
            execution_cols[2].metric("约束拦截", str(execution_quality.get("rejected_signals", 0)))
            execution_cols[3].metric("成交率", format_optional_percent(execution_quality.get("execution_rate")))
            st.dataframe(
                pd.DataFrame(
                    [
                        {"口径": "交易约束", "说明": execution_quality.get("constraint_model", "日线近似成交约束")},
                        {"口径": "涨停日", "说明": f"{execution_quality.get('limit_up_days', 0)} 天"},
                        {"口径": "跌停日", "说明": f"{execution_quality.get('limit_down_days', 0)} 天"},
                        {"口径": "停牌/无成交量", "说明": f"{execution_quality.get('suspended_days', 0)} 天"},
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
            rejected_signals = payload.get("rejected_signals") if payload else None
            if rejected_signals:
                with st.expander("查看成交失败信号", expanded=True):
                    st.dataframe(
                        pd.DataFrame(rejected_signals),
                        use_container_width=True,
                        hide_index=True,
                    )

        robustness_checks = payload.get("robustness_checks") if payload else None
        if isinstance(robustness_checks, dict) and robustness_checks:
            st.markdown("### 稳健性快检")
            sensitivity = robustness_checks.get("sensitivity") or {}
            sensitivity_summary = sensitivity.get("summary") or {}
            sample_split = robustness_checks.get("sample_split") or {}
            sample_summary = sample_split.get("summary") or {}
            robust_cols = st.columns(4)
            robust_cols[0].metric(
                "稳健性评分",
                f"{robustness_checks.get('robustness_score', '暂无')} / 100",
            )
            robust_cols[1].metric("结论", str(robustness_checks.get("robustness_label", "暂无")))
            robust_cols[2].metric(
                "正收益场景",
                f"{sensitivity_summary.get('positive_count', 0)} / {sensitivity_summary.get('scenario_count', 0)}",
            )
            if sample_split.get("available"):
                robust_cols[3].metric(
                    "样本外收益",
                    format_optional_percent(sample_summary.get("test_total_return")),
                )
            else:
                robust_cols[3].metric("样本外收益", "样本不足")
            if sensitivity_summary.get("conclusion"):
                st.info(str(sensitivity_summary["conclusion"]))
            sensitivity_rows = sensitivity.get("rows") or []
            if sensitivity_rows:
                st.markdown("#### 参数敏感性")
                st.dataframe(
                    format_backtest_rows(sensitivity_rows),
                    use_container_width=True,
                    hide_index=True,
                )
            if sample_split.get("available"):
                st.markdown("#### 样本外验证")
                st.dataframe(
                    format_backtest_rows(sample_split.get("rows") or []),
                    use_container_width=True,
                    hide_index=True,
                )
                if sample_summary.get("conclusion"):
                    st.info(str(sample_summary["conclusion"]))
            else:
                st.caption(str(sample_split.get("reason", "样本不足，暂不做样本外拆分。")))

        assumptions = payload.get("assumptions") if payload else None
        if assumptions:
            with st.expander("回测假设", expanded=False):
                for assumption in assumptions:
                    st.markdown(f"- {assumption}")

        elapsed_ms = payload.get("elapsed_ms") if payload else None
        if elapsed_ms is not None:
            st.caption(f"本次本地快速回测耗时约 {int(elapsed_ms)} 毫秒，重复查询会优先使用缓存。")

        equity_curve = payload.get("equity_curve") if payload else None
        if equity_curve:
            equity_frame = pd.DataFrame(equity_curve)
            if {"date", "equity"}.issubset(equity_frame.columns):
                fig = go.Figure()
                fig.add_trace(
                    go.Scatter(
                        x=equity_frame["date"],
                        y=equity_frame["equity"],
                        mode="lines",
                        name="策略净值",
                    )
                )
                if "close" in equity_frame.columns and float(equity_frame["close"].iloc[0]) > 0:
                    benchmark_equity = (
                        float(equity_frame["equity"].iloc[0])
                        * equity_frame["close"].astype(float)
                        / float(equity_frame["close"].iloc[0])
                    )
                    fig.add_trace(
                        go.Scatter(
                            x=equity_frame["date"],
                            y=benchmark_equity,
                            mode="lines",
                            name="买入持有基准",
                            line=dict(dash="dot"),
                        )
                    )
                fig.update_layout(height=320, margin=dict(l=8, r=8, t=24, b=8), yaxis_title="资产")
                st.plotly_chart(fig, use_container_width=True)

    if hasattr(result, "plan_rows"):
        with st.expander("Agent 执行计划", expanded=True):
            st.dataframe(pd.DataFrame(result.plan_rows()), use_container_width=True, hide_index=True)

    with st.expander("Agent 执行步骤", expanded=True):
        st.dataframe(pd.DataFrame(result.step_rows()), use_container_width=True, hide_index=True)

    if result.retrieved_documents:
        with st.expander("RAG 证据", expanded=True):
            st.dataframe(pd.DataFrame(result.evidence_rows()), use_container_width=True, hide_index=True)

    if result.warnings:
        with st.expander("提醒与局限", expanded=False):
            for warning in result.warnings[:12]:
                st.warning(warning)

    if result.payload:
        with st.expander("结构化载荷", expanded=False):
            st.json(result.payload)

    if st.session_state.get("copilot_history"):
        with st.expander("最近对话记忆", expanded=False):
            for item in st.session_state["copilot_history"][-5:]:
                st.markdown(f"**问：** {item['question']}")
                st.caption(str(item["answer"])[:300])

    st.markdown("### 分享")
    share_markdown = build_copilot_share_markdown(result)
    share_text = build_copilot_share_text(result)
    share_html = build_copilot_share_html(result)
    share_col1, share_col2, share_col3, share_col4 = st.columns(4)
    with share_col1:
        st.download_button(
            "下载 Markdown 报告",
            data=share_markdown,
            file_name="ai_research_report.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with share_col2:
        st.download_button(
            "下载 TXT 摘要",
            data=share_text,
            file_name="ai_research_report.txt",
            mime="text/plain",
            use_container_width=True,
        )
    with share_col3:
        st.download_button(
            "下载 HTML 报告",
            data=share_html,
            file_name="ai_research_report.html",
            mime="text/html",
            use_container_width=True,
        )
    with share_col4:
        if st.button("保存为本地分享报告", use_container_width=True):
            report_id, path = save_share_report(share_markdown)
            text_id, text_path = save_share_text(share_text)
            html_id, html_path = save_share_html(share_html)
            st.session_state["last_share_report"] = {
                "id": report_id,
                "path": str(path),
                "text_id": text_id,
                "text_path": str(text_path),
                "html_id": html_id,
                "html_path": str(html_path),
            }
    if st.session_state.get("last_share_report"):
        item = st.session_state["last_share_report"]
        st.success(
            f"已保存分享报告：{item['id']}，Markdown：{item['path']}，"
            f"TXT：{item['text_path']}，HTML：{item.get('html_path', '暂无')}"
        )


def render_ai_copilot_page() -> None:
    """Render the minimal natural-language entry for Tianyuan."""
    examples = [
        ("分析 002851", "帮我分析 002851 的主营业务、财务质量、估值和主要风险，列出证据来源"),
        ("回测麦格米特", STRATEGY_EXAMPLES[0].prompt),
        ("解释最大回撤", "什么是最大回撤？为什么回测收益高但仍然可能有风险？"),
        ("生成低估值策略", STRATEGY_EXAMPLES[1].prompt),
    ]
    st.markdown(
        """
        <div class="rqc-minimal-hero">
            <div class="rqc-google-title">
                <span>天</span><span>元</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    question = st.text_area(
        "输入",
        value=st.session_state.get("copilot_question", ""),
        placeholder="问股票、公司、策略或回测",
        height=112,
        label_visibility="collapsed",
    )

    uploaded_files = []
    camera_capture = None
    prefer_llm = True
    refresh_company = False
    allow_web = False
    use_memory = True

    def execute_copilot_query(raw_question: str) -> None:
        """Run the copilot and persist the result in session state."""
        attachment_files = list(uploaded_files or [])
        if camera_capture is not None:
            attachment_files.append(camera_capture)
        attachment_context = build_attachment_context(attachment_files)
        full_question = raw_question
        history = st.session_state.get("copilot_history", [])
        if use_memory and history:
            recent_context = "\n\n".join(
                f"上一轮问题：{item['question']}\n上一轮摘要：{item['answer'][:500]}"
                for item in history[-3:]
            )
            full_question = f"最近对话上下文：\n{recent_context}\n\n当前问题：\n{full_question}"
        if attachment_context.text:
            full_question = f"{full_question}\n\n用户上传附件上下文：\n{attachment_context.text}"
        with st.spinner("正在理解问题、检索证据并生成结果..."):
            result = run_investment_copilot(
                full_question,
                prefer_llm=prefer_llm,
                refresh_company=refresh_company,
                allow_web=allow_web,
            )
        if attachment_context.summary != "无附件":
            result.warnings.extend([f"附件：{attachment_context.summary}", *attachment_context.warnings])
        st.session_state["last_copilot_result"] = result
        st.session_state["last_plain_copilot_question"] = raw_question
        st.session_state["copilot_question"] = raw_question
        history = st.session_state.setdefault("copilot_history", [])
        history.append({"question": raw_question, "answer": result.answer})
        st.session_state["copilot_history"] = history[-8:]

    action_cols = st.columns([2.15, 1, 2.15])
    with action_cols[1]:
        run_clicked = st.button("问天元", type="primary", use_container_width=True)

    with st.expander("工具", expanded=False):
        st.markdown("#### 示例")
        example_cols = st.columns(4)
        for index, (label, example) in enumerate(examples):
            if example_cols[index % 4].button(label, use_container_width=True):
                st.session_state["copilot_question"] = example
                st.rerun()

        st.divider()
        st.markdown("#### 高级设置")
        st.caption(f"LLM 状态：{configured_llm_provider()}。如需启用 DeepSeek，请设置环境变量 DEEPSEEK_API_KEY。")
        uploaded_files = st.file_uploader(
            "上传补充材料",
            type=["txt", "md", "csv", "json", "png", "jpg", "jpeg", "webp", "mp3", "wav", "m4a"],
            accept_multiple_files=True,
            help="txt/md/csv/json 会纳入上下文；图片和录音先作为附件记录。",
        )
        if hasattr(st, "camera_input"):
            camera_capture = st.camera_input("拍照上传纸质策略或截图（可选）")
        setting_cols = st.columns(4)
        with setting_cols[0]:
            prefer_llm = st.checkbox("DeepSeek 综合", value=True)
        with setting_cols[1]:
            refresh_company = st.checkbox("刷新公司数据", value=False)
        with setting_cols[2]:
            allow_web = st.checkbox("允许网页搜索", value=False)
        with setting_cols[3]:
            use_memory = st.checkbox("使用对话记忆", value=True)

        tool_cols = st.columns([1.2, 1, 1])
        with tool_cols[0]:
            if st.button("清空当前输入和结果", use_container_width=True):
                st.session_state["copilot_question"] = ""
                st.session_state["last_copilot_result"] = None
                st.rerun()
        with tool_cols[1]:
            if st.button("清空对话记忆", use_container_width=True):
                st.session_state["copilot_history"] = []
                st.success("已清空当前会话记忆。")

        st.divider()
        st.markdown("#### 全部功能")
        pages = [page for page in all_navigation_pages() if page != DEFAULT_PAGE]
        selected_page = st.selectbox("选择要打开的工具", pages, index=0)
        open_cols = st.columns([1, 3])
        with open_cols[0]:
            if st.button("打开工具", use_container_width=True):
                st.session_state["current_page"] = selected_page
                st.rerun()
        with open_cols[1]:
            st.caption("公司研究、A 股数据、策略生成、回测、风险诊断、模拟盘和复盘报告都收在这里。")
        st.divider()
        st.caption(GLOBAL_RISK_DISCLOSURE)

    if run_clicked:
        if question.strip():
            execute_copilot_query(question)
        else:
            st.warning("先输入问题，或打开工具选择示例。")

    result = st.session_state.get("last_copilot_result")
    if not result:
        return

    payload = result.payload if isinstance(result.payload, dict) else {}
    beginner_result = payload.get("beginner_result") if payload else None
    st.markdown("### 摘要")
    if isinstance(beginner_result, dict) and beginner_result:
        if beginner_result.get("一句话结论"):
            st.success(str(beginner_result["一句话结论"]))
        risk_text = str(beginner_result.get("风险等级", ""))
        if risk_text:
            if "高风险" in risk_text or "中高风险" in risk_text:
                st.warning(risk_text)
            else:
                st.info(risk_text)
        next_steps = beginner_result.get("下一步复核")
        if isinstance(next_steps, list) and next_steps:
            st.markdown("**下一步先复核：**")
            for item in next_steps[:4]:
                st.markdown(f"- {item}")
    else:
        st.info(sanitize_investment_output(str(result.answer))[:800])

    with st.expander("展开完整分析、回测和证据", expanded=False):
        interpretation = payload.get("strategy_interpretation") if payload else None
        if isinstance(interpretation, dict) and interpretation:
            st.markdown("### 我理解的策略")
            st.dataframe(
                pd.DataFrame([{"项目": key, "结果": value} for key, value in interpretation.items()]),
                use_container_width=True,
                hide_index=True,
            )

        st.markdown("### 修改问题后重新跑")
        corrected_question = st.text_area(
            "把问题改成你真正想问的",
            value=st.session_state.get("last_plain_copilot_question", question),
            height=96,
            key="copilot_correction_text",
        )
        if st.button("按修改后的问题重新运行", use_container_width=True):
            execute_copilot_query(corrected_question)
            st.rerun()

        st.markdown("### 回答")
        st.markdown(sanitize_investment_output(result.answer))
        metric_cols = st.columns(3)
        metric_cols[0].metric("路由意图", result.route.intent)
        metric_cols[1].metric("回答来源", result.provider)
        metric_cols[2].metric("证据条数", str(len(result.retrieved_documents)))

        quality_gate = payload.get("quality_gate") if payload else None
        if isinstance(quality_gate, dict) and quality_gate:
            st.markdown("### Agent 质量复核")
            quality_cols = st.columns(3)
            quality_cols[0].metric("质量评分", f"{quality_gate.get('score', '暂无')} / 100")
            quality_cols[1].metric("状态", str(quality_gate.get("status", "暂无")))
            quality_cols[2].metric("人工复核", "需要" if quality_gate.get("requires_human_review") else "暂无")
            for finding in (quality_gate.get("findings") or [])[:3]:
                st.caption(finding)

        metrics = payload.get("metrics") or payload.get("backtest_metrics") or {}
        if metrics:
            st.markdown("### 回测结果卡")
            card_cols = st.columns(4)
            if "total_return" in metrics:
                card_cols[0].metric("历史总收益", format_percent(float(metrics["total_return"])))
            if "max_drawdown" in metrics:
                card_cols[1].metric("最大回撤", format_percent(float(metrics["max_drawdown"])))
            if "sharpe_ratio" in metrics:
                card_cols[2].metric("夏普比率", f"{float(metrics['sharpe_ratio']):.2f}")
            if "trade_count" in metrics:
                card_cols[3].metric("交易次数", str(metrics["trade_count"]))

            professional_cols = st.columns(4)
            if "annualized_return" in metrics:
                professional_cols[0].metric("年化收益", format_percent(float(metrics["annualized_return"])))
            if "volatility" in metrics:
                professional_cols[1].metric("年化波动", format_percent(float(metrics["volatility"])))
            if "benchmark_return" in metrics:
                professional_cols[2].metric("买入持有收益", format_percent(float(metrics["benchmark_return"])))
            if "exposure_ratio" in metrics:
                professional_cols[3].metric("持仓时间占比", format_percent(float(metrics["exposure_ratio"])))

            compare_cols = st.columns(4)
            if "benchmark_return" in metrics and "total_return" in metrics:
                active_return = float(metrics["total_return"]) - float(metrics["benchmark_return"])
                compare_cols[0].metric("相对买入持有", format_percent(active_return))
            if "benchmark_max_drawdown" in metrics:
                compare_cols[1].metric("买入持有回撤", format_percent(float(metrics["benchmark_max_drawdown"])))
            if "benchmark_sharpe_ratio" in metrics:
                compare_cols[2].metric("买入持有夏普", f"{float(metrics['benchmark_sharpe_ratio']):.2f}")
            win_rate = metrics.get("win_rate")
            compare_cols[3].metric(
                "完整交易胜率",
                format_percent(float(win_rate)) if win_rate is not None else "暂无闭环",
            )

        data_quality = payload.get("data_quality") if payload else None
        if isinstance(data_quality, dict) and data_quality:
            st.markdown("### 回测可信度")
            quality_cols = st.columns(4)
            quality_cols[0].metric("数据质量", f"{data_quality.get('quality_score', '暂无')} / 100")
            quality_cols[1].metric("样本跨度", f"{float(data_quality.get('coverage_years', 0.0)):.1f} 年")
            quality_cols[2].metric("交易日样本", str(data_quality.get("deduped_rows", data_quality.get("raw_rows", "暂无"))))
            quality_cols[3].metric("真实行情占比", format_optional_percent(data_quality.get("real_data_ratio")))
            st.dataframe(
                pd.DataFrame(
                    [
                        {"口径": "起止日期", "说明": f"{data_quality.get('start_date', '暂无')} 至 {data_quality.get('end_date', '暂无')}"},
                        {"口径": "可信度结论", "说明": data_quality.get("credibility_label", "暂无")},
                        {"口径": "数据来源", "说明": "、".join(data_quality.get("sources", [])) or "未标注"},
                        {"口径": "复权口径", "说明": "、".join(data_quality.get("adjusts", [])) or "未标注"},
                        {"口径": "缺失字段", "说明": "、".join(data_quality.get("missing_market_fields", [])) or "无明显缺失"},
                        {"口径": "重复记录处理", "说明": f"原始重复 {data_quality.get('duplicate_rows', 0)} 条，按真实行情、前复权、来源优先级去重"},
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )

        execution_quality = payload.get("execution_quality") if payload else None
        if isinstance(execution_quality, dict) and execution_quality:
            st.markdown("### 成交执行质量")
            execution_cols = st.columns(4)
            execution_cols[0].metric("信号总数", str(execution_quality.get("total_signals", 0)))
            execution_cols[1].metric("实际成交", str(execution_quality.get("executed_trades", 0)))
            execution_cols[2].metric("约束拦截", str(execution_quality.get("rejected_signals", 0)))
            execution_cols[3].metric("成交率", format_optional_percent(execution_quality.get("execution_rate")))
            rejected_signals = payload.get("rejected_signals") if payload else None
            if rejected_signals:
                st.markdown("#### 成交失败信号")
                st.dataframe(pd.DataFrame(rejected_signals), use_container_width=True, hide_index=True)

        robustness_checks = payload.get("robustness_checks") if payload else None
        if isinstance(robustness_checks, dict) and robustness_checks:
            st.markdown("### 稳健性快检")
            sensitivity = robustness_checks.get("sensitivity") or {}
            sensitivity_summary = sensitivity.get("summary") or {}
            sample_split = robustness_checks.get("sample_split") or {}
            sample_summary = sample_split.get("summary") or {}
            robust_cols = st.columns(4)
            robust_cols[0].metric("稳健性评分", f"{robustness_checks.get('robustness_score', '暂无')} / 100")
            robust_cols[1].metric("结论", str(robustness_checks.get("robustness_label", "暂无")))
            robust_cols[2].metric(
                "正收益场景",
                f"{sensitivity_summary.get('positive_count', 0)} / {sensitivity_summary.get('scenario_count', 0)}",
            )
            if sample_split.get("available"):
                robust_cols[3].metric("样本外收益", format_optional_percent(sample_summary.get("test_total_return")))
            else:
                robust_cols[3].metric("样本外收益", "样本不足")
            sensitivity_rows = sensitivity.get("rows") or []
            if sensitivity_rows:
                st.markdown("#### 参数敏感性")
                st.dataframe(format_backtest_rows(sensitivity_rows), use_container_width=True, hide_index=True)
            if sample_split.get("available"):
                st.markdown("#### 样本外验证")
                st.dataframe(format_backtest_rows(sample_split.get("rows") or []), use_container_width=True, hide_index=True)

        assumptions = payload.get("assumptions") if payload else None
        if assumptions:
            st.markdown("### 回测假设")
            for assumption in assumptions:
                st.markdown(f"- {assumption}")

        elapsed_ms = payload.get("elapsed_ms") if payload else None
        if elapsed_ms is not None:
            st.caption(f"本次本地快速回测耗时约 {int(elapsed_ms)} 毫秒，重复查询会优先使用缓存。")

        equity_curve = payload.get("equity_curve") if payload else None
        if equity_curve:
            equity_frame = pd.DataFrame(equity_curve)
            if {"date", "equity"}.issubset(equity_frame.columns):
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=equity_frame["date"], y=equity_frame["equity"], mode="lines", name="策略净值"))
                if "close" in equity_frame.columns and float(equity_frame["close"].iloc[0]) > 0:
                    benchmark_equity = (
                        float(equity_frame["equity"].iloc[0])
                        * equity_frame["close"].astype(float)
                        / float(equity_frame["close"].iloc[0])
                    )
                    fig.add_trace(
                        go.Scatter(
                            x=equity_frame["date"],
                            y=benchmark_equity,
                            mode="lines",
                            name="买入持有基准",
                            line=dict(dash="dot"),
                        )
                    )
                fig.update_layout(height=320, margin=dict(l=8, r=8, t=24, b=8), yaxis_title="资产")
                st.plotly_chart(fig, use_container_width=True)

        if hasattr(result, "plan_rows"):
            st.markdown("### Agent 执行计划")
            st.dataframe(pd.DataFrame(result.plan_rows()), use_container_width=True, hide_index=True)
        st.markdown("### Agent 执行步骤")
        st.dataframe(pd.DataFrame(result.step_rows()), use_container_width=True, hide_index=True)
        if result.retrieved_documents:
            st.markdown("### RAG 证据")
            st.dataframe(pd.DataFrame(result.evidence_rows()), use_container_width=True, hide_index=True)
        if result.warnings:
            st.markdown("### 提醒与局限")
            for warning in result.warnings[:12]:
                st.warning(warning)
        if result.payload:
            st.markdown("### 结构化载荷")
            st.json(result.payload)

        st.markdown("### 分享")
        share_markdown = build_copilot_share_markdown(result)
        share_text = build_copilot_share_text(result)
        share_html = build_copilot_share_html(result)
        share_col1, share_col2, share_col3, share_col4 = st.columns(4)
        with share_col1:
            st.download_button(
                "下载 Markdown 报告",
                data=share_markdown,
                file_name="tianyuan_research_report.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with share_col2:
            st.download_button(
                "下载 TXT 摘要",
                data=share_text,
                file_name="tianyuan_research_report.txt",
                mime="text/plain",
                use_container_width=True,
            )
        with share_col3:
            st.download_button(
                "下载 HTML 报告",
                data=share_html,
                file_name="tianyuan_research_report.html",
                mime="text/html",
                use_container_width=True,
            )
        with share_col4:
            if st.button("保存为本地分享报告", use_container_width=True):
                report_id, path = save_share_report(share_markdown)
                text_id, text_path = save_share_text(share_text)
                html_id, html_path = save_share_html(share_html)
                st.session_state["last_share_report"] = {
                    "id": report_id,
                    "path": str(path),
                    "text_id": text_id,
                    "text_path": str(text_path),
                    "html_id": html_id,
                    "html_path": str(html_path),
                }
        if st.session_state.get("last_share_report"):
            item = st.session_state["last_share_report"]
            st.success(
                f"已保存分享报告：{item['id']}，Markdown：{item['path']}，"
                f"TXT：{item['text_path']}，HTML：{item.get('html_path', '暂无')}"
            )


def render_education_qa() -> None:
    """Render local beginner Q&A."""
    st.header("AI 小白问答")
    st.caption("当前版本使用本地规则回答，不依赖 LLM API。")

    examples = [
        "什么是最大回撤？",
        "什么是市盈率？",
        "ETF 和股票有什么区别？",
        "为什么不能满仓？",
        "什么是回测过拟合？",
    ]
    selected_example = st.selectbox("示例问题", examples)
    question = st.text_area("输入你的问题", value=selected_example, height=100)

    if st.button("生成回答", type="primary"):
        safety = check_user_input(question)
        if not safety.is_safe:
            st.error("这个请求触及投资安全边界。")
            st.write(safety.safe_reply)
        else:
            answer = answer_education_question(question)
            st.write(answer)


def render_strategy_generation() -> None:
    """Render natural-language strategy generation."""
    st.header("自然语言策略生成")
    st.caption("当前版本使用本地规则模板生成 StrategySpec，不调用 LLM。")
    st.warning(STRATEGY_RISK_DISCLOSURE)

    examples = [
        "帮我做一个稳健高股息低波动策略，每月调仓，最多持有6只",
        "低估值质量策略，关注低 PE、低 PB 和较高 ROE",
        "20日均线上穿60日均线的均线趋势策略，每周调仓",
        "每月定投ETF，训练长期纪律",
    ]

    idea = st.text_area("输入你的策略想法", value=examples[0], height=120)
    col1, col2, col3 = st.columns(3)
    with col1:
        risk_profile = st.selectbox("风险偏好", ["保守", "平衡", "进取"], index=1)
    with col2:
        rebalance_frequency = st.selectbox(
            "调仓频率",
            ["自动识别", "daily", "weekly", "monthly", "quarterly"],
            index=0,
        )
    with col3:
        max_single_position = st.slider("单一持仓上限", 0.01, 1.0, 0.10, 0.01)

    if "saved_strategies" not in st.session_state:
        st.session_state["saved_strategies"] = []

    if st.button("生成 StrategySpec", type="primary"):
        selected_frequency = None if rebalance_frequency == "自动识别" else rebalance_frequency
        try:
            result = parse_strategy_text(
                idea,
                risk_profile=risk_profile,
                rebalance_frequency=selected_frequency,
                max_single_position=max_single_position,
            )
        except UnsafeStrategyRequest as exc:
            st.error("这个策略请求触及投资安全边界。")
            st.write(str(exc))
            return

        strategy = result.strategy
        st.session_state["last_strategy"] = strategy
        st.success(f"已识别为：{strategy.strategy_name}")
        if result.matched_keywords:
            st.caption(f"命中关键词：{', '.join(result.matched_keywords)}")

        for error in result.validation.errors:
            st.error(error)
        for warning in result.validation.warnings:
            st.warning(warning)

        left, right = st.columns([1, 1])
        with left:
            st.subheader("StrategySpec JSON")
            st.json(model_to_dict(strategy))
        with right:
            st.subheader("小白解释")
            st.markdown(sanitize_investment_output(explain_strategy_for_beginner(strategy)))

    last_strategy = st.session_state.get("last_strategy")
    if last_strategy and st.button("保存到当前会话"):
        st.session_state["saved_strategies"].append(model_to_dict(last_strategy))
        st.success("已保存到当前会话。")

    saved = st.session_state.get("saved_strategies", [])
    if saved:
        st.subheader("当前会话已保存策略")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "策略名称": item["strategy_name"],
                        "类型": item["strategy_type"],
                        "调仓频率": item["rebalance_frequency"],
                        "持仓数量": item["target_holding_count"],
                    }
                    for item in saved
                ]
            ),
            use_container_width=True,
        )


def render_strategy_workflow_page() -> None:
    """Render a guided one-click strategy workflow for retail users."""
    st.header("策略上手工作流")
    st.caption("把策略识别、demo 回测、风险诊断和人工确认计划串成一个可复核流程。")
    st.warning(STRATEGY_RISK_DISCLOSURE)

    examples = [
        "我想做一个保守的低估值质量策略，关注低 PE、低 PB、ROE 稳定，最多持有 6 只",
        "20日均线上穿60日均线的趋势策略，每周检查一次，单只仓位不超过10%",
        "稳健高股息低波动策略，每月调仓，控制回撤",
        "每月定投1000元ETF，训练长期纪律",
    ]
    idea = st.text_area("输入你的策略目标", value=examples[0], height=120)
    col1, col2, col3 = st.columns(3)
    with col1:
        risk_profile = st.selectbox("风险偏好", ["保守", "平衡", "进取"], index=0)
    with col2:
        max_single_position = st.slider("单一持仓上限", 0.01, 0.30, 0.08, 0.01)
    with col3:
        rebalance_frequency = st.selectbox(
            "调仓频率",
            ["自动识别", "daily", "weekly", "monthly", "quarterly"],
            index=0,
        )
    date_col1, date_col2 = st.columns(2)
    with date_col1:
        start_date = st.date_input("demo 回测开始日期", value=pd.Timestamp("2023-04-01"))
    with date_col2:
        end_date = st.date_input("demo 回测结束日期", value=pd.Timestamp("2024-12-31"))

    if not st.button("运行一键工作流", type="primary"):
        st.info("运行后会自动生成 StrategySpec、demo 回测、风险诊断和人工确认前计划。")
        return

    selected_frequency = None if rebalance_frequency == "自动识别" else rebalance_frequency
    try:
        workflow = build_strategy_workflow(
            idea,
            risk_profile=risk_profile,
            rebalance_frequency=selected_frequency,
            max_single_position=float(max_single_position),
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
        )
    except UnsafeStrategyRequest as exc:
        st.error("这个策略请求触及投资安全边界。")
        st.write(str(exc))
        return
    except Exception as exc:  # pragma: no cover - shown in UI
        st.error(f"工作流运行失败：{exc}")
        return

    st.session_state["last_strategy_workflow"] = workflow
    st.session_state["last_strategy"] = workflow.strategy
    st.session_state["last_backtest"] = workflow.backtest
    st.session_state["last_risk_diagnostics"] = workflow.diagnostics
    st.session_state["last_manual_review_plan"] = workflow.manual_plan
    st.session_state["last_manual_review_markdown"] = workflow.manual_plan_markdown

    metric_cols = st.columns(5)
    metric_cols[0].metric("成熟度", f"{workflow.readiness_score} / 100")
    metric_cols[1].metric("状态", workflow.readiness_label)
    metric_cols[2].metric("总收益", format_percent(workflow.backtest.metrics.total_return))
    metric_cols[3].metric("最大回撤", format_percent(workflow.backtest.metrics.max_drawdown))
    metric_cols[4].metric("夏普", f"{workflow.backtest.metrics.sharpe_ratio:.2f}")

    tab_flow, tab_strategy, tab_backtest, tab_risk, tab_plan = st.tabs(
        ["流程", "策略", "回测", "风险", "人工确认"]
    )

    with tab_flow:
        st.markdown("#### 工作流摘要")
        st.dataframe(pd.DataFrame(workflow.summary_rows()), use_container_width=True, hide_index=True)
        st.markdown("#### 自动化步骤")
        st.dataframe(
            pd.DataFrame([step.__dict__ for step in workflow.steps]),
            use_container_width=True,
            hide_index=True,
        )
        st.markdown("#### 下一步")
        for item in workflow.next_steps:
            st.markdown(f"- {item}")
        if workflow.warnings:
            st.markdown("#### 需要注意")
            for warning in workflow.warnings:
                st.warning(warning)

    with tab_strategy:
        left, right = st.columns([1, 1])
        with left:
            st.markdown("#### StrategySpec")
            st.json(model_to_dict(workflow.strategy))
        with right:
            st.markdown("#### 小白解释")
            st.markdown(workflow.beginner_explanation)
            if workflow.parse_result.matched_keywords:
                st.caption(f"命中关键词：{', '.join(workflow.parse_result.matched_keywords)}")
            for error in workflow.parse_result.validation.errors:
                st.error(error)
            for warning in workflow.parse_result.validation.warnings:
                st.warning(warning)

    with tab_backtest:
        equity_frame = pd.DataFrame(workflow.backtest.equity_curve)
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=equity_frame["date"],
                y=equity_frame["equity"],
                mode="lines",
                name="策略净值",
            )
        )
        benchmark_frame = pd.DataFrame(workflow.backtest.benchmark_curve or [])
        if not benchmark_frame.empty:
            fig.add_trace(
                go.Scatter(
                    x=benchmark_frame["date"],
                    y=benchmark_frame["equity"],
                    mode="lines",
                    name="Demo 等权基准",
                )
            )
        fig.update_layout(height=420, margin=dict(l=8, r=8, t=32, b=8), yaxis_title="净值")
        st.plotly_chart(fig, use_container_width=True)
        st.markdown(sanitize_investment_output(explain_backtest_result(workflow.strategy, workflow.backtest)))
        with st.expander("回测假设与 warnings", expanded=True):
            for assumption in workflow.backtest.assumptions:
                st.info(assumption)
            for warning in workflow.backtest.warnings:
                st.warning(warning)

    with tab_risk:
        for item in workflow.diagnostics:
            renderer = st.error if item.level == "high" else st.warning if item.level == "medium" else st.success
            renderer(f"{item.title}：{item.message}")
            if item.suggestion:
                st.caption(f"建议：{item.suggestion}")
        st.dataframe(
            pd.DataFrame([diagnostic_to_dict(item) for item in workflow.diagnostics]),
            use_container_width=True,
        )

    with tab_plan:
        st.markdown(workflow.manual_plan_markdown)
        payload = json.dumps(workflow.to_payload(), ensure_ascii=False, indent=2)
        st.download_button(
            "下载工作流 JSON",
            data=payload,
            file_name="strategy_workflow.json",
            mime="application/json",
        )
        st.download_button(
            "下载人工确认计划 Markdown",
            data=workflow.manual_plan_markdown,
            file_name="manual_review_plan.md",
            mime="text/markdown",
        )


def render_signal_scanner_page() -> None:
    """Render a strategy signal scanner over demo data or local A-share price data."""
    st.header("策略信号扫描")
    st.caption("把自然语言策略变成规则扫描，自动列出候选、过滤原因和复核证据。")
    st.warning(STRATEGY_RISK_DISCLOSURE)

    idea = st.text_area(
        "输入扫描策略",
        value="20日均线上穿60日均线的趋势策略，每周检查一次，单只仓位不超过10%",
        height=110,
    )
    col1, col2, col3 = st.columns(3)
    with col1:
        data_source = st.selectbox("扫描数据", ["Demo 数据", "本地 A 股行情库"], index=0)
    with col2:
        risk_profile = st.selectbox("风险偏好", ["保守", "平衡", "进取"], index=0)
    with col3:
        max_single_position = st.slider("单一持仓上限", 0.01, 0.30, 0.08, 0.01)

    as_of_date = st.date_input("扫描日期", value=pd.Timestamp.today().date())
    top_n = st.number_input("展示前 N 行", min_value=5, max_value=200, value=30, step=5)

    if not st.button("扫描策略信号", type="primary"):
        st.info("如果使用本地 A 股行情库，请先到 “A 股只读数据” 拉取并保存单票历史行情。")
        return

    try:
        strategy = parse_strategy_text(
            idea,
            risk_profile=risk_profile,
            max_single_position=float(max_single_position),
        ).strategy
    except UnsafeStrategyRequest as exc:
        st.error("这个策略请求触及投资安全边界。")
        st.write(str(exc))
        return

    if data_source == "Demo 数据":
        prices = load_prices()
        fundamentals = load_fundamentals()
        source_label = "demo"
    else:
        store = MarketDataStore()
        st.markdown("#### 本地 A 股候选池维护")
        coverage = store.list_symbols()
        if coverage.empty:
            st.info("本地 A 股行情库为空。可以先在这里批量拉取一个小候选池。")
        else:
            st.caption(f"当前本地行情库覆盖 {len(coverage)} 只标的。")
            with st.expander("查看本地行情库覆盖", expanded=False):
                st.dataframe(coverage, use_container_width=True, hide_index=True)

        default_symbols = ""
        last_research = st.session_state.get("last_company_research")
        if last_research is not None:
            peer_symbols = [
                str(row.get("symbol", "")).zfill(6)
                for row in last_research.tables.get("peers", [])[:12]
                if row.get("symbol")
            ]
            default_symbols = ",".join(dict.fromkeys([last_research.symbol, *peer_symbols]))
        if not default_symbols:
            default_symbols = "600519,000001,002851"

        with st.expander("批量拉取/更新本地 A 股行情池", expanded=coverage.empty):
            symbol_text = st.text_area(
                "股票代码列表",
                value=default_symbols,
                help="支持逗号、空格、换行粘贴，最多一次解析 100 个 6 位 A 股代码。",
                height=90,
            )
            fetch_col1, fetch_col2, fetch_col3 = st.columns(3)
            with fetch_col1:
                fetch_start = st.text_input("开始日期", value="20240101")
            with fetch_col2:
                fetch_end = st.text_input("结束日期", value=pd.Timestamp.today().strftime("%Y%m%d"))
            with fetch_col3:
                adjust = st.selectbox("复权口径", ["qfq", "hfq", ""], index=0, key="scanner_adjust")
            refresh_prices = st.checkbox("忽略缓存重新拉取行情", value=False)
            if st.button("批量更新候选池行情"):
                symbols = parse_symbol_text(symbol_text)
                if not symbols:
                    st.error("没有识别到 6 位 A 股代码。")
                else:
                    with st.spinner(f"正在拉取 {len(symbols)} 只标的历史行情..."):
                        batch = refresh_a_share_price_universe(
                            symbols,
                            provider=AkShareDataProvider(),
                            store=store,
                            start_date=fetch_start,
                            end_date=fetch_end,
                            adjust=adjust,
                            refresh=refresh_prices,
                        )
                    st.success(
                        f"候选池更新完成：成功 {batch.success_count} 只，失败 {batch.failed_count} 只，写入 {batch.inserted_rows} 行。"
                    )
                    st.dataframe(batch.to_frame(), use_container_width=True, hide_index=True)

        coverage = store.list_symbols()
        if coverage.empty:
            st.error("本地 A 股行情库仍为空。请先批量拉取行情，或到 “A 股只读数据” 拉取单票历史行情。")
            return
        prices = store.load_prices()
        fundamentals = pd.DataFrame()
        source_label = "local_a_share_price_store"
        if strategy.strategy_type != "moving_average_trend":
            st.warning("本地 A 股行情库目前只有价格数据，非价格型策略会缺少基本面字段。")

    result = scan_strategy_signals(
        strategy,
        prices,
        fundamentals=fundamentals,
        as_of_date=as_of_date.isoformat(),
        data_source=source_label,
    )
    st.session_state["last_signal_scan"] = result
    st.session_state["last_strategy"] = strategy

    metric_cols = st.columns(4)
    metric_cols[0].metric("扫描标的", str(len(result.rows)))
    metric_cols[1].metric("候选数量", str(len(result.candidates)))
    metric_cols[2].metric("策略类型", strategy.strategy_type)
    metric_cols[3].metric("扫描日期", result.as_of_date)

    for assumption in result.assumptions:
        st.info(assumption)
    for warning in result.warnings:
        st.warning(warning)

    frame = result.to_frame()
    if frame.empty:
        st.warning("没有可展示的扫描结果。")
        return

    tab_candidates, tab_all, tab_strategy = st.tabs(["候选", "全部结果", "策略规则"])
    with tab_candidates:
        candidates = frame[frame["status"] == "candidate"].head(int(top_n))
        if candidates.empty:
            st.warning("当前没有标的完全命中规则。可以查看“全部结果”了解被过滤原因。")
        else:
            st.dataframe(candidates, use_container_width=True, hide_index=True)
    with tab_all:
        st.dataframe(frame.head(int(top_n)), use_container_width=True, hide_index=True)
    with tab_strategy:
        st.json(model_to_dict(strategy))
        payload = json.dumps(scan_payload_with_strategy(result, strategy), ensure_ascii=False, indent=2)
        st.download_button(
            "下载扫描结果 JSON",
            data=payload,
            file_name="strategy_signal_scan.json",
            mime="application/json",
        )


def _get_strategy_for_backtest() -> StrategySpec | None:
    """Read a strategy from session state or parse a fresh idea."""
    saved = st.session_state.get("saved_strategies", [])
    last_strategy = st.session_state.get("last_strategy")
    source_options = ["输入新策略想法"]
    if last_strategy:
        source_options.insert(0, "使用最近生成策略")
    if saved:
        source_options.insert(0, "使用已保存策略")

    source = st.radio("策略来源", source_options, horizontal=True)
    if source == "使用最近生成策略":
        return last_strategy
    if source == "使用已保存策略":
        labels = [f"{idx + 1}. {item['strategy_name']}" for idx, item in enumerate(saved)]
        selected = st.selectbox("选择策略", labels)
        selected_index = labels.index(selected)
        return StrategySpec(**saved[selected_index])

    idea = st.text_area(
        "输入策略想法",
        value="帮我做一个稳健高股息低波动策略，每月调仓，最多持有6只",
        height=100,
    )
    try:
        return parse_strategy_text(idea).strategy
    except UnsafeStrategyRequest as exc:
        st.error("这个策略请求触及投资安全边界。")
        st.write(str(exc))
        return None


def render_backtest_page() -> None:
    """Render local demo backtesting."""
    st.header("策略回测")
    st.caption("当前回测只使用本地 demo 数据，不代表真实证券表现。")
    st.warning(STRATEGY_RISK_DISCLOSURE)

    strategy = _get_strategy_for_backtest()
    if strategy is None:
        return

    with st.expander("当前 StrategySpec", expanded=False):
        st.json(model_to_dict(strategy))

    col1, col2, col3 = st.columns(3)
    with col1:
        start_date = st.date_input("开始日期", value=pd.Timestamp("2023-04-01"))
    with col2:
        end_date = st.date_input("结束日期", value=pd.Timestamp("2024-12-31"))
    with col3:
        initial_capital = st.number_input("初始净值", min_value=0.1, value=1.0, step=0.1)

    if not st.button("运行回测", type="primary"):
        return

    try:
        result = run_backtest(
            strategy,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            initial_capital=float(initial_capital),
        )
    except Exception as exc:  # pragma: no cover - shown in UI
        st.error(str(exc))
        return

    st.session_state["last_backtest"] = result
    metrics = result.metrics
    metric_cols = st.columns(5)
    metric_cols[0].metric("总收益", format_percent(metrics.total_return))
    metric_cols[1].metric("年化收益", format_percent(metrics.annual_return))
    metric_cols[2].metric("最大回撤", format_percent(metrics.max_drawdown))
    metric_cols[3].metric("年化波动", format_percent(metrics.volatility))
    metric_cols[4].metric("夏普比率", f"{metrics.sharpe_ratio:.2f}")
    detail_cols = st.columns(3)
    detail_cols[0].metric("胜率", format_percent(metrics.win_rate or 0.0))
    detail_cols[1].metric("累计换手", f"{metrics.turnover or 0.0:.2f}")
    detail_cols[2].metric("调仓次数", str(metrics.trade_count or 0))

    if result.cash_flows:
        dca_cols = st.columns(2)
        dca_cols[0].metric("累计投入本金", f"{result.invested_capital or 0.0:,.2f}")
        dca_cols[1].metric("期末组合市值", f"{result.final_portfolio_value or 0.0:,.2f}")
        with st.expander("ETF 定投现金流", expanded=False):
            st.dataframe(pd.DataFrame(result.cash_flows), use_container_width=True)

    equity_frame = pd.DataFrame(result.equity_curve)
    benchmark_frame = pd.DataFrame(result.benchmark_curve or [])
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=equity_frame["date"],
            y=equity_frame["equity"],
            mode="lines",
            name="策略净值",
        )
    )
    if not benchmark_frame.empty:
        fig.add_trace(
            go.Scatter(
                x=benchmark_frame["date"],
                y=benchmark_frame["equity"],
                mode="lines",
                name="Demo 等权基准",
            )
        )
    fig.update_layout(height=420, margin=dict(l=8, r=8, t=32, b=8), yaxis_title="净值")
    st.plotly_chart(fig, use_container_width=True)

    drawdown_frame = pd.DataFrame(result.drawdown_curve)
    if drawdown_frame.empty:
        equity_frame["running_max"] = equity_frame["equity"].cummax()
        equity_frame["drawdown"] = equity_frame["equity"] / equity_frame["running_max"] - 1.0
        drawdown_frame = equity_frame[["date", "drawdown"]]
    drawdown_fig = go.Figure()
    drawdown_fig.add_trace(
        go.Scatter(
            x=drawdown_frame["date"],
            y=drawdown_frame["drawdown"],
            mode="lines",
            name="策略回撤",
            fill="tozeroy",
        )
    )
    drawdown_fig.update_layout(
        height=260,
        margin=dict(l=8, r=8, t=32, b=8),
        yaxis_title="回撤",
        yaxis_tickformat=".0%",
    )
    st.plotly_chart(drawdown_fig, use_container_width=True)

    left, right = st.columns([1, 1])
    with left:
        st.subheader("回测解释")
        st.markdown(sanitize_investment_output(explain_backtest_result(strategy, result)))
    with right:
        st.subheader("重要假设与提醒")
        for assumption in result.assumptions:
            st.info(assumption)
        for warning in result.warnings:
            st.warning(warning)

    st.subheader("调仓持仓记录")
    st.dataframe(pd.DataFrame(result.holdings_history), use_container_width=True)


def render_strategy_comparison_page() -> None:
    """Render multi-strategy comparison on local demo data."""
    st.header("策略对比")
    st.caption("一次运行多条本地 demo 策略，比较核心指标和净值曲线。")
    st.warning(STRATEGY_RISK_DISCLOSURE)

    default_ideas = "\n".join(
        [
            "稳健高股息低波动策略",
            "低估值质量策略",
            "5日均线上穿20日均线的均线趋势策略",
            "每月定投1000元ETF",
        ]
    )
    ideas_text = st.text_area("每行输入一个策略想法", value=default_ideas, height=140)
    col1, col2 = st.columns(2)
    with col1:
        start_date = st.date_input("对比开始日期", value=pd.Timestamp("2023-04-01"))
    with col2:
        end_date = st.date_input("对比结束日期", value=pd.Timestamp("2024-12-31"))

    if not st.button("运行策略对比", type="primary"):
        return

    strategies: list[StrategySpec] = []
    for idea in [line.strip() for line in ideas_text.splitlines() if line.strip()]:
        try:
            strategies.append(parse_strategy_text(idea).strategy)
        except UnsafeStrategyRequest as exc:
            st.error(f"策略 `{idea}` 触及安全边界：{exc}")
            return

    if len(strategies) < 2:
        st.error("至少需要输入两条策略才能进行对比。")
        return

    try:
        comparison = compare_strategies(
            strategies,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
        )
    except Exception as exc:  # pragma: no cover - shown in UI
        st.error(str(exc))
        return

    st.session_state["last_strategy_comparison"] = comparison
    frame = comparison_rows_to_frame(comparison.rows)
    display_frame = frame.copy()
    for column in ["total_return", "annual_return", "max_drawdown", "volatility", "win_rate"]:
        display_frame[column] = display_frame[column].map(format_percent)
    display_frame["sharpe_ratio"] = display_frame["sharpe_ratio"].map(lambda value: f"{value:.2f}")
    display_frame["return_drawdown_ratio"] = display_frame["return_drawdown_ratio"].map(
        lambda value: f"{value:.2f}"
    )
    st.subheader("指标对比")
    st.dataframe(display_frame, use_container_width=True)

    fig = go.Figure()
    for name, result in comparison.backtests.items():
        equity_frame = pd.DataFrame(result.equity_curve)
        fig.add_trace(
            go.Scatter(
                x=equity_frame["date"],
                y=equity_frame["equity"],
                mode="lines",
                name=name,
            )
        )
    fig.update_layout(height=460, margin=dict(l=8, r=8, t=32, b=8), yaxis_title="净值")
    st.plotly_chart(fig, use_container_width=True)

    with st.expander("对比 warnings", expanded=False):
        for warning in comparison.warnings:
            st.warning(warning)


def render_parameter_sensitivity_page() -> None:
    """Render local parameter sensitivity analysis."""
    st.header("参数敏感性")
    st.caption("同一策略更换几组参数，观察回测结果是否过度依赖单一参数。")
    st.warning(STRATEGY_RISK_DISCLOSURE)

    idea = st.text_area(
        "输入一个策略想法",
        value="5日均线上穿20日均线的均线趋势策略",
        height=100,
    )
    col1, col2 = st.columns(2)
    with col1:
        start_date = st.date_input("敏感性开始日期", value=pd.Timestamp("2023-04-01"))
    with col2:
        end_date = st.date_input("敏感性结束日期", value=pd.Timestamp("2024-12-31"))

    if not st.button("运行参数敏感性", type="primary"):
        return

    try:
        strategy = parse_strategy_text(idea).strategy
        result = run_parameter_sensitivity(
            strategy,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
        )
    except UnsafeStrategyRequest as exc:
        st.error(f"策略触及安全边界：{exc}")
        return
    except Exception as exc:  # pragma: no cover - shown in UI
        st.error(str(exc))
        return

    st.session_state["last_parameter_sensitivity"] = result
    frame = sensitivity_rows_to_frame(result.rows)
    display_frame = frame.copy()
    display_frame["params"] = display_frame["params"].map(str)
    for column in ["total_return", "annual_return", "max_drawdown", "volatility"]:
        display_frame[column] = display_frame[column].map(format_percent)
    display_frame["sharpe_ratio"] = display_frame["sharpe_ratio"].map(lambda value: f"{value:.2f}")
    display_frame["return_drawdown_ratio"] = display_frame["return_drawdown_ratio"].map(
        lambda value: f"{value:.2f}"
    )
    st.subheader("参数结果表")
    st.dataframe(display_frame, use_container_width=True)

    scatter = go.Figure()
    scatter.add_trace(
        go.Scatter(
            x=frame["max_drawdown"],
            y=frame["total_return"],
            mode="markers+text",
            text=frame["variant_name"],
            textposition="top center",
            marker=dict(
                size=12,
                color=frame["sharpe_ratio"],
                colorscale="Viridis",
                showscale=True,
                colorbar=dict(title="Sharpe"),
            ),
        )
    )
    scatter.update_layout(
        height=420,
        margin=dict(l=8, r=8, t=32, b=8),
        xaxis_title="最大回撤",
        yaxis_title="总收益",
        xaxis_tickformat=".0%",
        yaxis_tickformat=".0%",
    )
    st.plotly_chart(scatter, use_container_width=True)

    if result.rows:
        best_name = result.rows[0].variant_name
        best = result.backtests[best_name]
        equity_frame = pd.DataFrame(best.equity_curve)
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=equity_frame["date"],
                y=equity_frame["equity"],
                mode="lines",
                name=best_name,
            )
        )
        fig.update_layout(height=360, margin=dict(l=8, r=8, t=32, b=8), yaxis_title="净值")
        st.subheader("排序第一参数组合净值曲线")
        st.plotly_chart(fig, use_container_width=True)

    with st.expander("敏感性 warnings", expanded=False):
        for warning in result.warnings:
            st.warning(warning)


def render_risk_page() -> None:
    """Render risk diagnostics for the latest strategy and backtest."""
    st.header("风险诊断")
    st.caption("当前诊断基于本地规则、demo 数据和代码计算出的回测结果。")
    st.warning(STRATEGY_RISK_DISCLOSURE)

    strategy = st.session_state.get("last_strategy")
    result = st.session_state.get("last_backtest")

    if strategy is None:
        st.info("还没有最近生成的策略。你可以先用默认示例生成一个临时策略。")
        try:
            strategy = parse_strategy_text("帮我做一个稳健高股息低波动策略，每月调仓，最多持有6只").strategy
        except UnsafeStrategyRequest as exc:
            st.error(str(exc))
            return

    with st.expander("诊断使用的 StrategySpec", expanded=False):
        st.json(model_to_dict(strategy))

    if result is None:
        st.info("还没有最近回测结果。点击下方按钮会用默认区间跑一次 demo 回测后诊断。")

    if not st.button("运行风险诊断", type="primary"):
        return

    if result is None:
        try:
            result = run_backtest(strategy, start_date="2023-04-01", end_date="2024-12-31")
            st.session_state["last_backtest"] = result
        except Exception as exc:  # pragma: no cover - shown in UI
            st.error(str(exc))
            return

    diagnostics = diagnose_strategy_risk(strategy, result)
    st.session_state["last_risk_diagnostics"] = diagnostics

    level_order = {"high": 0, "medium": 1, "low": 2}
    diagnostics = sorted(diagnostics, key=lambda item: level_order[item.level])
    for item in diagnostics:
        renderer = st.error if item.level == "high" else st.warning if item.level == "medium" else st.success
        renderer(f"{item.title}：{item.message}")
        if item.suggestion:
            st.caption(f"建议：{item.suggestion}")

    st.subheader("诊断明细")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "等级": item.level,
                    "标题": item.title,
                    "说明": item.message,
                    "建议": item.suggestion or "",
                }
                for item in diagnostics
            ]
        ),
        use_container_width=True,
    )
    with st.expander("JSON 明细", expanded=False):
        st.json([diagnostic_to_dict(item) for item in diagnostics])


def render_paper_trading_page() -> None:
    """Render local paper-trading workflow."""
    st.header("模拟盘")
    st.caption("模拟盘只记录本地纸面交易，不连接券商，不会产生真实订单。")
    st.warning(GLOBAL_RISK_DISCLOSURE)

    latest_prices = load_latest_demo_prices()
    symbols = sorted(latest_prices)

    if "paper_initial_cash" not in st.session_state:
        st.session_state["paper_initial_cash"] = 100000.0
    if "paper_trades" not in st.session_state:
        st.session_state["paper_trades"] = []

    if not st.session_state["paper_trades"]:
        st.session_state["paper_initial_cash"] = st.number_input(
            "初始模拟现金",
            min_value=1000.0,
            value=float(st.session_state["paper_initial_cash"]),
            step=1000.0,
        )
    else:
        st.metric("初始模拟现金", f"{st.session_state['paper_initial_cash']:,.2f}")

    with st.form("paper_trade_form"):
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            symbol = st.selectbox("标的", symbols)
        with col2:
            side_label = st.selectbox("方向", ["买入", "卖出"])
            side = "buy" if side_label == "买入" else "sell"
        with col3:
            quantity = st.number_input("数量", min_value=1, value=100, step=10)
        with col4:
            price = st.number_input(
                "价格",
                min_value=0.01,
                value=float(latest_prices[symbol]),
                step=0.01,
            )
        note = st.text_input("交易备注", value="模拟交易，非真实下单")
        submitted = st.form_submit_button("记录模拟交易", type="primary")

    if submitted:
        trade = PaperTrade(
            date=pd.Timestamp.today().date().isoformat(),
            symbol=symbol,
            side=side,
            quantity=int(quantity),
            price=float(price),
            note=note,
        )
        result = add_paper_trade(
            float(st.session_state["paper_initial_cash"]),
            st.session_state["paper_trades"],
            trade,
        )
        if result.success:
            st.session_state["paper_trades"] = result.trades
            st.success(result.message)
        else:
            st.error(result.message)

    snapshot = build_portfolio_snapshot(
        float(st.session_state["paper_initial_cash"]),
        st.session_state["paper_trades"],
        latest_prices,
    )
    st.session_state["paper_snapshot"] = snapshot

    metric_cols = st.columns(3)
    metric_cols[0].metric("当前现金", f"{snapshot['cash']:,.2f}")
    metric_cols[1].metric("持仓市值", f"{snapshot['market_value']:,.2f}")
    metric_cols[2].metric("总资产", f"{snapshot['total_asset']:,.2f}")

    positions = snapshot["positions"]
    if positions:
        position_rows = [
            {
                "标的": symbol,
                "数量": quantity,
                "最新价": latest_prices.get(symbol, 0.0),
                "市值": quantity * latest_prices.get(symbol, 0.0),
                "权重": snapshot["weights"].get(symbol, 0.0),
            }
            for symbol, quantity in positions.items()
        ]
        st.subheader("当前持仓")
        st.dataframe(pd.DataFrame(position_rows), use_container_width=True)
    else:
        st.info("当前没有模拟持仓。")

    if st.session_state["paper_trades"]:
        st.subheader("模拟交易记录")
        st.dataframe(
            pd.DataFrame([trade_to_dict(trade) for trade in st.session_state["paper_trades"]]),
            use_container_width=True,
        )

    if st.button("清空模拟盘"):
        st.session_state["paper_trades"] = []
        st.success("模拟盘交易记录已清空。")


def render_review_page() -> None:
    """Render weekly review report generation."""
    st.header("复盘报告")
    st.caption("复盘报告基于模拟交易和 demo 数据生成，不构成投资建议。")
    st.warning(GLOBAL_RISK_DISCLOSURE)

    if "paper_trades" not in st.session_state:
        st.session_state["paper_trades"] = []
    if "paper_initial_cash" not in st.session_state:
        st.session_state["paper_initial_cash"] = 100000.0

    latest_prices = load_latest_demo_prices()
    snapshot = build_portfolio_snapshot(
        float(st.session_state["paper_initial_cash"]),
        st.session_state["paper_trades"],
        latest_prices,
    )
    strategy = st.session_state.get("last_strategy")
    backtest = st.session_state.get("last_backtest")
    diagnostics = st.session_state.get("last_risk_diagnostics", [])

    if st.button("生成周复盘报告", type="primary"):
        report = generate_weekly_review_report(
            strategy=strategy,
            snapshot=snapshot,
            trades=st.session_state["paper_trades"],
            backtest=backtest,
            diagnostics=diagnostics,
        )
        st.session_state["last_weekly_report"] = sanitize_investment_output(report)

    report = st.session_state.get("last_weekly_report")
    if report:
        st.markdown(report)
        st.download_button(
            "下载 Markdown 报告",
            data=report,
            file_name="weekly_review_report.md",
            mime="text/markdown",
        )
    else:
        st.info("点击按钮生成本地 Markdown 复盘报告。")


def render_router_page() -> None:
    """Render the local router and fallback demo."""
    st.header("本地 Agent 路由")
    st.caption("当前使用规则优先的本地路由和 fallback，不依赖外部 LLM。")
    st.info(f"LLM API Key 配置状态：{'已配置' if has_configured_llm() else '未配置，本地 fallback 生效'}")

    text = st.text_area(
        "输入一句用户请求",
        value="帮我生成一个高股息低波动策略并回测一下",
        height=100,
    )
    col1, col2 = st.columns(2)
    with col1:
        if st.button("识别意图", type="primary"):
            result = classify_intent(text)
            st.json(result.model_dump() if hasattr(result, "model_dump") else result.dict())
    with col2:
        if st.button("本地 fallback 回复"):
            response = generate_response(text)
            st.write(sanitize_investment_output(response.answer))
            if response.payload:
                st.json(response.payload)


def render_safety_lab() -> None:
    """Render a small safety checker for transparency."""
    st.header("Safety Guard 检查")
    text = st.text_area(
        "输入一句投资相关请求，检查是否会被拦截",
        value="推荐一只明天必涨股票",
        height=100,
    )
    if st.button("检查安全性"):
        result = check_user_input(text)
        if result.is_safe:
            st.success(result.reason)
        else:
            st.error(result.reason)
            st.write(result.safe_reply)
        result_json = result.model_dump() if hasattr(result, "model_dump") else result.dict()
        st.json(result_json)


def render_manual_plan_page() -> None:
    """Render a non-executable manual review plan."""
    st.header("人工确认计划")
    st.caption("根据最近策略、回测和风险诊断生成复核清单，不会连接券商或下单。")
    st.warning(GLOBAL_RISK_DISCLOSURE)

    strategy = st.session_state.get("last_strategy")
    backtest = st.session_state.get("last_backtest")
    diagnostics = st.session_state.get("last_risk_diagnostics", [])

    if strategy is None:
        st.info("还没有最近生成的策略。将使用默认高股息低波动策略生成演示计划。")
        try:
            strategy = parse_strategy_text("稳健高股息低波动策略").strategy
        except UnsafeStrategyRequest as exc:
            st.error(str(exc))
            return

    if st.button("生成人工确认前计划", type="primary"):
        plan = build_manual_review_plan(strategy, backtest=backtest, diagnostics=diagnostics)
        markdown = sanitize_investment_output(manual_plan_to_markdown(plan))
        st.session_state["last_manual_review_plan"] = plan
        st.session_state["last_manual_review_markdown"] = markdown

    markdown = st.session_state.get("last_manual_review_markdown")
    plan = st.session_state.get("last_manual_review_plan")
    if markdown and plan:
        st.markdown(markdown)
        with st.expander("计划 JSON", expanded=False):
            st.json(plan.model_dump() if hasattr(plan, "model_dump") else plan.dict())
        st.download_button(
            "下载人工确认计划",
            data=markdown,
            file_name="manual_review_plan.md",
            mime="text/markdown",
        )
    else:
        st.info("生成后会展示可下载的 Markdown 复核清单。")


def render_page_content(page: str) -> None:
    """Render one page without exposing the old sidebar navigation."""
    if page == "首页":
        render_home()
    elif page == "Demo 数据预览":
        render_data_preview()
    elif page == "A 股只读数据":
        render_a_share_data_page()
    elif page == "A 股公司研究":
        render_a_share_company_research_page()
    elif page == "A 股价格回测":
        render_a_share_backtest_page()
    elif page == "AI 投研助手":
        render_ai_copilot_page()
    elif page == "AI 小白问答":
        render_education_qa()
    elif page == "自然语言策略生成":
        render_strategy_generation()
    elif page == "策略上手工作流":
        render_strategy_workflow_page()
    elif page == "策略信号扫描":
        render_signal_scanner_page()
    elif page == "策略回测":
        render_backtest_page()
    elif page == "策略对比":
        render_strategy_comparison_page()
    elif page == "参数敏感性":
        render_parameter_sensitivity_page()
    elif page == "风险诊断":
        render_risk_page()
    elif page == "模拟盘":
        render_paper_trading_page()
    elif page == "人工确认计划":
        render_manual_plan_page()
    elif page == "复盘报告":
        render_review_page()
    elif page == "本地 Agent 路由":
        render_router_page()
    else:
        render_safety_lab()


def render_hidden_tool_drawer(current_page: str) -> None:
    """Keep expert tools available without showing a left navigation wall."""
    if current_page == DEFAULT_PAGE:
        return
    with st.expander("展开全部功能", expanded=False):
        st.caption("默认入口只保留自然语言助手；这些工具用于数据维护、调试和专业复核。")
        pages = [page for page in all_navigation_pages() if page != DEFAULT_PAGE]
        index = pages.index(current_page) if current_page in pages else 0
        selected_page = st.selectbox("选择要打开的工具", pages, index=index, key="hidden_tool_page")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("打开", use_container_width=True, key="hidden_tool_open"):
                st.session_state["current_page"] = selected_page
                st.rerun()
        with col2:
            if st.button("回入口", use_container_width=True, key="hidden_tool_home"):
                st.session_state["current_page"] = DEFAULT_PAGE
                st.rerun()


def main() -> None:
    """Run the Streamlit application."""
    apply_global_theme()
    configure_plotly_theme()
    if not enforce_optional_share_access():
        return
    if st.session_state.get("current_page") not in all_navigation_pages():
        st.session_state["current_page"] = DEFAULT_PAGE
    page = str(st.session_state.get("current_page", DEFAULT_PAGE))
    if page != DEFAULT_PAGE:
        if st.button("返回极简入口", use_container_width=False):
            st.session_state["current_page"] = DEFAULT_PAGE
            st.rerun()
        render_workspace_header(page)
    render_page_content(page)
    render_hidden_tool_drawer(page)
    if page != DEFAULT_PAGE:
        show_risk_footer()


if __name__ == "__main__":
    main()
