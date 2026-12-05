# Problem 3 — Adversarial Market-Making Agent

**Name:** Rujjul Saha

**College roll number:** 23BAI10197

**Repository:** https://github.com/Rujjul/adversarial-market-agent

**Frozen commit SHA:** `1cb4ec1d011b3a980e8753d70d46b8e55a1f34f2`

## 1. Problem

Provide two-sided liquidity while controlling inventory and limiting losses from informed or
manipulative flow. The tournament protocol is not yet available, so results below describe the
deterministic simulator, not live-exchange performance.

## 2. Approach

The agent estimates fair value from microprice when enabled, quotes with an Avellaneda–Stoikov
reservation price and spread, and adjusts quotes using toxicity signals and a response ladder.
Seeded noise, informed, momentum, spoofing, quote-stuffing, shock, and mixed regimes test behavior.
All strategy orders pass through a separate risk manager. Safety and reproducibility take priority
over optimizing simulator PnL.

## 3. UI

The CLI prints run metrics; the simulator dashboard is at
https://adversarial-market-agent.vercel.app/. The [benchmark report](docs/benchmark_results.md)
includes the PnL-delta plot and detailed tables.

## 4. Architecture

Seeded market flow and the simulator feed an `ExchangeAdapter` interface, then the signal engine,
strategy, risk manager, and simulator order submission. The simulator is the only implemented
adapter; live integration awaits the tournament specification. The price-time-priority book uses
tick-aligned prices. Signal windows use deques; simulation and rate limiting use a logical clock.

For risk aversion \(\gamma\), volatility \(\sigma\), remaining horizon \(\tau\), inventory \(q\),
fair value \(m\), and market-order intensity \(\kappa\), the strategy uses
\(r=m-q\gamma\sigma^2\tau\), with full spread
\(\gamma\sigma^2\tau+(2/\gamma)\ln(1+\gamma/\kappa)\), subject to configured minimum spread and
fees. Quotes round outward to ticks; microprice and the response ladder can adjust fair value,
spread, size, and skew.

## 5. Invariants

R1–R8 cover worst-case inventory including resting orders; positive, non-crossing prices; order
size and open-order caps; message rate; drawdown cancellation and quote blocking; stale-data
blocking; and same-seed/config determinism. Hypothesis tests exercise 10,000 event steps. Unit and
adversarial tests cover matching, partial fills, risk checks, signals, markout timing, and configured
regimes. This validates the simulator only; live exchange invariants remain unverified.

## 6. Benchmarks

The reproducible sweep uses 50 seeds (1000–1049), 80 events per run, seven regimes, three baselines,
and five informed-flow ablations. In informed flow, mean PnL (95% CI) was fixed-spread **15.31
[9.24, 21.38]**, plain AS **−1.10 [−14.33, 12.13]**, and full agent **6.60 [1.95, 11.25]**.
The paired full-agent delta over plain AS was **7.70 [−6.21, 21.61]**, which does not establish
superiority. In mixed flow, full-agent mean PnL was **−43.85 [−60.49, −27.21]**. In informed flow,
the full agent's volume-weighted 1-second markout was **1.490**; its ablation results and other
metrics are in the report.

Across full-agent runs, tick-to-quote latency was p50/p95/p99 **0.1968/0.4070/0.6115 ms** and
median throughput **4062.9 events/s**. The report also includes Sharpe (unannualized), drawdown,
fill rate, spread capture, PnL decomposition, inventory, baselines, and ablations. Markout removal
does not change PnL because it is measurement-only. Runs used Python 3.12.12 on Windows 11,
AMD64, 16 logical CPUs; configuration and per-seed results are recorded in
[benchmark_results.md](docs/benchmark_results.md) and `reports/m4_benchmark.csv`.

## 7. Trade-offs

The Python event loop and repeated book snapshots are the measured hot spots. At 10× message
volume, latency and allocation cost may exceed the current sample's budget; measure first, then
consider incremental O(1) book/signal updates and batching. No optimization or live-scale claim is
made without tournament workload data.

## 8. AI audit

AI assistance was reviewed with unit, property, reproducibility, lint, type, and Docker checks.
One generated adversary price used a half-tick midpoint when one book side was empty; the simulator
rejected it. Buy/sell prices were corrected to round outward to valid ticks, and the mixed-flow test
covers the path. Further mistakes and fixes are recorded in [the audit log](docs/ai_audit_log.md).
