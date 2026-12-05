# AI Audit Log

Record AI-assisted changes, generated bugs, validation performed, and fixes applied.

## Scaffold setup

- AI assistance used: repository scaffold and build configuration.
- Verified: Python 3.12 environment, locked dependencies, `make run`, `make test`, `make lint`, `make bench`, and Docker build.

## M1 implementation

- AI assistance used: limit-order book, seeded noise trader, M1 accounting demo, and local dashboard.
- Review note: no exchange or risk-layer implementation is claimed beyond the M1 scaffold.
- Real bug and fix: the first buy-side matching implementation selected the highest ask because it reused sell-side sort semantics. It was corrected to select the lowest ask, with a unit test covering that price-time selection. The seeded dashboard was rechecked and reported a strict two-sided book.
- M1 completion: connected fixed-spread baseline orders through a basic configured risk gate, accounted only agent fills, reported inventory and PnL, and added deterministic integration and FIFO tests.

## M2 implementation

- Implemented the R1-R7 risk manager with worst-case resting-order exposure, price/size/open-order validation, message-rate admission with reserved cancellation capacity, drawdown kill/cancel, and market-data freshness checks.
- Added the config-driven Avellaneda–Stoikov reservation price, spread floor including configured fees, and inventory-scaled sizes. The fixed-spread M1 baseline remains selectable.
- Converted simulator time to a logical event clock. Hypothesis tests generate 10,000 event steps and check risk invariants after every step.
- Validation: focused AS/risk tests, full pytest, Ruff, mypy, Docker, demo, and configured-seed smoke run.

## M3 implementation

- Added causal microprice, OFI, rolling trade-sign imbalance, volume-bucket VPIN, EWMA volatility, and volume-weighted post-fill markouts. The known-path test confirms a fill is not marked against its fill-event midpoint.
- Added the configurable toxicity response ladder and seeded informed, momentum-ignition, spoofing, and quote-stuffing agents, plus configured regime shocks and mixed-flow scenarios. All agent orders remain routed through `RiskManager`.
- A generated aggressive order initially used a half-tick midpoint when one side of the book was empty. The simulator rejected it; aggressive buy/sell prices are now rounded outward to valid ticks, with the mixed-flow scenario test covering that path.
- Paired 80-event runs on seeds 1000–1049 showed a mean PnL improvement of 7.70 for the response ladder over plain AS in informed flow (31/50 wins). This comparison is also an adversarial regression test; it is not a substitute for the broader M4 benchmark suite.
- Validation: 40 pytest tests passed; Ruff, mypy, the 500-event demo, smoke benchmark, and Docker build/run all passed.

## M4 benchmarks and robustness

- `make bench` now sweeps 50 paired seeds (1000–1049) over seven configured regimes and three baselines, plus five informed-flow ablations. It writes deterministic per-seed metrics, a Markdown summary with mean and paired 95% confidence intervals, and an SVG PnL-delta plot.
- Reported PnL, unannualized event Sharpe, max drawdown, fill rate, spread-capture/residual PnL, realized/unrealized PnL, inventory distribution, markouts, and risk-message occupancy. The benchmark separately measures tick-to-quote wall latency, throughput, hardware/runtime, and a cProfile sample; timing is not included in deterministic simulation metrics.
- The informed-flow full-agent delta is +7.70 on average, but the paired 95% CI [-6.21, 21.61] crosses zero. The data does not establish superiority over plain AS. Fixed-spread has higher mean PnL than AS in these simulator runs; no performance claim beyond these reproducible results is made.
- Profile sample: quote-cycle work is dominated by simulator snapshots/book-size reads and signal updates. Measured full-agent throughput and quote latency did not justify adding optimization complexity.
- Validation: 1300 benchmark runs completed; full pytest, Ruff, mypy, demo, and Docker validation passed.

## M6 submission preparation

- Replaced the submission placeholder with all eight required sections; it states the simulator-only scope and unresolved live protocol. The user's name, roll number, and freeze SHA are recorded.
- Reworked the README around the one-command run and architecture flow. The audit log retains concrete generated mistakes and their fixes from M1 and M3.
- Validation: 44 pytest tests, Ruff, and mypy passed. A no-cache Docker build with the pinned base image and locked runtime dependencies, followed by the 500-event demo, completed in 60.9 seconds.
- Installed GNU Make 4.4.1 from the versioned Windows package to validate the required entrypoints. In a fresh local clone, `make run` passed in 4.9 seconds and a no-cache Docker build/run completed in 60.4 seconds. `make test` passed all 44 tests and `make lint` passed Ruff and mypy.
- Freeze candidate `1cb4ec1d011b3a980e8753d70d46b8e55a1f34f2` was created at 2026-12-05 16:57:47 IST, over 24 hours before the confirmed 2026-12-06 17:00 IST deadline. Coordinator handoff remains pending; no contact or issue was provided.

