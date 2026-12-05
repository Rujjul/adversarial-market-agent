# PLAN.md — Problem 3: Adversarial Market-Making Agent

**Goal:** Build a market-making agent that quotes profitably, survives adverse selection and toxic flow, and never violates its risk limits. Ship a reproducible repo that satisfies the Yubi submission rules and qualifies for the live tournament.

**Thesis (the pitch for the defense):**
> A market maker whose quotes are driven by a real-time toxicity estimate, wrapped in a hard risk layer that the strategy cannot bypass, and proven by invariant tests and ablations across many seeds.

---

## 1. Constraints from the brief

| Rule | What it means for us |
|---|---|
| Hard cutoff Sunday 5:00 PM IST | Feature freeze at least 3 hours earlier. No pushes after submission. |
| One command, under 3 minutes | `make run` builds and runs the full demo and benchmark on sample data. |
| Strict dependency pinning | Exact versions, lockfile, pinned Docker base image. |
| Invariant tests | Property-based tests proving risk limits hold. |
| No hardcoding or overfitting | Multi-seed, out-of-sample regimes, all parameters in config. |
| SUBMISSION.md max 800 words | Write it early, trim at the end. Includes the AI audit log. |
| Score weights | Correctness and invariants 35%, engineering rigor 25%, performance 20%, defense 20%. |

---

## 2. Open questions (resolve first)

Ask the campus coordinator on day 1. Until answered, code against an adapter interface.

- [ ] Is there an official exchange API or protocol (REST, WebSocket, FIX-like, Python class)?
- [ ] Tick size, lot size, fees or rebates, starting capital?
- [ ] Position limit and max order size?
- [ ] Do orders carry counterparty IDs?
- [ ] Is scoring raw PnL, risk-adjusted PnL, or something else?
- [ ] Does the tournament run in real time with a latency budget?
- [ ] Allowed language and runtime for the submitted agent?

Record the answers in the `docs/assumptions.md` file and update the config defaults.

---

## 3. Tech stack

- **Language:** Python 3.12 (fastest to build). Use NumPy for vector math. Profile later and move only proven hot spots to Numba or Rust.
- **Testing:** pytest, Hypothesis (property-based), pytest-benchmark.
- **Packaging:** `pyproject.toml` with a lockfile (uv or pip-tools with hashes).
- **Container:** Dockerfile on a pinned image digest, e.g. `python:3.12.x-slim@sha256:...`.
- **Task runner:** Makefile (`make run`, `make test`, `make bench`, `make lint`).
- **Lint and types:** ruff, mypy.

---

## 4. Repository layout

```
yubi-challenge-<name>/
├── README.md            # architecture flow + the one run command
├── SUBMISSION.md        # 800-word write-up, 8 sections
├── PLAN.md              # this file
├── Dockerfile
├── Makefile
├── pyproject.toml
├── uv.lock              # or requirements.lock with hashes
├── config/
│   ├── default.yaml     # all tunable parameters
│   └── scenarios/       # adversary and regime definitions
├── docs/
│   ├── assumptions.md
│   └── ai_audit_log.md  # running log, feeds SUBMISSION.md section 8
├── src/
│   ├── exchange/        # adapter interface, simulated LOB, matching engine
│   ├── signals/         # microprice, OFI, trade-sign imbalance, VPIN, volatility, markout
│   ├── strategy/        # reservation price, spread model, response ladder
│   ├── risk/            # limits, kill switch, rate limiter, order validator
│   ├── adversaries/     # informed, momentum ignitor, spoofer, quote stuffer, noise
│   ├── backtest/        # event loop, PnL attribution, metrics, seed sweeps
│   └── main.py
├── tests/
│   ├── unit/
│   ├── invariants/      # Hypothesis property tests
│   ├── edge_cases/
│   └── adversarial/     # agent vs each adversary
└── scripts/             # benchmark and plotting entry points
```

---

## 5. Architecture

```
Market data / Simulator
        │
        ▼
  Exchange Adapter  ◄───────────────┐
        │                           │
        ▼                           │
 Signal Engine (fair value,         │
 OFI, toxicity, vol, markout)       │
        │                           │
        ▼                           │
 Strategy (quotes: price, size)     │
        │                           │
        ▼                           │
 RISK LAYER (validates, clamps,     │
 can veto or kill)  ────────────────┘
        │
        ▼
   Orders to exchange
```

**Key design rule:** the strategy has no direct path to the exchange. Every order goes through the risk layer, which can clamp, reject, or kill. This is what makes the invariants provable.

**Determinism:** every random source takes a seeded RNG. The simulator uses a logical clock, not wall time, so the same seed gives identical results.

---

## 6. Strategy design

### 6.1 Fair value
- Microprice: `(bid·ask_size + ask·bid_size) / (bid_size + ask_size)`
- Short-horizon smoothing with EWMA (upgrade to a Kalman filter if time permits)

