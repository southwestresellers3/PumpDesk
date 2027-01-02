"""On-demand live pricing: open curves and graduated PumpSwap pools."""

from __future__ import annotations

import base64
import json
from typing import Any

import httpx
from solders.pubkey import Pubkey

from pumpgrok.datafeed.logs import PUMP_PROGRAM_ID
from pumpgrok.datafeed.ondemand import OnDemandLivePriceSource
from pumpgrok.datafeed.pumpswap import (
    POOL_DISCRIMINATOR,
    PUMPSWAP_PROGRAM_ID,
    WSOL_MINT,
    bonding_curve_pda,
    canonical_pumpswap_pool_pda,
    pubkey_bytes,
    pubkey_text,
    pump_pool_authority_pda,
)
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.tools.onchain.curve_layout import encode_curve_fixture
from pumpgrok.tools.onchain.rpc import RpcClient

MINT = "So11111111111111111111111111111111111111112"
S0 = 42_000_000_000
T0 = 766_428_571_428_571
START = 1_795_219_200.0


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


def _pool_bytes(*, mint: str, base_vault: str, quote_vault: str) -> bytes:
    data = bytearray(301)
    data[0:8] = POOL_DISCRIMINATOR
    data[43:75] = pubkey_bytes(mint)
    data[75:107] = pubkey_bytes(WSOL_MINT)
    data[139:171] = pubkey_bytes(base_vault)
    data[171:203] = pubkey_bytes(quote_vault)
    return bytes(data)


def _rpc(handler: Any) -> RpcClient:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return RpcClient(["https://rpc.invalid"], client, FixtureClock(START))


async def test_open_curve_prices_from_virtual_reserves() -> None:
    curve = encode_curve_fixture(
        virtual_sol_reserves_lamports=S0,
        virtual_token_reserves_units=T0,
        real_sol_reserves_lamports=S0,
        real_token_reserves_units=T0,
        total_supply_units=T0,
        complete=False,
    )
    curve_account = bonding_curve_pda(MINT)

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        account = body["params"][0]
        value = _b64_account(curve) if account == curve_account else None
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"value": value}})

    source = OnDemandLivePriceSource(_rpc(handler), FixtureClock(START))
    snapshot = await source.curve(MINT)
    assert snapshot is not None
    assert snapshot.complete is False
    assert snapshot.venue == "curve"
    assert snapshot.s_lamports == S0
    assert snapshot.t_units == T0
    assert snapshot.source == "rpc"


async def test_graduated_curve_prices_from_pumpswap_vaults() -> None:
    curve = encode_curve_fixture(
        virtual_sol_reserves_lamports=S0,
        virtual_token_reserves_units=T0,
        real_sol_reserves_lamports=S0,
        real_token_reserves_units=0,
        total_supply_units=T0,
        complete=True,
    )
    base_vault = pubkey_text(bytes([7] * 32))
    quote_vault = pubkey_text(bytes([8] * 32))
    pool = _pool_bytes(mint=MINT, base_vault=base_vault, quote_vault=quote_vault)
    accounts = {
        bonding_curve_pda(MINT): _b64_account(curve),
        canonical_pumpswap_pool_pda(MINT): _b64_account(pool),
        base_vault: _parsed_vault(T0),
        quote_vault: _parsed_vault(S0),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        account = body["params"][0]
        value = accounts.get(account)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"value": value}})

    source = OnDemandLivePriceSource(_rpc(handler), FixtureClock(START))
    snapshot = await source.curve(MINT)
    assert snapshot is not None
    assert snapshot.complete is True
    assert snapshot.venue == "pumpswap"
    assert snapshot.s_lamports == S0
    assert snapshot.t_units == T0


def test_pdas_match_solders() -> None:
    curve, _ = Pubkey.find_program_address(
        [b"bonding-curve", bytes(Pubkey.from_string(MINT))],
        Pubkey.from_string(PUMP_PROGRAM_ID),
    )
    assert bonding_curve_pda(MINT) == str(curve)
    authority, _ = Pubkey.find_program_address(
        [b"pool-authority", bytes(Pubkey.from_string(MINT))],
        Pubkey.from_string(PUMP_PROGRAM_ID),
    )
    assert pump_pool_authority_pda(MINT) == str(authority)
    pool, _ = Pubkey.find_program_address(
        [
            b"pool",
            b"\x00\x00",
            bytes(authority),
            bytes(Pubkey.from_string(MINT)),
            bytes(Pubkey.from_string(WSOL_MINT)),
        ],
        Pubkey.from_string(PUMPSWAP_PROGRAM_ID),
    )
    assert canonical_pumpswap_pool_pda(MINT) == str(pool)


async def test_missing_accounts_return_none() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"value": None}})

    source = OnDemandLivePriceSource(_rpc(handler), FixtureClock(START))
    assert await source.curve(MINT) is None
