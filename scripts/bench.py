"""Configured strategy smoke benchmark entry point."""

from src.backtest.event_loop import run_demo
from src.config import load_config


def main() -> None:
    config = load_config()
    benchmark = config["benchmark"]
    seed_start = int(benchmark["seed_start"])
    seed_count = int(benchmark["seed_count"])
    results = [
        run_demo({**config, "seed": seed})[2]
        for seed in range(seed_start, seed_start + seed_count)
    ]
    print(
        f"Configured strategy benchmark model={config['strategy']['model']} "
        + " ".join(
            f"seed={result.seed}:fills={result.agent_fills}:"
            f"inventory={result.inventory}:pnl={result.pnl:.2f}"
            for result in results
        )
    )


if __name__ == "__main__":
    main()

