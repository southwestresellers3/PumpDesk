#!/usr/bin/env python3
"""Baseline latency of the Python desk's hot path (PumpDesk 2.0 phase 1, P2-BASE-01).

Measures three stages over a recorded replay dataset, on the machine it runs on:

- L1 ingest: a recorded JSON line is parsed, published on the EventBus, and the
  bus handler is entered.
- L2 decide: StrategyRuntime.step on that tick with every per-tick strategy.
- L3 risk: RiskEngine.check on one buy order built from that tick.

The three stages are measured apart, so their sum is not an end-to-end figure.
Paper only: no adapter, no socket, no key. Run from the repository root:

    uv run python scripts/bench_latency.py --dataset tests/fixtures/replay/soak-3d
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import platform
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from pumpgrok.core.adapter import OrderRequest, Side
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.events.bus import EventBus
from pumpgrok.events.models import Event, EventKind
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng
from pumpgrok.risk.engine import RiskEngine
from pumpgrok.strategies.allocation import Allocation
from pumpgrok.strategies.registry import STRATEGY_IDS
from pumpgrok.strategies.runtime import StrategyRuntime
from pumpgrok.strategies.tape import Tape, Tick
from pumpgrok.supervisor.live_paper import strategy_factory

# legacy_screening is a whole-run replay function, not a per-tick strategy class.
STRATEGIES = tuple(name for name in STRATEGY_IDS if name != "legacy_screening")
UNBOUNDED = 10**18
#: One representative value per parameter, inside config/upgrade_bounds.toml.
PARAMS: dict[str, dict[str, Any]] = {
    "momentum_breakout": {"breakout_bps": 100},
    "new_launch_sniper": {"max_age_seconds": 600},
    "mean_reversion": {"deviation_bps": 500},
    "trade_flow_imbalance": {"window_seconds": 60, "imbalance_bps": 6000},
    "buyer_acceleration": {"window_seconds": 60, "extra_buyers": 5},
    "bonding_curve_momentum": {"window_seconds": 60, "progress_bps": 500},
    "combined_flow": {
        "window_seconds": 60,
        "imbalance_bps": 6000,
        "extra_buyers": 5,
        "progress_bps": 500,
        "min_buy_lamports": 1_000_000_000,
        "min_move_bps": 100,
    },
}
EQUITY_LAMPORTS = 10_000_000_000
SEED = 20261230
BUYING_SEAT = "bot-04-sniper"


def load_rows(dataset: Path) -> list[str]:
    """The dataset's tick lines, in recorded order."""
    lines = (dataset / "events.jsonl").read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line.strip() and json.loads(line).get("kind") == "tick"]


def epoch(ts_utc: str) -> float:
    return datetime.fromisoformat(ts_utc.replace("Z", "+00:00")).timestamp()


def to_tick(row: dict[str, Any]) -> Tick:
    """Price is lamports per thousand tokens: enough resolution for timing."""
    return Tick(
        ts=epoch(row["ts_utc"]),
        mint=row["mint"],
        price_lamports=row["S"] * 10**9 // row["T"],
    )


async def measure_ingest(lines: list[str], clock: FixtureClock) -> list[int]:
    """Parse, publish and reach the handler, one line at a time."""
    entered = asyncio.Event()

    async def handler(_event: Event) -> None:
        entered.set()

    bus = EventBus(clock=clock, handler=handler, dlq=lambda _event: None, rng=make_rng(SEED))
    await bus.start()
    samples: list[int] = []
    for line in lines:
        entered.clear()
        started = time.perf_counter_ns()
        row = json.loads(line)
        await bus.publish(
            Event(
                kind=EventKind.curve_tick,
                entity_id=row["mint"],
                payload={"S": row["S"], "T": row["T"], "complete": row["complete"]},
                occurred_at=row["ts_utc"],
            )
        )
        await entered.wait()
        samples.append(time.perf_counter_ns() - started)
    await bus.shutdown()
    return samples


