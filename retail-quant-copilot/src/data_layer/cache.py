"""Small CSV cache helpers for optional external research data."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class CacheMetadata:
    """Metadata recorded next to one cached CSV file."""

    provider: str
    dataset: str
    fetched_at: str
    source: str
    rows: int
    note: str = ""


class CsvDataCache:
    """A tiny cache that stores data frames and metadata side by side."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def csv_path(self, key: str) -> Path:
        """Return the CSV path for a cache key."""
        return self.base_dir / f"{key}.csv"

    def metadata_path(self, key: str) -> Path:
        """Return the metadata path for a cache key."""
        return self.base_dir / f"{key}.meta.json"

    def exists(self, key: str) -> bool:
        """Return whether a cached CSV exists."""
        return self.csv_path(key).exists()

    def is_fresh(self, key: str, ttl: timedelta) -> bool:
        """Return whether cached metadata is within a TTL window."""
        metadata_path = self.metadata_path(key)
        if not self.csv_path(key).exists() or not metadata_path.exists():
            return False
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            fetched_at = datetime.fromisoformat(metadata["fetched_at"])
        except (KeyError, ValueError, json.JSONDecodeError):
            return False
        return datetime.now(timezone.utc) - fetched_at <= ttl

    def load(self, key: str) -> pd.DataFrame:
        """Load a cached CSV."""
        return pd.read_csv(self.csv_path(key))

    def load_metadata(self, key: str) -> CacheMetadata | None:
        """Load metadata for a cached CSV."""
        path = self.metadata_path(key)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return CacheMetadata(**data)

    def save(self, key: str, frame: pd.DataFrame, metadata: CacheMetadata) -> Path:
        """Persist a CSV and its metadata."""
        self.base_dir.mkdir(parents=True, exist_ok=True)
        csv_path = self.csv_path(key)
        frame.to_csv(csv_path, index=False, encoding="utf-8")
        self.metadata_path(key).write_text(
            json.dumps(asdict(metadata), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return csv_path


def utc_now_iso() -> str:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()
