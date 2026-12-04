# Adversarial Market-Making Agent

## Requirements

- Python 3.12
- GNU Make
- `uv`
- Docker for the container build

## Run

```powershell
make run
```

## Development

```powershell
make test
make lint
make bench
```

Open the simulator dashboard:

```powershell
make ui
```

For the container:

```powershell
make docker-build
make docker-run
```

Deploy the dashboard to Vercel:

```powershell
vercel
vercel --prod
```

Production is linked to the GitHub `main` branch. Pushing to `main` triggers a production deployment; pull requests trigger previews.

The implementation uses a seeded deterministic simulator behind an exchange adapter interface. The strategy can issue orders only through the independent risk layer.

The configured demo runs an Avellaneda–Stoikov quoter against seeded noise flow, applies the R1–R7 risk manager, and reports market activity, agent fills, inventory, PnL, toxicity signals, and markouts. Select a deterministic adversarial scenario with `run_demo(..., scenario_name="informed_flow")`; scenario definitions live in `config/scenarios/`. Set `strategy.model` to `fixed_spread` in `config/default.yaml` to run the M1 comparison baseline.

