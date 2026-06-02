"""Shareable Markdown reports for copilot outputs."""

from __future__ import annotations

import hashlib
from html import escape
from datetime import datetime
from pathlib import Path
from typing import Any

from config.constants import GLOBAL_RISK_DISCLOSURE
from config.settings import DATA_DIR


SHARE_DIR = DATA_DIR / "shared_reports"


def _rows_to_markdown(rows: list[dict[str, Any]]) -> str:
    """Render simple list rows as Markdown table."""
    if not rows:
        return "暂无。"
    columns = list(rows[0].keys())
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join(["---"] * len(columns)) + " |",
    ]
    for row in rows:
        values = [str(row.get(column, "")).replace("\n", " ") for column in columns]
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def _rows_to_text(rows: list[dict[str, Any]]) -> str:
    """Render evidence/plan rows as copy-friendly plain text."""
    if not rows:
        return "暂无。"
    lines: list[str] = []
    for index, row in enumerate(rows, start=1):
        values = [
            f"{column}: {str(value).replace(chr(10), ' ')}"
            for column, value in row.items()
            if value not in (None, "")
        ]
        lines.append(f"{index}. " + "；".join(values))
    return "\n".join(lines)


def _payload_summary_markdown(payload: dict[str, Any]) -> str:
    """Render structured copilot payload highlights as Markdown."""
    if not payload:
        return "暂无。"
    lines: list[str] = []
    interpretation = payload.get("strategy_interpretation")
    if isinstance(interpretation, dict) and interpretation:
        lines.extend(["### 我理解的策略", ""])
        for key, value in interpretation.items():
            lines.append(f"- {key}：{value}")
        lines.append("")
    beginner = payload.get("beginner_result")
    if isinstance(beginner, dict) and beginner:
        lines.extend(["### 小白摘要", ""])
        for key, value in beginner.items():
            if isinstance(value, list):
                lines.append(f"- {key}：")
                lines.extend(f"  - {item}" for item in value)
            else:
                lines.append(f"- {key}：{value}")
        lines.append("")
    quality_gate = payload.get("quality_gate")
    if isinstance(quality_gate, dict) and quality_gate:
        lines.extend(["### Agent 质量复核", ""])
        lines.append(f"- 质量评分：{quality_gate.get('score', '暂无')} / 100")
        lines.append(f"- 状态：{quality_gate.get('status', '暂无')}")
        findings = quality_gate.get("findings") or []
        if findings:
            lines.append("- 复核提示：")
            lines.extend(f"  - {item}" for item in findings[:4])
        lines.append("")
    metrics = payload.get("metrics")
    if isinstance(metrics, dict) and metrics:
        lines.extend(["### 回测核心指标", ""])
        metric_labels = {
            "total_return": "历史总收益",
            "annualized_return": "年化收益",
            "max_drawdown": "最大回撤",
            "volatility": "年化波动",
            "sharpe_ratio": "夏普比率",
            "benchmark_return": "买入持有收益",
            "benchmark_max_drawdown": "买入持有最大回撤",
            "benchmark_sharpe_ratio": "买入持有夏普",
            "exposure_ratio": "持仓时间占比",
            "win_rate": "完整交易胜率",
            "trade_count": "交易次数",
            "data_quality_score": "数据质量评分",
            "robustness_score": "稳健性评分",
        }
        percent_keys = {
            "total_return",
            "annualized_return",
            "max_drawdown",
            "volatility",
            "benchmark_return",
            "benchmark_max_drawdown",
            "exposure_ratio",
            "win_rate",
        }
        for key, label in metric_labels.items():
            if key not in metrics or metrics[key] is None:
                continue
            value = metrics[key]
            if key in percent_keys:
                value_text = f"{float(value):.2%}"
            elif isinstance(value, float):
                value_text = f"{value:.2f}"
            else:
                value_text = str(value)
            lines.append(f"- {label}：{value_text}")
        lines.append("")
    data_quality = payload.get("data_quality")
    if isinstance(data_quality, dict) and data_quality:
        lines.extend(["### 数据可信度", ""])
        lines.append(f"- 质量评分：{data_quality.get('quality_score', '暂无')} / 100")
        lines.append(f"- 可信度结论：{data_quality.get('credibility_label', '暂无')}")
        lines.append(f"- 样本区间：{data_quality.get('start_date', '暂无')} 至 {data_quality.get('end_date', '暂无')}")
        lines.append(f"- 样本跨度：{float(data_quality.get('coverage_years', 0.0)):.1f} 年")
        lines.append(f"- 交易日样本：{data_quality.get('deduped_rows', data_quality.get('raw_rows', '暂无'))}")
        lines.append(f"- 数据来源：{'、'.join(data_quality.get('sources', [])) or '未标注'}")
        lines.append(f"- 复权口径：{'、'.join(data_quality.get('adjusts', [])) or '未标注'}")
        missing_market_fields = data_quality.get("missing_market_fields") or []
        if missing_market_fields:
            lines.append(f"- 缺失字段：{'、'.join(missing_market_fields)}")
        notes = data_quality.get("notes") or []
        if notes:
            lines.append("- 数据提示：" + "；".join(str(item) for item in notes[:4]))
        lines.append("")
    execution_quality = payload.get("execution_quality")
    if isinstance(execution_quality, dict) and execution_quality:
        lines.extend(["### 成交执行质量", ""])
        lines.append(f"- 信号总数：{execution_quality.get('total_signals', 0)}")
        lines.append(f"- 实际成交：{execution_quality.get('executed_trades', 0)}")
        lines.append(f"- 约束拦截：{execution_quality.get('rejected_signals', 0)}")
        lines.append(f"- 成交率：{float(execution_quality.get('execution_rate', 1.0)):.2%}")
        lines.append(f"- 约束口径：{execution_quality.get('constraint_model', '日线近似成交约束')}")
        rejected = payload.get("rejected_signals") or []
        if rejected:
            lines.append("- 成交失败样例：")
            for item in rejected[:5]:
                lines.append(
                    f"  - {item.get('date', '')} {item.get('side', '')} "
                    f"{item.get('price', '')}：{item.get('reason', '')}"
                )
        lines.append("")
    robustness = payload.get("robustness_checks")
    if isinstance(robustness, dict) and robustness:
        sensitivity = robustness.get("sensitivity") or {}
        sensitivity_summary = sensitivity.get("summary") or {}
        sample_split = robustness.get("sample_split") or {}
        lines.extend(["### 稳健性快检", ""])
        lines.append(f"- 稳健性评分：{robustness.get('robustness_score', 0)} / 100")
        lines.append(f"- 稳健性结论：{robustness.get('robustness_label', '暂无')}")
        lines.append(f"- 参数敏感性：{sensitivity_summary.get('conclusion', '暂无结论')}")
        if sample_split.get("available"):
            lines.append(f"- 样本外验证：{(sample_split.get('summary') or {}).get('conclusion', '暂无结论')}")
        else:
            lines.append(f"- 样本外验证：{sample_split.get('reason', '样本不足')}")
        rows = sensitivity.get("rows") or []
        if rows:
            lines.append("- 参数扰动样例：")
            for row in rows[:5]:
                lines.append(
                    f"  - {row.get('场景', '')}：总收益 {float(row.get('总收益', 0.0)):.2%}，"
                    f"最大回撤 {float(row.get('最大回撤', 0.0)):.2%}，交易 {row.get('交易次数', 0)} 次"
                )
        lines.append("")
    return "\n".join(lines).strip() or "暂无。"


