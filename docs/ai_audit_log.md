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

