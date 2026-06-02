"""Resolve natural-language A-share mentions to symbols."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from config.settings import EXTERNAL_DATA_DIR


@dataclass(frozen=True)
class SymbolResolution:
    """Resolved stock mention."""

    symbol: str
    name: str = ""
    source: str = "unknown"
    confidence: float = 0.0


COMMON_A_SHARE_ALIASES: dict[str, tuple[str, str]] = {
    "麦格米特": ("002851", "麦格米特"),
    "贵州茅台": ("600519", "贵州茅台"),
    "茅台": ("600519", "贵州茅台"),
    "平安银行": ("000001", "平安银行"),
    "宁德时代": ("300750", "宁德时代"),
    "比亚迪": ("002594", "比亚迪"),
}


def _normalize_name(value: object) -> str:
    """Normalize A-share names for fuzzy matching."""
    return str(value or "").replace(" ", "").replace("Ａ", "A").strip()


def _spot_cache_path() -> object:
    return EXTERNAL_DATA_DIR / "akshare" / "stock_zh_a_spot_em.csv"


def load_symbol_universe() -> pd.DataFrame:
    """Load local symbol/name universe if available."""
    path = _spot_cache_path()
    if not path.exists():
        return pd.DataFrame(columns=["symbol", "name"])
    frame = pd.read_csv(path, dtype={"symbol": str})
    if "symbol" not in frame.columns or "name" not in frame.columns:
        return pd.DataFrame(columns=["symbol", "name"])
    frame = frame[["symbol", "name"]].dropna().copy()
    frame["symbol"] = frame["symbol"].astype(str).str.extract(r"(\d{1,6})", expand=False).str.zfill(6)
    frame["name"] = frame["name"].map(_normalize_name)
    return frame.drop_duplicates(subset=["symbol"])


def resolve_a_share_mention(text: str) -> SymbolResolution | None:
    """Resolve a code or company name in user text."""
    import re

    code_match = re.search(r"(?<!\d)(?:sh|sz)?(\d{6})(?!\d)", text or "", flags=re.IGNORECASE)
    if code_match:
        return SymbolResolution(symbol=code_match.group(1), source="code", confidence=1.0)

    normalized_text = _normalize_name(text)
    for alias, (symbol, name) in COMMON_A_SHARE_ALIASES.items():
        if alias in normalized_text:
            return SymbolResolution(symbol=symbol, name=name, source="alias", confidence=0.95)

    universe = load_symbol_universe()
    if universe.empty:
        return None

    candidates: list[SymbolResolution] = []
    for row in universe.itertuples(index=False):
        name = _normalize_name(row.name)
        if len(name) < 2:
            continue
        if name in normalized_text:
            candidates.append(
                SymbolResolution(
                    symbol=str(row.symbol).zfill(6),
                    name=name,
                    source="local_spot_cache",
                    confidence=min(0.9, 0.45 + len(name) / max(8, len(normalized_text))),
                )
            )
    if not candidates:
        return None
    return sorted(candidates, key=lambda item: item.confidence, reverse=True)[0]
