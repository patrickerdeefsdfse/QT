import pandas as pd

from src.data_layer.providers.akshare_provider import (
    AkShareDataProvider,
    normalize_akshare_company_info,
    normalize_akshare_code_name,
    normalize_akshare_financial_indicators,
    normalize_akshare_history,
    normalize_akshare_spot,
)
from src.data_layer.quality import (
    classify_market_frame,
    summarize_frame,
    validate_price_frame,
    validate_universe_frame,
)


class FakeAkShare:
    def stock_zh_a_spot_em(self):
        return pd.DataFrame(
            [
                {
                    "代码": "1",
                    "名称": "平安银行",
                    "最新价": 10.5,
                    "涨跌幅": 1.2,
                    "成交量": 1000,
                    "成交额": 100000,
                    "最高": 10.8,
                    "最低": 10.1,
                    "今开": 10.2,
                    "昨收": 10.3,
                    "市盈率-动态": 8.5,
                    "市净率": 0.9,
                    "总市值": 100000000,
                    "流通市值": 90000000,
                }
            ]
        )

    def stock_zh_a_hist(self, symbol, period, start_date, end_date, adjust):
        assert symbol == "000001"
        assert period == "daily"
        assert start_date
        assert end_date
        assert adjust == "qfq"
        return pd.DataFrame(
            [
                {
                    "日期": "2024-01-02",
                    "开盘": 10.0,
                    "收盘": 10.4,
                    "最高": 10.5,
                    "最低": 9.9,
                    "成交量": 1000,
                    "成交额": 100000,
                    "涨跌幅": 1.0,
                    "换手率": 0.5,
                },
                {
                    "日期": "2024-01-03",
                    "开盘": 10.4,
                    "收盘": 10.6,
                    "最高": 10.8,
                    "最低": 10.2,
                    "成交量": 1100,
                    "成交额": 120000,
                    "涨跌幅": 1.9,
                    "换手率": 0.6,
                },
            ]
        )

    def stock_individual_info_em(self, symbol):
        assert symbol == "000001"
        return pd.DataFrame(
            [
                {"item": "股票简称", "value": "平安银行"},
                {"item": "行业", "value": "银行"},
                {"item": "上市时间", "value": "19910403"},
                {"item": "主营业务", "value": "商业银行业务"},
            ]
        )

    def stock_financial_analysis_indicator(self, symbol):
        assert symbol == "000001"
        return pd.DataFrame(
            [
                {
                    "日期": "2024-12-31",
                    "净资产收益率(%)": 10.5,
                    "销售毛利率(%)": 25.0,
                    "资产负债率(%)": 88.0,
                    "营业收入同比增长率(%)": 5.0,
                    "净利润同比增长率(%)": 3.0,
                    "每股经营性现金流(元)": 1.2,
                },
                {
                    "日期": "2023-12-31",
                    "净资产收益率(%)": 9.5,
                    "销售毛利率(%)": 24.0,
                    "资产负债率(%)": 89.0,
                    "营业收入同比增长率(%)": 2.0,
                    "净利润同比增长率(%)": -1.0,
                    "每股经营性现金流(元)": 1.0,
                }
            ]
        )

    def stock_news_em(self, symbol):
        assert symbol == "000001"
        return pd.DataFrame(
            [
                {
                    "发布时间": "2025-01-02",
                    "新闻标题": "平安银行发布经营动态",
                    "新闻内容": "公开新闻内容",
                    "文章来源": "测试来源",
                    "新闻链接": "https://example.com/news",
                }
            ]
        )

    def stock_notice_report(self, symbol):
        return pd.DataFrame(
            [
                {
                    "公告日期": "2025-01-03",
                    "代码": "000001",
                    "名称": "平安银行",
                    "公告标题": "年度报告摘要",
                    "公告类型": "年度报告",
                    "网址": "https://example.com/notice",
                }
            ]
        )

    def stock_zh_a_disclosure_report_cninfo(self, symbol, start_date, end_date):
        assert symbol == "000001"
        assert start_date
        assert end_date
        return pd.DataFrame(
            [
                {
                    "公告时间": "2025-01-03",
                    "代码": "000001",
                    "简称": "平安银行",
                    "公告标题": "年度报告摘要",
                    "公告链接": "https://example.com/notice",
                }
            ]
        )

    def stock_board_industry_cons_em(self, symbol):
        assert symbol == "银行"
        return pd.DataFrame(
            [
                {
                    "代码": "000001",
                    "名称": "平安银行",
                    "最新价": 10.5,
                    "涨跌幅": 1.2,
                    "市盈率-动态": 8.5,
                    "市净率": 0.9,
                    "总市值": 100000000,
                },
                {
                    "代码": "600000",
                    "名称": "浦发银行",
                    "最新价": 8.0,
                    "涨跌幅": 0.5,
                    "市盈率-动态": 7.5,
                    "市净率": 0.7,
                    "总市值": 80000000,
                },
            ]
        )


