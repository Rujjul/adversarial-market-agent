# Adversarial Market-Making Agent

## Run

Requires Python 3.12, `uv`, and GNU Make. Run the deterministic 500-event demo:

```powershell
make run
```

The demo loads `config/default.yaml`, runs seeded market flow, and prints trades, fills, inventory,
PnL, toxicity, markout, and final midpoint. Run the full benchmark separately with `make bench`.

## Architecture

```text
market data and seeded simulator
  -> exchange adapter interface
  -> signal engine
  -> Avellaneda–Stoikov strategy and toxicity response ladder
  -> RiskManager (R1–R8 admission and cancellation controls)
  -> simulator orders
```

The simulator is the only implemented exchange adapter. The live tournament adapter is blocked
until its protocol is supplied. Every strategy order goes through the risk manager, which checks
worst-case inventory including resting orders, price/size/order-count limits, message rate, drawdown,
and market-data age. Market and strategy parameters are in `config/default.yaml`; adversarial
regimes are in `config/scenarios/`.

## Validation and UI

Use `make test` and `make lint` for focused project validation. `make bench` runs the configured
50-seed baseline and ablation sweeps and generates the [benchmark report](docs/benchmark_results.md),
CSV, and PnL-delta plot. The simulator dashboard is available at
https://adversarial-market-agent.vercel.app/.
