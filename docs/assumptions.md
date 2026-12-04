# Assumptions

All values below are provisional and must be replaced with confirmed tournament specifications.

- Exchange API/protocol: unknown; implementation uses an adapter interface.
- Tick size: provisional `1.0`.
- Lot size: provisional `1`.
- Starting capital: provisional `100000`.
- Position limit: provisional `100`.
- Maximum order size: provisional `10`.
- Maximum open orders: provisional `20`.
- Fees/rebates: unknown; quote padding uses a provisional maker fee of zero per unit, and PnL accounting excludes fees.
- Counterparty IDs: assumed unavailable.
- Scoring: unknown; benchmark raw PnL and report additional risk metrics.
- Runtime and latency: no tournament requirement known.
- Language: Python 3.12.
- Market data freshness threshold: provisional `1.0` seconds.
- Avellaneda–Stoikov volatility, market-order intensity, horizon, and inventory risk aversion are provisional values in `config/default.yaml`.
- Simulator logical time advances by the configured event interval; all messages within an event share that timestamp.