### 6.2 Quoting (Avellaneda-Stoikov style)
- Reservation price: `r = fair − q · γ · σ² · (T − t)`, with `q` the signed inventory
- Base half-spread from the AS formula, floored at a minimum of 1 tick plus fees
- Quote sizes scaled down as inventory approaches limits

### 6.3 Toxicity and adverse selection
| Signal | Purpose |
|---|---|
| Order flow imbalance | Direction of pressure at the top of book |
| Trade-sign imbalance (rolling) | Aggressor skew |
| VPIN-style volume-bucket imbalance | Overall toxicity score in [0, 1] |
| Post-fill markout (1s / 5s / 30s) | Direct measure of being picked off |
| Counterparty score (if IDs exist) | Quote worse to consistently informed participants |

**Response ladder** (thresholds in config):
1. Widen spread
2. Reduce size
3. Skew away from the aggressive side
4. Pull quotes and enter a cooldown, then re-enter gradually

**Anti-spoof handling:** weight depth by its age and cancel rate, so fleeting large orders get discounted in the imbalance signal.

### 6.4 Tuning rules
- Tune on seeds 0–99, report on seeds 1000+ and on unseen regimes.
- No parameter is tuned to a single seed. Prefer robust, wide-optimum settings.

---

## 7. Risk layer (non-negotiable invariants)

| ID | Invariant |
|---|---|
| R1 | `abs(inventory)` never exceeds the position limit, including worst case of all resting orders filling |
| R2 | Bid is strictly below ask; no self-crossing; no negative or zero prices |
| R3 | Order size never exceeds max order size |
| R4 | Open orders never exceed max open orders |
| R5 | Message rate never exceeds the cap per window |
| R6 | Drawdown beyond the threshold triggers the kill switch, which cancels all and blocks new quotes |
| R7 | Stale market data (age above threshold) means no quoting |
| R8 | Same seed and config give byte-identical output |

Design note for R1: compute exposure as `inventory + sum(resting buy sizes)` and `inventory − sum(resting sell sizes)`, and clamp against both sides.

---

## 8. Adversarial scenarios

| Scenario | Behavior | Expected agent response |
|---|---|---|
| Noise traders (baseline) | Random uninformed flow | Earns spread, low toxicity |
| Informed trader | Trades before a known jump | Markouts turn negative, spreads widen, losses bounded |
| Momentum ignition | Pushes price to trigger skew, then reverses | Skew is capped, no runaway inventory |
| Spoofer | Large fake depth, cancels | Imbalance signal discounts it |
| Quote stuffer | Message flood | Rate limiter holds, latency stays bounded |
| Regime shocks | Vol spike, liquidity drought, flash crash | Kill switch or ladder activates, limits hold |
| Mixed | Combination of the above | Positive risk-adjusted PnL where feasible |

---

## 9. Testing plan

**Unit:** matching engine correctness (price-time priority, partial fills, cancels), each signal on hand-computed inputs, AS formula, config loading.

**Invariant (Hypothesis):** generate random event sequences, assert R1–R8 hold after every step.

**Edge cases:** empty book, one-sided book, zero volume, huge price gap, disconnect and reconnect, partial fills, cancel/fill race, tick-size boundaries, zero-spread market.

**Adversarial:** agent vs each adversary, assert bounded loss and invariants intact.

**Reproducibility:** run twice with the same seed, assert identical output. Run `make run` in a clean Docker build.

---

## 10. Benchmarks and evidence

Report in `SUBMISSION.md` section 6 (and generate via `make bench`):

- PnL, Sharpe, max drawdown, fill rate, spread capture, inventory distribution
- **Average markout per fill** (the adverse selection metric)
- PnL decomposition: spread capture, adverse selection loss, inventory PnL
- Tick-to-quote latency p50 / p95 / p99, and throughput (events per second)
- **Baselines:** fixed-spread quoter, plain AS, full agent
- **Ablation table:** full agent vs. removing each component (toxicity, markout, microprice, ladder, skew)
- **Seed sweep:** 50+ seeds with mean and 95% confidence intervals
- All simulator parameters and hardware stated

---

## 11. Milestones

Mark each as done when its exit criteria are met.

### M0 — Setup and clarification
- [ ] Questions in section 2 sent to the coordinator
- [ ] Repo created with the required layout, Makefile, Dockerfile, pinned lockfile
- [ ] CI-style `make test` and `make lint` running (even on empty tests)
- [ ] `docs/ai_audit_log.md` started

**Exit:** clean Docker build works from day one. Keep it working.

### M1 — Simulator and baseline
- [x] Limit order book with price-time priority
- [x] Adapter interface, with the simulator as the first implementation
- [x] Noise-trader flow generator, seeded
- [x] Fixed-spread baseline quoter plus PnL accounting
- [x] Unit tests for matching and accounting

**Exit:** baseline runs end to end and is deterministic.

### M2 — Risk layer and AS quoting
- [x] Full risk layer (R1–R7)
- [x] AS reservation price and spread
- [x] Hypothesis invariant tests passing
- [x] Config-driven parameters

