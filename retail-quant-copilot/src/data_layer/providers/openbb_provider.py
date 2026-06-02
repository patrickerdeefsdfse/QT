"""Placeholder for a future OpenBB provider."""

from __future__ import annotations


class OpenBBProviderNotConfigured(RuntimeError):
    """Raised when the future OpenBB provider is used in MVP."""


def create_openbb_provider() -> None:
    """Refuse OpenBB access in the local MVP."""
    raise OpenBBProviderNotConfigured(
        "OpenBB provider is reserved for a future version. The MVP uses local demo data only."
    )