def _payload_summary_text(payload: dict[str, Any]) -> str:
    """Render structured copilot payload highlights as plain text."""
    if not payload:
        return "暂无。"
    lines: list[str] = []
    interpretation = payload.get("strategy_interpretation")
    if isinstance(interpretation, dict) and interpretation:
        lines.append("我理解的策略：")
        lines.extend(f"- {key}：{value}" for key, value in interpretation.items())
    beginner = payload.get("beginner_result")
    if isinstance(beginner, dict) and beginner:
        if lines:
            lines.append("")
        lines.append("小白摘要：")
        for key, value in beginner.items():
            if isinstance(value, list):
                lines.append(f"- {key}：")
                lines.extend(f"  - {item}" for item in value)
            else:
                lines.append(f"- {key}：{value}")
    quality_gate = payload.get("quality_gate")
    if isinstance(quality_gate, dict) and quality_gate:
        if lines:
            lines.append("")
        lines.append("Agent 质量复核：")
        lines.append(f"- 质量评分：{quality_gate.get('score', '暂无')} / 100")
        lines.append(f"- 状态：{quality_gate.get('status', '暂无')}")
        for item in (quality_gate.get("findings") or [])[:4]:
            lines.append(f"- {item}")
    metrics = payload.get("metrics")
    if isinstance(metrics, dict) and metrics:
        if lines:
            lines.append("")
        lines.append("回测核心指标：")
        for key, label in [
            ("total_return", "历史总收益"),
            ("annualized_return", "年化收益"),
            ("max_drawdown", "最大回撤"),
            ("benchmark_return", "买入持有收益"),
            ("exposure_ratio", "持仓时间占比"),
            ("trade_count", "交易次数"),
            ("data_quality_score", "数据质量评分"),
            ("robustness_score", "稳健性评分"),
        ]:
            if key in metrics and metrics[key] is not None:
                value = metrics[key]
                if key in {"total_return", "annualized_return", "max_drawdown", "benchmark_return", "exposure_ratio"}:
                    value = f"{float(value):.2%}"
                lines.append(f"- {label}：{value}")
    data_quality = payload.get("data_quality")
    if isinstance(data_quality, dict) and data_quality:
        if lines:
            lines.append("")
        lines.append("数据可信度：")
        lines.append(f"- 质量评分：{data_quality.get('quality_score', '暂无')} / 100")
        lines.append(f"- 可信度结论：{data_quality.get('credibility_label', '暂无')}")
        lines.append(f"- 样本区间：{data_quality.get('start_date', '暂无')} 至 {data_quality.get('end_date', '暂无')}")
        lines.append(f"- 样本跨度：{float(data_quality.get('coverage_years', 0.0)):.1f} 年")
        lines.append(f"- 数据来源：{'、'.join(data_quality.get('sources', [])) or '未标注'}")
    execution_quality = payload.get("execution_quality")
    if isinstance(execution_quality, dict) and execution_quality:
        if lines:
            lines.append("")
        lines.append("成交执行质量：")
        lines.append(f"- 信号总数：{execution_quality.get('total_signals', 0)}")
        lines.append(f"- 实际成交：{execution_quality.get('executed_trades', 0)}")
        lines.append(f"- 约束拦截：{execution_quality.get('rejected_signals', 0)}")
        lines.append(f"- 成交率：{float(execution_quality.get('execution_rate', 1.0)):.2%}")
    robustness = payload.get("robustness_checks")
    if isinstance(robustness, dict) and robustness:
        if lines:
            lines.append("")
        sensitivity_summary = (robustness.get("sensitivity") or {}).get("summary") or {}
        sample_split = robustness.get("sample_split") or {}
        lines.append("稳健性快检：")
        lines.append(f"- 稳健性评分：{robustness.get('robustness_score', 0)} / 100")
        lines.append(f"- 结论：{robustness.get('robustness_label', '暂无')}")
        lines.append(f"- 参数敏感性：{sensitivity_summary.get('conclusion', '暂无结论')}")
        if sample_split.get("available"):
            lines.append(f"- 样本外验证：{(sample_split.get('summary') or {}).get('conclusion', '暂无结论')}")
        else:
            lines.append(f"- 样本外验证：{sample_split.get('reason', '样本不足')}")
    return "\n".join(lines).strip() or "暂无。"