**Exit:** invariants hold under 10k+ random event sequences.

### M3 — Toxicity and adversaries
- [x] Microprice, OFI, trade-sign imbalance, VPIN, volatility
- [x] Markout tracker (no look-ahead, test it)
- [x] Response ladder
- [x] Four adversary agents plus regime shocks
- [x] Adversarial tests

**Exit:** [ ] The paired mean was higher in one 50-seed informed-flow sweep, but its 95% CI crosses zero; superiority over plain AS is not established yet. See `docs/benchmark_results.md`.

### M4 — Benchmarks and robustness
- [x] Seed sweeps, confidence intervals
- [x] Ablation table
- [x] Latency profiling; no optimization was justified by the measured sample
- [x] Out-of-sample regimes

**Exit:** [x] results table and plot are reproducible by `make bench`.

### M5 — Integration with the tournament exchange
- [ ] Implement the real adapter once the API is known (blocked: protocol/spec not provided)
- [ ] Dry-run against the provided environment or opponents
- [ ] Handle reconnects, rate limits, and message formats

**Exit:** agent trades live in the provided environment without limit violations.

### M6 — Documentation and freeze
- [x] README with architecture flow and the one run command
- [x] SUBMISSION.md at 800 words or fewer, all 8 sections (573 words; identity and freeze SHA recorded)
- [x] AI audit log with at least one real, documented AI mistake
- [x] Clean-machine test: fresh clone, `make run`, under 3 minutes (fresh-clone `make run`: 4.9 seconds; clean Docker build/run from that clone: 60.4 seconds)
- [x] Feature freeze at least 3 hours before the deadline (freeze commit `1cb4ec1d011b3a980e8753d70d46b8e55a1f34f2`, 2026-12-05 16:57:47 IST; deadline 2026-12-06 17:00 IST)
- [ ] Final SHA recorded and sent to the coordinator

Deadline confirmed: 2026-12-06 17:00 IST. The freeze SHA is recorded in `SUBMISSION.md`; coordinator handoff remains pending because no coordinator contact or repository issue was supplied. The tournament protocol is still unavailable; no live-adapter behavior is claimed.

---

## 12. Submission checklist (final day)

- [x] Full name and college roll number
- [x] Problem 3 – Adversarial Market-Making Agent
- [x] Public GitHub URL (or reviewer access granted)
- [x] Frozen commit SHA, at or before 2026-12-06 17:00 IST
- [ ] `git log` verified: no commits after the cutoff
- [x] `make run` verified from a fresh clone; clean Docker build/run also passed
- [x] Dependencies pinned, no network-dependent unpinned Python installs
- [ ] No hardcoded or lookup-table logic
- [x] SUBMISSION.md word count checked (573 words)

---

## 13. SUBMISSION.md outline (800 words)

| Section | Budget | Content |
|---|---|---|
| Header | n/a | Problem, name, roll, repo, SHA |
| 1. Problem | 60 | Market making under adverse selection |
| 2. Approach | 100 | User flow, key trade-offs |
| 3. UI | 20 | CLI output and plots, or "n/a" |
| 4. Architecture | 180 | AS formulation, toxicity signals, data structures |
| 5. Invariants | 140 | R1–R8, edge cases, adversaries |
| 6. Benchmarks | 140 | Tables, ablation, parameters |
| 7. Trade-offs | 100 | Limits at 10x scale and the fix |
| 8. AI audit | 60 | Tools used plus one concrete bug and its fix |

---

## 14. Defense prep (20% of the score)

Prepare crisp answers to:
- Why this spread model, and what changes if volatility doubles?
- How do you tell toxic flow from a legitimate large trade?
- What happens if the position limit, fees, or tick size change live? (All are config.)
- What breaks at 10x message volume? (Likely the Python event loop and the signal updates. Remedy: incremental O(1) signal updates, batching, Numba or Rust for the hot path, sharded books.)
- Why can the strategy never exceed its limits? (Risk layer is the only exit path, plus invariant tests.)
- Show the ablation: which component earned the most?

---

## 15. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Exchange API unknown until late | Adapter interface and early clarification |
| Overfitting to the simulator | Multi-seed sweeps, unseen regimes, wide-optimum parameters |
| Docker build fails on evaluator | Pin everything, test on a clean machine repeatedly |
| Over-engineering the signals | Get the baseline and risk layer working first |
| Look-ahead bias in markouts | Dedicated test with a known price path |
| Run exceeds 3 minutes | Separate a fast sample mode (`make run`) from the full sweep (`make bench`) |
| AI-generated bugs | Review every generated block, log mistakes, verify with property tests |
| Running out of time | Priority order: safe and correct, then toxicity, then polish |

---

## 16. Priority order if time runs short

1. Risk layer with invariant tests (35% of the score)
2. Reproducible one-command run and pinned build (instant failure otherwise)
3. AS quoting with microprice
4. Markout-based toxicity and the response ladder
5. Adversary suite and ablation table
6. Latency optimization and extras (Kalman filter, counterparty profiling)
