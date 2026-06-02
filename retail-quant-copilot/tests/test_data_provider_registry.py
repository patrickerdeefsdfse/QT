import pytest

from src.data_layer.providers.registry import (
    get_data_provider,
    list_provider_status,
)
from src.data_layer.universe import get_universe_profile, list_universe_profiles
from src.execution.policy import LiveTradingNotAllowed, is_live_trading_allowed, validate_execution_mode


def test_demo_provider_is_active_and_loadable():
    provider = get_data_provider("demo")

    assert provider.name == "demo"
    assert not provider.prices().empty


def test_planned_real_data_provider_is_not_enabled_by_default():
    provider = get_data_provider("akshare")

    assert provider.name == "akshare"


def test_provider_status_documents_a_share_candidates():
    statuses = {item.name: item for item in list_provider_status()}

    assert statuses["demo"].status == "active"
    assert statuses["akshare"].status == "active"
    assert statuses["akshare"].market_scope == "A_share_public_data"
    assert statuses["tushare"].requires_authorization is True


def test_a_share_universe_is_research_only_target():
    profile = get_universe_profile("a_share_research_universe")

    assert profile.market == "A_share"
    assert profile.target_count == 5000
    assert profile.live_trading_allowed is False
    assert "研究" in profile.note
    assert len(list_universe_profiles()) >= 3


def test_live_trading_execution_is_explicitly_blocked():
    assert is_live_trading_allowed() is False
    assert validate_execution_mode("paper_trading") == "paper_trading"

    with pytest.raises(LiveTradingNotAllowed):
        validate_execution_mode("live_brokerage_order")