class FallbackHistoryAkShare(FakeAkShare):
    def stock_zh_a_hist(self, symbol, period, start_date, end_date, adjust):
        raise ConnectionError("primary endpoint disconnected")

    def stock_zh_a_daily(self, symbol, start_date, end_date, adjust):
        assert symbol == "sz000001"
        return pd.DataFrame(
            [
                {
                    "date": "2024-01-02",
                    "open": 10.0,
                    "close": 10.3,
                    "high": 10.4,
                    "low": 9.9,
                    "volume": 1000,
                    "amount": 100000,
                    "turnover": 0.5,
                }
            ]
        )

    def stock_zh_a_hist_tx(self, symbol, start_date, end_date, adjust):
        raise AssertionError("Tencent fallback should not be needed when Sina succeeds")


def test_normalize_akshare_spot_maps_columns():
    raw = FakeAkShare().stock_zh_a_spot_em()

    frame = normalize_akshare_spot(raw)

    assert frame.iloc[0]["symbol"] == "000001"
    assert frame.iloc[0]["source"] == "akshare.stock_zh_a_spot_em"
    assert bool(frame.iloc[0]["is_real_data"]) is True
    assert validate_price_frame(frame) == []


def test_normalize_akshare_code_name_builds_fallback_universe():
    raw = pd.DataFrame([{"code": "1", "name": "平安银行"}])

    frame = normalize_akshare_code_name(raw)

    assert frame.iloc[0]["symbol"] == "000001"
    assert frame.iloc[0]["source"] == "akshare.stock_info_a_code_name"
    assert bool(frame.iloc[0]["is_realtime_snapshot"]) is False
    assert classify_market_frame(frame) == "universe_fallback"
    assert validate_universe_frame(frame) == []
    assert "close 存在无法解析的数值。" in validate_price_frame(frame)


def test_normalize_akshare_history_maps_columns():
    raw = FakeAkShare().stock_zh_a_hist("000001", "daily", "20240101", "20240103", "qfq")

    frame = normalize_akshare_history(raw, "000001", adjust="qfq")

    assert frame["date"].to_list() == ["2024-01-02", "2024-01-03"]
    assert frame.iloc[0]["symbol"] == "000001"
    assert frame.iloc[0]["adjust"] == "qfq"
    assert validate_price_frame(frame) == []


def test_normalize_company_info_and_financial_indicators():
    info = normalize_akshare_company_info(FakeAkShare().stock_individual_info_em("000001"), "000001")
    financials = normalize_akshare_financial_indicators(
        FakeAkShare().stock_financial_analysis_indicator("000001"),
        "000001",
    )

    assert info.iloc[0]["symbol"] == "000001"
    assert {"item", "value", "source"}.issubset(info.columns)
    assert financials.iloc[0]["report_date"] == "2024-12-31"
    assert financials.iloc[0]["source"] == "akshare.stock_financial_analysis_indicator"


def test_akshare_provider_uses_cache(tmp_path):
    provider = AkShareDataProvider(cache_dir=tmp_path, ak_module=FakeAkShare())

    first = provider.stock_history(
        "000001",
        start_date="20240101",
        end_date="20240103",
        adjust="qfq",
        refresh=True,
    )
    cached = provider.stock_history(
        "000001",
        start_date="20240101",
        end_date="20240103",
        adjust="qfq",
        refresh=False,
    )

    assert len(first) == 2
    assert len(cached) == 2
    assert summarize_frame(cached)["symbols"] == 1
    assert list(tmp_path.glob("*.csv"))
    assert list(tmp_path.glob("*.meta.json"))


def test_akshare_provider_uses_history_fallback_when_primary_endpoint_fails(tmp_path):
    provider = AkShareDataProvider(cache_dir=tmp_path, ak_module=FallbackHistoryAkShare())

    frame = provider.stock_history(
        "000001",
        start_date="20240101",
        end_date="20240103",
        adjust="qfq",
        refresh=True,
    )

    assert frame.iloc[0]["symbol"] == "000001"
    assert frame.iloc[0]["source"] == "akshare.stock_zh_a_daily"
    assert frame.iloc[0]["turnover_rate"] == 0.5
    assert validate_price_frame(frame) == []
    candidates = provider.history_cache_candidates("000001", adjust="qfq")
    assert candidates[0]["rows"] == 1


def test_akshare_provider_fetches_optional_company_research_frames(tmp_path):
    provider = AkShareDataProvider(cache_dir=tmp_path, ak_module=FakeAkShare())

    profile = provider.stock_individual_info("000001", refresh=True)
    financials = provider.stock_financial_indicators("000001", refresh=True)
    news = provider.stock_news("000001", refresh=True)
    announcements = provider.stock_announcements("000001", refresh=True)
    peers = provider.industry_peers("银行", refresh=True)

    assert profile["item"].to_list()[0] == "股票简称"
    assert financials.iloc[0]["report_date"] == "2024-12-31"
    assert news.iloc[0]["title"] == "平安银行发布经营动态"
    assert announcements.iloc[0]["title"] == "年度报告摘要"
    assert peers["symbol"].to_list() == ["000001", "600000"]
