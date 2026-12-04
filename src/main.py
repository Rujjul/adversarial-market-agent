"""M1 deterministic demo entry point."""

from src.backtest.event_loop import run_demo
from src.config import load_config


def main() -> None:
    config = load_config()
    seed = int(config["seed"])
    tick_size = float(config["market"]["tick_size"])
    _, _, metrics = run_demo(seed, tick_size, 500)
    print(
        f"M1 seed={metrics.seed} events={metrics.events} "
        f"trades={metrics.trades} volume={metrics.volume} "
        f"final_mid={metrics.final_mid:.2f}"
    )


if __name__ == "__main__":
    main()

