"""Research experiment records for reproducible local runs."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from config.settings import EXTERNAL_DATA_DIR


@dataclass(frozen=True)
class ExperimentRecord:
    """Metadata for one local research experiment."""

    experiment_id: str
    created_at: str
    name: str
    strategy_name: str
    data_source: str
    symbols: list[str]
    start_date: str
    end_date: str
    assumptions: list[str]
    warnings: list[str]
    metrics: dict[str, float]


def build_experiment_record(
    *,
    name: str,
    strategy_name: str,
    data_source: str,
    symbols: list[str],
    start_date: str,
    end_date: str,
    assumptions: list[str],
    warnings: list[str],
    metrics: dict[str, float],
) -> ExperimentRecord:
    """Build a deterministic-id experiment record from run inputs and metrics."""
    payload: dict[str, Any] = {
        "name": name,
        "strategy_name": strategy_name,
        "data_source": data_source,
        "symbols": symbols,
        "start_date": start_date,
        "end_date": end_date,
        "metrics": metrics,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    return ExperimentRecord(
        experiment_id=digest,
        created_at=datetime.now().isoformat(timespec="seconds"),
        name=name,
        strategy_name=strategy_name,
        data_source=data_source,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        assumptions=assumptions,
        warnings=warnings,
        metrics=metrics,
    )


def save_experiment_record(
    record: ExperimentRecord,
    *,
    base_dir: Path | None = None,
) -> Path:
    """Save one experiment record as JSON."""
    output_dir = base_dir or EXTERNAL_DATA_DIR / "experiments"
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{record.experiment_id}.json"
    path.write_text(
        json.dumps(asdict(record), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path
