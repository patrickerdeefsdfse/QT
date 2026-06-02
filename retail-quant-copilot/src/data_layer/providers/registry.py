"""Data provider registry with explicit MVP availability boundaries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from src.data_layer.providers.base import DataProvider
from src.data_layer.providers.akshare_provider import AkShareDataProvider, AkShareProviderNotConfigured
from src.data_layer.providers.demo_provider import DemoDataProvider


ProviderName = Literal["demo", "akshare", "tushare", "openbb"]


class DataProviderUnavailable(RuntimeError):
    """Raised when a planned provider is requested before it is configured."""


@dataclass(frozen=True)
class ProviderStatus:
    """Availability metadata for one data provider."""

    name: ProviderName
    display_name: str
    status: Literal["active", "planned", "disabled"]
    market_scope: str
    requires_authorization: bool
    note: str


PROVIDER_STATUS: dict[ProviderName, ProviderStatus] = {
    "demo": ProviderStatus(
        name="demo",
        display_name="本地 demo 数据",
        status="active",
        market_scope="synthetic_demo",
        requires_authorization=False,
        note="当前默认数据源，只读取本地合成 CSV。",
    ),
    "akshare": ProviderStatus(
        name="akshare",
        display_name="AkShare 公开数据适配器",
        status="active",
        market_scope="A_share_public_data",
        requires_authorization=False,
        note="可选只读适配器。安装 requirements-data.txt 后可拉取 A 股研究数据并缓存到本地。",
    ),
    "tushare": ProviderStatus(
        name="tushare",
        display_name="Tushare 数据适配器",
        status="planned",
        market_scope="A_share_public_or_token_data",
        requires_authorization=True,
        note="可能需要 token 和授权审查，不能默认启用。",
    ),
    "openbb": ProviderStatus(
        name="openbb",
        display_name="OpenBB 数据适配器",
        status="planned",
        market_scope="multi_market_public_data",
        requires_authorization=False,
        note="可作为多市场研究数据接口候选，MVP 暂不启用。",
    ),
}


def list_provider_status() -> list[ProviderStatus]:
    """Return provider availability metadata for UI and docs."""
    return list(PROVIDER_STATUS.values())


def get_data_provider(name: ProviderName = "demo") -> DataProvider:
    """Return an active provider, refusing planned providers by default."""
    if name == "demo":
        return DemoDataProvider()

    if name == "akshare":
        try:
            return AkShareDataProvider()
        except AkShareProviderNotConfigured as exc:
            raise DataProviderUnavailable(str(exc)) from exc

    status = PROVIDER_STATUS[name]
    raise DataProviderUnavailable(
        f"{status.display_name} 当前状态为 {status.status}，尚未启用。{status.note}"
    )
