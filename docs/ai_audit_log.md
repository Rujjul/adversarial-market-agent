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

