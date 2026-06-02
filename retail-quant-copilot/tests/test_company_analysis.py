from src.data_layer.providers.akshare_provider import AkShareDataProvider
from src.research.company_analysis import (
    build_company_research,
    format_company_research_markdown,
    normalize_a_share_symbol,
)
from tests.test_akshare_provider import FakeAkShare


def test_normalize_a_share_symbol_accepts_common_inputs():
    assert normalize_a_share_symbol("1") == "000001"
    assert normalize_a_share_symbol("sz000001") == "000001"


def test_build_company_research_returns_structured_sections(tmp_path):
    provider = AkShareDataProvider(cache_dir=tmp_path, ak_module=FakeAkShare())

    result = build_company_research("000001", provider=provider, refresh=True, history_days=120)

    assert result.symbol == "000001"
    assert result.name == "平安银行"
    assert result.industry == "银行"
    assert "商业银行业务" in result.business_summary
    assert "ROE" in result.financial_summary
    assert result.history_metrics["total_return"] > 0
    assert result.financial_trends["净资产收益率(%)"]["direction"] == "改善"
    assert result.peer_comparison["peer_count"] == 2
    assert result.scorecard["data_completeness_score"] == 100
    assert result.scorecard["research_readiness"] == "可做初步研究"
    assert result.executive_summary
    assert len(result.evidence_matrix) == 6
    assert result.data_quality["usable_blocks"] == 5
    assert "历史行情" in result.data_quality["missing_blocks"]
    assert result.review_checklist
    assert result.report_markdown.startswith("# 平安银行")
    assert result.tables["peers"]
    assert result.tables["news"]
    assert any("不构成证券投资建议" in risk for risk in result.risks)


def test_format_company_research_markdown_contains_core_sections(tmp_path):
    provider = AkShareDataProvider(cache_dir=tmp_path, ak_module=FakeAkShare())
    result = build_company_research("000001", provider=provider, refresh=True, history_days=120)

    markdown = format_company_research_markdown(result)

    assert "## 业务" in markdown
    assert "## 核心结论" in markdown
    assert "## 证据矩阵" in markdown
    assert "## 人工复核清单" in markdown
    assert "## 风险观察" in markdown
    assert "公开信息整理" in markdown
