"""Placeholder for a future Tushare provider."""

from __future__ import annotations


class TushareProviderNotConfigured(RuntimeError):
    """Raised when the future Tushare provider is used in MVP."""


def create_tushare_provider() -> None:
    """Refuse Tushare access in the local MVP."""
    raise TushareProviderNotConfigured(
        "Tushare may require token/authorization and is reserved for a future version. "
        "The MVP uses local demo data only."
    )