def measure_decide(ticks: list[Tick]) -> list[int]:
    runtime = StrategyRuntime(
        tape=Tape(),
        strategies={name: strategy_factory(name)(PARAMS[name]) for name in STRATEGIES},
        allocation=Allocation(
            desk_budget_lamports=UNBOUNDED * len(STRATEGIES),
            slices_lamports=dict.fromkeys(STRATEGIES, UNBOUNDED),
        ),
        params=PARAMS,
    )
    samples: list[int] = []
    for tick in ticks:
        started = time.perf_counter_ns()
        runtime.step(tick)
        samples.append(time.perf_counter_ns() - started)
    return samples


def measure_risk(rows: list[dict[str, Any]], workdir: Path) -> list[int]:
    clock = FixtureClock(start=epoch(rows[0]["ts_utc"]))
    store = LedgerStore(str(workdir / "ledger.sqlite"))
    store.set_meta("initial_equity_lamports", str(EQUITY_LAMPORTS))
    store.set_meta("source", "paper")
    reserves: dict[str, tuple[int, int]] = {}
    ids = IdFactory(clock, make_rng(SEED))
    engine = RiskEngine(
        store=store,
        budget=RiskBudget(),
        ids=ids,
        clock=clock,
        autonomy="autonomous-paper",
        get_reserves=lambda mint: reserves[mint],
    )
    samples: list[int] = []
    for row in rows:
        reserves[row["mint"]] = (row["S"], row["T"])
        order = OrderRequest(
            ticket_id="SOL-20260101-001",
            mint=row["mint"],
            side=Side.BUY,
            decision_id=ids.ulid(),
            size_lamports=200_000_000,
            max_slippage_bps=100,
            approval_id=f"apr-{ids.ulid()}",
            correlation_id="bench",
        )
        started = time.perf_counter_ns()
        engine.check(order, seat=BUYING_SEAT)
        samples.append(time.perf_counter_ns() - started)
    return samples


def percentile(ordered: list[int], fraction: float) -> int:
    """Nearest-rank percentile of an ascending list."""
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


def summarise(samples: list[int]) -> dict[str, float | int]:
    ordered = sorted(samples)
    return {
        "samples": len(ordered),
        "p50_us": round(percentile(ordered, 0.50) / 1000, 1),
        "p99_us": round(percentile(ordered, 0.99) / 1000, 1),
        "p999_us": round(percentile(ordered, 0.999) / 1000, 1),
    }


def quarters(samples: list[int]) -> list[float]:
    """Median of each quarter of the run, to show growth with run length."""
    size = len(samples) // 4
    return [
        round(percentile(sorted(samples[i * size : (i + 1) * size]), 0.5) / 1000, 1)
        for i in range(4)
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", type=Path, default=Path("tests/fixtures/replay/soak-3d"))
    parser.add_argument("--risk-samples", type=int, default=1000)
    args = parser.parse_args(argv)

    lines = load_rows(args.dataset)
    if len(lines) < 4:
        parser.error(f"{args.dataset} has too few ticks to measure")
    rows = [json.loads(line) for line in lines]
    ingest = asyncio.run(measure_ingest(lines, FixtureClock(start=epoch(rows[0]["ts_utc"]))))
    decide = measure_decide([to_tick(row) for row in rows])
    with tempfile.TemporaryDirectory() as tmp:
        risk = measure_risk(rows[: args.risk_samples], Path(tmp))

    report = {
        "dataset": args.dataset.name,
        "python": platform.python_version(),
        "machine": platform.machine(),
        "kernel": platform.release(),
        "l1_ingest": summarise(ingest),
        "l2_decide": summarise(decide),
        "l2_decide_p50_us_by_quarter": quarters(decide),
        "l3_risk": summarise(risk),
        "l3_risk_p50_us_by_quarter": quarters(risk),
    }
    sys.stdout.write(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
