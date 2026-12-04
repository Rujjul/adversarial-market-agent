"""M1 benchmark entry point."""

from src.backtest.event_loop import run_demo
from src.config import load_config


def main() -> None:
    config = load_config()
    tick_size = float(config["market"]["tick_size"])
    results = [run_demo(seed, tick_size, 500)[2] for seed in range(5)]
    print(
        "M1 benchmark "
        + " ".join(
            f"seed={result.seed}:trades={result.trades}:volume={result.volume}"
            for result in results
        )
    )


if __name__ == "__main__":
    main()

