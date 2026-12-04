"""Deterministic simulator demo entry point."""

from src.backtest.event_loop import run_demo
from src.config import load_config


def main() -> None:
    config = load_config()
    _, _, metrics = run_demo(config)
    print(
        f"Simulator strategy={metrics.strategy} seed={metrics.seed} "
        f"scenario={metrics.scenario} "
        f"events={metrics.events} "
        f"trades={metrics.trades} market_volume={metrics.volume} "
        f"agent_fills={metrics.agent_fills} agent_volume={metrics.agent_volume} "
        f"inventory={metrics.inventory} pnl={metrics.pnl:.2f} "
        f"toxicity={metrics.toxicity:.3f} "
        f"markout_1s={metrics.markout_averages['1s']} "
        f"final_mid={metrics.final_mid:.2f}"
    )


if __name__ == "__main__":
    main()

