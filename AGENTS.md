# AGENTS.md

## Repository purpose

This repository implements Problem 3: an adversarial market-making agent. Correctness, hard risk invariants, reproducibility, and the pinned one-command submission are mandatory. Performance work is secondary to safety and a working demo.

## Hard restrictions

- Keep every produced order behind the risk layer. Strategy code must never write directly to an exchange or bypass validation.
- Do not weaken or remove R1-R8 in `PLAN.md`. Every quote and resting-order state must satisfy the limits after every event.
- Use configuration for all tuneable limits and strategy parameters. Do not hardcode limits, fees, tick/lot sizes, seeds, or benchmark assumptions.
- Every random source must use a seeded RNG. Use a logical simulator clock; wall-clock timing must not affect reproducibility.
- Preserve determinism. Same seed and configuration must produce byte-identical output.
- Use no look-ahead in markout or performance calculations.
- Do not tune parameters to a single seed or one scenario. Report robust behavior on seeds 1000+ and unseen regimes.
- Do not add network-dependent or unpinned dependencies.
- Do not commit secrets or tournament credentials.

## Required implementation structure

- Target Python 3.12 and NumPy.
- Define an exchange adapter interface; the simulator is the initial implementation. Keep real-exchange integration behind that interface.
- Maintain the architecture: market data/simulator -> exchange adapter -> signal engine -> strategy -> risk layer -> orders.
- Keep implementation areas aligned with `PLAN.md`: `src/exchange`, `src/signals`, `src/strategy`, `src/risk`, `src/adversaries`, `src/backtest`, and `src/main.py`.
- Put tunables in `config/default.yaml` and adversary/regime definitions in `config/scenarios/`.
- Record unresolved tournament assumptions in `docs/assumptions.md` and update config defaults when answers become available.

## Risk invariants

Implement and test R1-R8 exactly:

1. Inventory exposure, including every resting order on both sides, remains within the position limit.
2. Bids are strictly below asks; no self-crossing, negative prices, or zero prices.
3. Order size does not exceed max order size.
4. Open orders do not exceed max open orders.
5. Message count does not exceed the configured per-window rate.
6. Crossing the drawdown threshold triggers cancellation of all orders and blocks new quotes.
7. Stale market data above the configured age prevents quoting.
8. Repeated runs with the same seed and config are byte-identical.

For R1, clamp against `inventory + resting buys` and `inventory - resting sells`, not just current net inventory.

## Validation and testing

- Use pytest, Hypothesis, and pytest-benchmark.
- Add unit tests for matching, signals, AS calculations, config loading, and accounting.
- Add Hypothesis invariant tests that generate random event sequences and assert R1-R8 after every step.
- Cover empty/one-sided books, partial fills, cancel/fill races, tick boundaries, disconnect/reconnect, zero-volume, and zero-spread cases.
- Add adversarial tests for noise, informed flow, momentum ignition, spoofing, quote stuffing, regime shocks, and mixed flow.
- Test markout with a known price path to prove no look-ahead.
- Run reproducibility checks twice with the same seed and with `make run` in a clean container.

## Reproducible submission

- Required entry points: `make run`, `make test`, `make bench`, and `make lint`.
- `make run` must build and run the full sample demo and benchmark from a clean environment in under 3 minutes.
- Keep `make bench` separate from the fast sample run.
- Pin exact Python package versions, lock dependencies with a hash-based or equivalent lock, and pin the Docker base image by digest.
- Start benchmark and documentation work early; do not leave evidence generation until the final day.

## Documentation and audit

- Keep `README.md` focused on architecture and the one-command run.
- Keep `SUBMISSION.md` at 800 words or fewer and use the outline in `PLAN.md`.
- Maintain `docs/ai_audit_log.md` continuously and include at least one real AI mistake and fix.
- Report PnL, Sharpe, drawdown, fill rate, spread capture, inventory distribution, average markout, PnL decomposition, latency percentiles, throughput, baselines, ablations, 50+ seeds, and the hardware/configuration used.
- Do not include claims or benchmark results that the repository cannot reproduce.

## Change discipline

- Prioritize: risk and invariant tests, reproducible pinned run, AS quote engine, markout/response ladder, adversaries/ablations, then optimization/extras.
- Optimize only measured hot spots. Prefer simple incremental O(1) updates before NumPy, Numba, or Rust rewrites.
- Before changing repository structure or exchange behavior, inspect `PLAN.md` and this file.
- Run the smallest relevant tests after a change, then `make lint` or `make test` where practical.
- Preserve existing behavior unless the plan or a live tournament assumption explicitly requires a change.