def build_copilot_share_markdown(result: Any) -> str:
    """Build a portable Markdown report from an InvestmentCopilotResult-like object."""
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    evidence_rows = result.evidence_rows() if hasattr(result, "evidence_rows") else []
    plan_rows = result.plan_rows() if hasattr(result, "plan_rows") else []
    step_rows = result.step_rows() if hasattr(result, "step_rows") else []
    warnings = getattr(result, "warnings", []) or []
    payload = getattr(result, "payload", {}) if isinstance(getattr(result, "payload", {}), dict) else {}
    lines = [
        "# 天元报告",
        "",
        f"- 生成时间：{created_at}",
        f"- 问题：{getattr(result, 'user_input', '')}",
        f"- 回答来源：{getattr(result, 'provider', 'local')}",
        "",
        "## 核心回答",
        "",
        str(getattr(result, "answer", "")),
        "",
        "## 结构化摘要",
        "",
        _payload_summary_markdown(payload),
        "",
        "## Agent 执行计划",
        "",
        _rows_to_markdown(plan_rows),
        "",
        "## Agent 执行步骤",
        "",
        _rows_to_markdown(step_rows),
        "",
        "## RAG 证据",
        "",
        _rows_to_markdown(evidence_rows),
        "",
        "## 提醒与局限",
        "",
    ]
    if warnings:
        lines.extend(f"- {warning}" for warning in warnings)
    else:
        lines.append("- 暂无额外提醒。")
    lines.extend(["", GLOBAL_RISK_DISCLOSURE, ""])
    return "\n".join(lines)


