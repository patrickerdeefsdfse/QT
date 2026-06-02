from src.strategy.examples import STRATEGY_EXAMPLES, strategy_examples_as_rows


def test_strategy_examples_are_user_facing():
    rows = strategy_examples_as_rows()

    assert len(STRATEGY_EXAMPLES) >= 4
    assert rows
    assert all(row["可直接复制的问题"] for row in rows)
    assert any("麦格米特" in row["可直接复制的问题"] for row in rows)
