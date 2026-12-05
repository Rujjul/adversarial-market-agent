# Adversarial Market-Making Agent

A deterministic market-making simulator and risk-controlled quoting strategy. The live tournament
exchange protocol has not been provided, so this repository does **not** connect to a real exchange.

## Run the demo

Requires Python 3.12, [`uv`](https://docs.astral.sh/uv/), and GNU Make.

```powershell
make run
```

This runs a seeded 500-event simulation and prints the strategy, market activity, agent fills,
inventory, PnL, toxicity, markout, and final midpoint. On first run, `uv` creates the environment
from the pinned `uv.lock`.

## Dashboard

Open the [deployed Market Studio dashboard](https://adversarial-market-agent.vercel.app/) to see a
run snapshot, including:

- Best bid/ask and quoted spread
- Marked PnL, realized PnL, inventory, and closing midpoint
- Event, trade, fill, and volume counts
- Toxicity, VPIN, order-flow imbalance, trade-sign imbalance, and 1-second markout

The **Refresh** button reloads the snapshot and reports loading or request errors. Values are
formatted for readability; markout is the price move after fills. This is a simulation dashboard,
not a live trading terminal.

Run the dashboard locally with:

```powershell
make ui
```

It opens the local dashboard at `http://127.0.0.1:8000`; press `Ctrl+C` in the terminal to stop it.

## Architecture

```text
seeded market flow and simulator
  -> exchange adapter interface
  -> signal engine
  -> Avellaneda–Stoikov strategy and toxicity response ladder
  -> RiskManager (R1–R8 admission and cancellation controls)
  -> simulator orders
```

Every strategy order passes through the risk manager, which checks worst-case inventory including
resting orders, price and size, open-order and message-rate limits, drawdown, and market-data age.
The simulator is the only implemented exchange adapter. Market and strategy parameters are in
[`config/default.yaml`](config/default.yaml); adversarial regimes are in [`config/scenarios/`](config/scenarios/).

## Checks and benchmarks

```powershell
make test
make lint
make bench
```

`make bench` runs the configured 50-seed baseline and ablation sweeps separately from the demo. It
generates the [benchmark report](docs/benchmark_results.md), [per-seed CSV](reports/m4_benchmark.csv),
and [PnL-delta plot](reports/m4_pnl_delta.svg). For a clean container run:

```powershell
make docker-build
make docker-run
```
