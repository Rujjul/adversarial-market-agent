"""M1 benchmark entry point."""

from src.backtest.event_loop import run_demo
from src.config import load_config


def main() -> None:
    config = load_config()
    results = [run_demo({**config, "seed": seed})[2] for seed in range(5)]
    print(
        "M1 benchmark "
        + " ".join(
            f"seed={result.seed}:fills={result.agent_fills}:"
            f"inventory={result.inventory}:pnl={result.pnl:.2f}"
            for result in results
        )
    )


if __name__ == "__main__":
    main()