def build_copilot_share_text(result: Any) -> str:
    """Build a plain-text report that is easy to paste into chat apps."""
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    evidence_rows = result.evidence_rows() if hasattr(result, "evidence_rows") else []
    plan_rows = result.plan_rows() if hasattr(result, "plan_rows") else []
    step_rows = result.step_rows() if hasattr(result, "step_rows") else []
    warnings = getattr(result, "warnings", []) or []
    payload = getattr(result, "payload", {}) if isinstance(getattr(result, "payload", {}), dict) else {}
    warning_text = "\n".join(f"- {warning}" for warning in warnings) if warnings else "- 暂无额外提醒。"
    lines = [
        "天元报告",
        f"生成时间：{created_at}",
        f"问题：{getattr(result, 'user_input', '')}",
        f"回答来源：{getattr(result, 'provider', 'local')}",
        "",
        "【核心回答】",
        str(getattr(result, "answer", "")),
        "",
        "【结构化摘要】",
        _payload_summary_text(payload),
        "",
        "【执行计划】",
        _rows_to_text(plan_rows),
        "",
        "【执行步骤】",
        _rows_to_text(step_rows),
        "",
        "【RAG 证据】",
        _rows_to_text(evidence_rows),
        "",
        "【提醒与局限】",
        warning_text,
        "",
        GLOBAL_RISK_DISCLOSURE,
        "",
    ]
    return "\n".join(lines)


def build_copilot_share_html(result: Any) -> str:
    """Build a self-contained HTML report for browser sharing."""
    markdown = build_copilot_share_markdown(result)
    safe_lines = []
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            safe_lines.append(f"<h1>{escape(stripped[2:])}</h1>")
        elif stripped.startswith("## "):
            safe_lines.append(f"<h2>{escape(stripped[3:])}</h2>")
        elif stripped.startswith("### "):
            safe_lines.append(f"<h3>{escape(stripped[4:])}</h3>")
        elif stripped.startswith("- "):
            safe_lines.append(f"<p class=\"bullet\">{escape(stripped)}</p>")
        elif stripped.startswith("|"):
            safe_lines.append(f"<pre>{escape(stripped)}</pre>")
        elif not stripped:
            safe_lines.append("")
        else:
            safe_lines.append(f"<p>{escape(stripped)}</p>")
    body = "\n".join(safe_lines)
    return f"""<!doctype html>
<html lang=\"zh-CN\">
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>天元报告</title>
  <style>
    :root {{
      color-scheme: light;
      --bg: #fbf8ff;
      --ink: #241a35;
      --muted: #665477;
      --line: #e8dcf7;
      --accent: #7c3aed;
      --surface: #ffffff;
    }}
    body {{
      margin: 0;
      background: radial-gradient(circle at top, #f3e8ff 0, #fbf8ff 42%, #ffffff 100%);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif;
      line-height: 1.68;
    }}
    main {{
      max-width: 920px;
      margin: 0 auto;
      padding: 48px 22px 72px;
    }}
    h1 {{
      font-size: clamp(2rem, 6vw, 4rem);
      margin: 0 0 24px;
      color: var(--accent);
      letter-spacing: 0;
    }}
    h2 {{
      border-top: 1px solid var(--line);
      margin: 34px 0 14px;
      padding-top: 22px;
      font-size: 1.35rem;
    }}
    h3 {{
      margin: 24px 0 10px;
      font-size: 1.05rem;
    }}
    p, pre {{
      background: rgba(255,255,255,0.72);
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 12px 14px;
      margin: 8px 0;
      overflow-x: auto;
    }}
    .bullet {{
      color: var(--muted);
    }}
  </style>
</head>
<body>
  <main>
{body}
  </main>
</body>
</html>
"""


def save_share_report(markdown: str) -> tuple[str, Path]:
    """Save a shareable report and return its id/path."""
    SHARE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(markdown.encode("utf-8")).hexdigest()[:10]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_id = f"{timestamp}_{digest}"
    path = SHARE_DIR / f"{report_id}.md"
    path.write_text(markdown, encoding="utf-8")
    return report_id, path


def save_share_text(text: str) -> tuple[str, Path]:
    """Save a plain-text report and return its id/path."""
    SHARE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_id = f"{timestamp}_{digest}"
    path = SHARE_DIR / f"{report_id}.txt"
    path.write_text(text, encoding="utf-8")
    return report_id, path


def save_share_html(html: str) -> tuple[str, Path]:
    """Save a browser-readable HTML report and return its id/path."""
    SHARE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(html.encode("utf-8")).hexdigest()[:10]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_id = f"{timestamp}_{digest}"
    path = SHARE_DIR / f"{report_id}.html"
    path.write_text(html, encoding="utf-8")
    return report_id, path
