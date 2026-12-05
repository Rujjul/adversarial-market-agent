from src.backtest.event_loop import run_demo
from src.config import load_config
from scripts.bench import _confidence_interval, _variant_config


def test_pnl_and_fill_metrics_are_consistent() -> None:
    config = load_config()
    _, _, metrics = run_demo(config, events=80)

    assert 0.0 <= metrics.fill_rate <= 1.0
    assert metrics.filled_order_count <= metrics.agent_order_submissions
    assert metrics.realized_pnl + metrics.unrealized_pnl == metrics.pnl
    assert metrics.spread_capture_pnl + metrics.non_spread_pnl == metrics.pnl
    assert metrics.min_inventory <= metrics.mean_inventory <= metrics.max_inventory
    assert metrics.max_drawdown >= 0.0


def test_wall_clock_measurement_does_not_change_deterministic_metrics() -> None:
    config = load_config()
    config["seed"] = 1007
    expected = run_demo(config, events=50)[2]
    samples: list[float] = []
    measured = run_demo(
        config,
        events=50,
        quote_latency_samples_ms=samples,
    )[2]

    assert expected == measured
    assert samples
    assert all(sample >= 0 for sample in samples)


def test_markout_ablation_changes_observation_not_strategy_pnl() -> None:
    config = load_config()
    config["seed"] = 1013
    expected = run_demo(config, events=80)[2]
    ablated_config = _variant_config(config, "no_markouts")
    ablated = run_demo(ablated_config, events=80)[2]

    assert ablated.pnl == expected.pnl
    assert all(value is None for value in ablated.markout_averages.values())


def test_confidence_interval_is_paired_sample_mean_interval() -> None:
    interval = _confidence_interval([1.0, 3.0], 1.96)

    assert interval is not None
    average, lower, upper = interval
    assert average == 2.0
    assert lower < average < upper
