"""Research universe definitions for demo and future public-data modes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


UniverseName = Literal["demo_stock_universe", "demo_etf_universe", "a_share_research_universe"]


@dataclass(frozen=True)
class UniverseProfile:
    """Human-readable description of a research universe."""

    name: UniverseName
    display_name: str
    market: str
    current_count: int
    target_count: int | None
    data_status: str
    live_trading_allowed: bool
    note: str


UNIVERSE_PROFILES: dict[UniverseName, UniverseProfile] = {
    "demo_stock_universe": UniverseProfile(
        name="demo_stock_universe",
        display_name="本地 demo 股票池",
        market="demo",
        current_count=8,
        target_count=None,
        data_status="active_local_synthetic",
        live_trading_allowed=False,
        note="当前 MVP 使用的 8 只合成股票，仅用于离线功能验证。",
    ),
    "demo_etf_universe": UniverseProfile(
        name="demo_etf_universe",
        display_name="本地 demo ETF 池",
        market="demo",
        current_count=3,
        target_count=None,
        data_status="active_local_synthetic",
        live_trading_allowed=False,
        note="当前 MVP 使用的 3 只合成 ETF，用于定投和组合训练。",
    ),
    "a_share_research_universe": UniverseProfile(
        name="a_share_research_universe",
        display_name="A 股全市场研究股票池",
        market="A_share",
        current_count=0,
        target_count=5000,
        data_status="planned_public_data_adapter",
        live_trading_allowed=False,
        note=(
            "后续版本可通过授权公开数据源扩展到 5000+ A 股标的，"
            "但仍只用于研究、回测、风控和人工确认前的计划生成。"
        ),
    ),
}


def get_universe_profile(name: str) -> UniverseProfile:
    """Return one universe profile or raise a friendly error."""
    try:
        return UNIVERSE_PROFILES[name]  # type: ignore[index]
    except KeyError as exc:
        known = ", ".join(sorted(UNIVERSE_PROFILES))
        raise ValueError(f"未知研究股票池：{name}。可选值：{known}") from exc


def list_universe_profiles() -> list[UniverseProfile]:
    """Return all known research universe profiles."""
    return list(UNIVERSE_PROFILES.values())
