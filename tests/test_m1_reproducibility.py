from src.backtest.event_loop import run_demo


def test_repeated_demo_seed_is_identical() -> None:
    first = run_demo(seed=1234, tick_size=1.0, events=100)[2]
    second = run_demo(seed=1234, tick_size=1.0, events=100)[2]

    assert first == second


def test_demo_has_two_sided_seeded_book() -> None:
    simulator, _, _ = run_demo(seed=7, tick_size=1.0, events=20)
    snapshot = simulator.snapshot()

    assert snapshot.best_bid is not None
    assert snapshot.best_ask is not None
    assert snapshot.best_bid < snapshot.best_ask
