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

Open the M1 dashboard:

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

The M1 demo runs a fixed-spread quoter against seeded noise flow and reports market activity, agent fills, inventory, realized PnL, and marked PnL. Its basic risk gate caps order size and worst-case inventory exposure; the full R1-R8 risk controls are the next milestone.

