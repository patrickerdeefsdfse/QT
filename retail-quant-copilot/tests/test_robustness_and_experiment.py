import json

from src.backtesting.engine import run_backtest
from src.backtesting.robustness import friction_rows_to_frame, run_friction_stress
from src.research.experiment import build_experiment_record, save_experiment_record
from src.strategy.parser import parse_strategy_text


def test_friction_stress_runs_multiple_slippage_scenarios():
    strategy = parse_strategy_text("5日均线上穿20日均线的均线趋势策略").strategy

    result = run_friction_stress(
        strategy,
        lambda scenario_strategy: run_backtest(
            scenario_strategy,
            start_date="2023-04-01",
            end_date="2024-12-31",
        ),
        slippage_rates=[0.0, 0.001],
    )
    frame = friction_rows_to_frame(result.rows)

    assert len(result.rows) == 2
    assert {"scenario_name", "slippage_rate", "total_return", "sharpe_ratio"}.issubset(
        frame.columns
    )
    assert result.rows[1].total_friction > result.rows[0].total_friction
    assert any("滑点压力" in warning for warning in result.warnings)


def test_experiment_record_is_saved_as_json(tmp_path):
    record = build_experiment_record(
        name="unit_test",
        strategy_name="均线趋势策略",
        data_source="demo",
        symbols=["AAA"],
        start_date="2024-01-01",
        end_date="2024-02-01",
        assumptions=["demo"],
        warnings=["warning"],
        metrics={"total_return": 0.1, "sharpe_ratio": 1.0},
    )

    path = save_experiment_record(record, base_dir=tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))

    assert data["experiment_id"] == record.experiment_id
    assert data["metrics"]["total_return"] == 0.1
