# Baseline: the Python desk's hot path (P2-BASE-01)

Measured 30 December 2026 on `main` at `ae3e49b4`, before any 2.0 code.

- Machine: x86-64 Linux, Intel Xeon E5-2697 v2, 48 threads.
- Python 3.12.16, the desk's locked environment.
- The machine was heavily loaded (load average about 180 to 200). Treat the
  figures as the slow side and repeat on an idle machine before using any of
  them as a target.

Run from the repository root:

```bash
uv run python scripts/bench_latency.py --dataset tests/fixtures/replay/soak-3d
uv run python scripts/bench_latency.py --dataset tests/fixtures/replay/flow
```

## Results, in microseconds

| Stage | Dataset | Samples | p50 | p99 | p99.9 |
|---|---|---|---|---|---|
| L1 ingest: line parsed, published on the bus, handler entered | soak-3d | 4320 | 209 | 331 | 1732 |
| L1 ingest | flow | 2340 | 222 | 319 | 801 |
| L2 decide: every per-tick strategy on one tick | soak-3d | 4320 | 106 | 217 | 452 |
| L2 decide | flow | 2340 | 56 | 135 | 233 |
| L3 risk: one buy through all 19 risk steps | soak-3d | 1000 | 1048 | 4102 | 6949 |
| L3 risk | flow | 1000 | 1092 | 2349 | 8132 |

A second soak-3d run gave p50 of 211, 99 and 1010 for L1, L2 and L3. The p99
figures moved much more between runs (L3 from 1682 to 4102), so compare medians
until the machine is idle.

## What it shows

- **Deciding slows down as a run gets longer.** The median L2 time by quarter of
  the soak-3d run was 54, 85, 123 and 154 microseconds.
  `StrategyRuntime._drive` (`src/pumpgrok/strategies/runtime.py`) copies the
  whole tick history for every tick, so the cost grows with every tick the desk
  has seen. The 2.0 core keeps a bounded window per token instead
  (P2-CORE-10).
- **The risk check is the slowest of the three**, about 1 ms at the median, and
  flat across the run.

## Not measured

- Network receipt of a feed frame, the LLM gateway, order placement and fills.
- One end-to-end figure. The three stages were timed apart.
- `legacy_screening`, which is a whole-run replay function and not a per-tick
  strategy.
- Sells, rejected orders and halted states in L3.
