"""Gateway paper ticket fills: graduated buy, EXIT sell, autonomy, kill switch."""

from __future__ import annotations

import base64
import json
import threading
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import HTTP_OK, rpc_call

from desk_gateway.config import GatewayConfig
from desk_gateway.server import close_server, create_server
from pumpgrok.config.settings import Settings
from pumpgrok.contracts.projection import default_contracts_dir, short_to_seat
from pumpgrok.datafeed.pumpswap import (
    POOL_DISCRIMINATOR,
    WSOL_MINT,
    bonding_curve_pda,
    canonical_pumpswap_pool_pda,
    pubkey_bytes,
    pubkey_text,
)
from pumpgrok.ledger.autonomy import autonomy_rows
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import WallClock, format_ts_utc
from pumpgrok.tools.onchain.curve_layout import encode_curve_fixture

MINT = "So11111111111111111111111111111111111111112"
TICKET = "SOL-20260201-001"
S0 = 42_000_000_000
T0 = 766_428_571_428_571
SIZE = 200_000_000
BASE_VAULT = pubkey_text(bytes([7] * 32))
QUOTE_VAULT = pubkey_text(bytes([8] * 32))
DECISION_BUY = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
DECISION_SELL = "01ARZ3NDEKTSV4RRFFQ69G5FAW"
APPROVAL = "apr-01ARZ3NDEKTSV4RRFFQ69G5FAV"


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


def _accounts() -> dict[str, dict[str, Any]]:
    curve = encode_curve_fixture(
        virtual_sol_reserves_lamports=S0,
        virtual_token_reserves_units=T0,
        real_sol_reserves_lamports=S0,
        real_token_reserves_units=0,
        total_supply_units=T0,
        complete=True,
    )
    pool = bytearray(301)
    pool[0:8] = POOL_DISCRIMINATOR
    pool[43:75] = pubkey_bytes(MINT)
    pool[75:107] = pubkey_bytes(WSOL_MINT)
    pool[139:171] = pubkey_bytes(BASE_VAULT)
    pool[171:203] = pubkey_bytes(QUOTE_VAULT)
    return {
        bonding_curve_pda(MINT): _b64_account(curve),
        canonical_pumpswap_pool_pda(MINT): _b64_account(bytes(pool)),
        BASE_VAULT: _parsed_vault(T0),
        QUOTE_VAULT: _parsed_vault(S0),
    }


def _rpc_transport(accounts: dict[str, dict[str, Any]]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if body.get("method") != "getAccountInfo":
            return httpx.Response(500, json={"error": "unexpected method"})
        account = body["params"][0]
        value = accounts.get(account)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"value": value}})

    return httpx.MockTransport(handler)


def _grant_autonomy(ledger_path: Path) -> None:
    store = LedgerStore(ledger_path)
    try:
        store.set_meta("initial_equity_lamports", "10000000000")
        store.append_batch(
            autonomy_rows(
                "autonomous-paper",
                "human:op",
                previous="manual-ticket",
                ts_utc=format_ts_utc(WallClock().now()),
                source="paper",
                correlation_id="test",
            )
        )
    finally:
        store.close()


def _place_args(*, side: str, decision_id: str, token_units: int | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "ticket_id": TICKET,
        "mint": MINT,
        "side": side,
        "decision_id": decision_id,
        "max_slippage_bps": 100,
        "approval_id": APPROVAL,
    }
    if side == "buy":
        payload["size_lamports"] = SIZE
    elif token_units is not None:
        payload["token_units"] = token_units
    else:
        payload["size_lamports"] = SIZE
    return payload


@pytest.fixture
def paper_gateway(tmp_path: Path) -> Any:
    contracts_dir = default_contracts_dir()
    shorts = sorted(short_to_seat(contracts_dir).keys())
    tokens = {short: f"fake_token_{short}_padding_bytes_ok" for short in shorts}
    data_dir = tmp_path / "desk"
    data_dir.mkdir()
    ledger_path = tmp_path / "ledger.sqlite"
    http_client = httpx.AsyncClient(transport=_rpc_transport(_accounts()))
    config = GatewayConfig(
        host="127.0.0.1",
        port=0,
        contracts_dir=contracts_dir,
        data_dir=data_dir,
        repo_root=Path(__file__).resolve().parents[3],
        tokens=tokens,
        ledger_path=ledger_path,
    )
    server = create_server(
        config,
        settings=Settings(mode="paper"),
        clock=WallClock(),
        http_client=http_client,
        p_drop=0.0,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}", tokens, ledger_path, data_dir
    finally:
        close_server(server)


def _call(base_url: str, short: str, token: str, arguments: dict[str, Any]) -> dict[str, Any]:
    status, body = rpc_call(
        base_url,
        short,
        "tools/call",
        token,
        {"name": "exec_place", "arguments": arguments},
    )
    assert status == HTTP_OK, body
    return body["result"]


def test_manual_ticket_without_approval_refuses(paper_gateway: Any) -> None:
    base_url, tokens, _ledger, _data = paper_gateway
    result = _call(
        base_url, "sniper", tokens["sniper"], _place_args(side="buy", decision_id=DECISION_BUY)
    )
    payload = json.loads(result["content"][0]["text"])
    assert result["isError"] is True
    assert payload["status"] == "rejected"
    assert payload["reason"] == "approval_missing"


def test_kill_switch_refuses_paper_buy(paper_gateway: Any) -> None:
    base_url, tokens, ledger_path, data_dir = paper_gateway
    _grant_autonomy(ledger_path)
    (data_dir / "KILLSWITCH").write_text("halt\n", encoding="utf-8")
    result = _call(
        base_url, "sniper", tokens["sniper"], _place_args(side="buy", decision_id=DECISION_BUY)
    )
    payload = json.loads(result["content"][0]["text"])
    assert result["isError"] is True
    assert payload["reason"] == "kill_switch"


def test_graduated_buy_and_exit_sell_fill(paper_gateway: Any) -> None:
    base_url, tokens, ledger_path, _data = paper_gateway
    _grant_autonomy(ledger_path)
    buy = _call(
        base_url, "sniper", tokens["sniper"], _place_args(side="buy", decision_id=DECISION_BUY)
    )
    buy_payload = json.loads(buy["content"][0]["text"])
    assert buy["isError"] is False, buy
    assert buy_payload["status"] in {"filled", "partial"}
    store = LedgerStore(ledger_path)
    try:
        fills = list(store.read(types=["FillRecorded"], limit=None))
        assert fills
        opened = list(store.read(types=["PositionOpened"], limit=None))
        assert opened
        units = int(opened[0]["payload"]["token_units"])
    finally:
        store.close()
    sell = _call(
        base_url,
        "exit",
        tokens["exit"],
        _place_args(side="sell", decision_id=DECISION_SELL, token_units=units),
    )
    sell_payload = json.loads(sell["content"][0]["text"])
    assert sell["isError"] is False, sell
    assert sell_payload["status"] in {"filled", "partial"}
    store = LedgerStore(ledger_path)
    try:
        closed = list(store.read(types=["PositionClosed"], limit=None))
        assert closed
    finally:
        store.close()
