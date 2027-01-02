"""Graduated PumpSwap paper entries fill; a complete curve with no pool still refuses."""

from __future__ import annotations

import asyncio
import base64
import json
import random
from pathlib import Path
from typing import Any

import httpx

from pumpgrok.core.adapter import FillStatus, OrderRequest, Side
from pumpgrok.core.errors import OrderRejectedError
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.datafeed.ondemand import OnDemandLivePriceSource
from pumpgrok.datafeed.pumpswap import (
    POOL_DISCRIMINATOR,
    WSOL_MINT,
    bonding_curve_pda,
    canonical_pumpswap_pool_pda,
    pubkey_bytes,
    pubkey_text,
)
from pumpgrok.execution.paper_factory import build_paper_adapter
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng
from pumpgrok.risk.engine import RiskEngine
from pumpgrok.tools.onchain.curve_layout import encode_curve_fixture
from pumpgrok.tools.onchain.rpc import RpcClient

START = 1_795_219_200.0
MINT = "So11111111111111111111111111111111111111112"
S0 = 42_000_000_000
T0 = 766_428_571_428_571
SIZE = 200_000_000
EQUITY = 10_000_000_000
BASE_VAULT = pubkey_text(bytes([7] * 32))
QUOTE_VAULT = pubkey_text(bytes([8] * 32))


def _b64_account(raw: bytes) -> dict[str, Any]:
    return {
        "data": [base64.b64encode(raw).decode("ascii"), "base64"],
        "executable": False,
        "lamports": 1,
        "owner": "11111111111111111111111111111111",
        "rentEpoch": 1,
    }


def _parsed_vault(amount: int) -> dict[str, Any]:
    return {
        "data": {
            "program": "spl-token",
            "parsed": {"info": {"tokenAmount": {"amount": str(amount)}}},
        },
        "executable": False,
        "lamports": 1,
        "owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
        "rentEpoch": 1,
    }


def _curve(*, complete: bool) -> bytes:
    return encode_curve_fixture(
        virtual_sol_reserves_lamports=S0,
        virtual_token_reserves_units=T0,
        real_sol_reserves_lamports=S0,
        real_token_reserves_units=0 if complete else T0,
        total_supply_units=T0,
        complete=complete,
    )


def _pool() -> bytes:
    data = bytearray(301)
    data[0:8] = POOL_DISCRIMINATOR
    data[43:75] = pubkey_bytes(MINT)
    data[75:107] = pubkey_bytes(WSOL_MINT)
    data[139:171] = pubkey_bytes(BASE_VAULT)
    data[171:203] = pubkey_bytes(QUOTE_VAULT)
    return bytes(data)


def _accounts(*, graduated: bool, with_pool: bool) -> dict[str, dict[str, Any] | None]:
    mapping: dict[str, dict[str, Any] | None] = {
        bonding_curve_pda(MINT): _b64_account(_curve(complete=graduated)),
    }
    if with_pool:
        mapping[canonical_pumpswap_pool_pda(MINT)] = _b64_account(_pool())
        mapping[BASE_VAULT] = _parsed_vault(T0)
        mapping[QUOTE_VAULT] = _parsed_vault(S0)
    return mapping


def _source(
    clock: FixtureClock, accounts: dict[str, dict[str, Any] | None]
) -> OnDemandLivePriceSource:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        account = body["params"][0]
        value = accounts.get(account)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"value": value}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    rpc = RpcClient(["https://rpc.invalid"], client, clock)
    return OnDemandLivePriceSource(rpc, clock)


def _harness(
    tmp_path: Path, source: OnDemandLivePriceSource, clock: FixtureClock
) -> tuple[Any, LedgerStore]:
    store = LedgerStore(str(tmp_path / "ledger.sqlite"))
    store.set_meta("initial_equity_lamports", str(EQUITY))
    store.set_meta("source", "paper")
    engine = RiskEngine(
        store=store,
        budget=RiskBudget(),
        ids=IdFactory(clock, random.Random(3)),
        clock=clock,
        autonomy="autonomous-paper",
        get_reserves=lambda _mint: (S0, T0),
    )
    adapter = build_paper_adapter(
        object(),
        store=store,
        risk=engine,
        ids=IdFactory(clock, make_rng(3)),
        clock=clock,
        rng=make_rng(3),
        live_source=source,
        source="paper",
        p_drop=0.0,
    )
    return adapter, store


async def _place(adapter: Any, clock: FixtureClock, order: OrderRequest) -> Any:
    task = asyncio.create_task(adapter.place(order, seat="bot-04-sniper"))
    for _ in range(400):
        if task.done():
            break
        clock.advance_to(clock.now() + 1.0)
        await asyncio.sleep(0)
    return await task


def _buy(adapter: Any) -> OrderRequest:
    return OrderRequest(
        ticket_id="SOL-20261121-001",
        mint=MINT,
        side=Side.BUY,
        decision_id=adapter._ids.ulid(),
        size_lamports=SIZE,
        max_slippage_bps=100,
        approval_id=f"apr-{adapter._ids.ulid()}",
        correlation_id="test",
    )


async def test_graduated_pumpswap_buy_fills(tmp_path: Path) -> None:
    clock = FixtureClock(START)
    source = _source(clock, _accounts(graduated=True, with_pool=True))
    adapter, store = _harness(tmp_path, source, clock)
    try:
        fill = await _place(adapter, clock, _buy(adapter))
        assert fill.status is FillStatus.FILLED
        assert fill.filled_units > 0
        placed = list(store.read(types=["OrderPlaced"], limit=None))
        assert placed
        fills = list(store.read(types=["FillRecorded"], limit=None))
        assert fills
    finally:
        store.close()


async def test_complete_curve_without_pool_refuses(tmp_path: Path) -> None:
    clock = FixtureClock(START)
    source = _source(clock, _accounts(graduated=True, with_pool=False))
    adapter, store = _harness(tmp_path, source, clock)
    try:
        try:
            await _place(adapter, clock, _buy(adapter))
        except OrderRejectedError as exc:
            assert exc.reason in {"no_reserves", "data_unavailable", "post_graduation_no_reserves"}
        else:
            raise AssertionError("a complete curve with no pool must refuse")
        fills = list(store.read(types=["FillRecorded"], limit=None))
        assert fills == []
    finally:
        store.close()
