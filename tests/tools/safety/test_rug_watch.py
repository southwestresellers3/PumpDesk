"""Post-entry rug watch: clean, red flags, BLIND, empty book, grants, no send path."""

from __future__ import annotations

import ast
import io
import json
from collections.abc import Callable
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

import pytest

from pumpgrok.cli import main
from pumpgrok.config.settings import SafetyThresholds
from pumpgrok.core.errors import DataStale
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.tools.desk.event_emit import EventEmitIn
from pumpgrok.tools.market.liquidity import LiquidityIn
from pumpgrok.tools.market.price import PriceIn
from pumpgrok.tools.onchain.authorities_tool import AuthoritiesIn
from pumpgrok.tools.onchain.curve_pda import bonding_curve_pda
from pumpgrok.tools.onchain.lp_status import LpStatusIn
from pumpgrok.tools.onchain.token_metadata import TokenMetadataIn
from pumpgrok.tools.onchain.top_holders import TopHoldersIn
from pumpgrok.tools.safety.watch import WATCH_TOOLS, run_rug_watch

MINT = "So11111111111111111111111111111111111111112"
TICKET = "SOL-20261231-001"
CREATOR = "9" * 44
HOLDER = "8" * 44
START = 1_704_067_200.0  # 2024-01-01T00:00:00Z
SRC = Path(__file__).resolve().parents[3] / "src" / "pumpgrok"

_INPUTS = {
    "onchain.lp_status": LpStatusIn,
    "onchain.authorities": AuthoritiesIn,
    "onchain.top_holders": TopHoldersIn,
    "onchain.token_metadata": TokenMetadataIn,
    "market.price": PriceIn,
    "market.liquidity": LiquidityIn,
    "desk.event_emit": EventEmitIn,
}


class _Out:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def model_dump(self, mode: str = "json") -> dict[str, Any]:
        del mode
        return dict(self._payload)


class _Tool:
    def __init__(self, name: str, handler: Callable[[Any], dict[str, Any]]) -> None:
        self.spec = type("Spec", (), {"name": name, "input_model": _INPUTS[name]})()
        self._handler = handler
        self.calls: list[Any] = []

    async def __call__(self, payload: Any) -> _Out:
        self.calls.append(payload)
        return _Out(self._handler(payload))


def _meta() -> dict[str, Any]:
    return {
        "source": "solana_rpc",
        "fetched_at": "2024-01-01T00:00:00Z",
        "freshness_s": 0.0,
        "correlation_id": "c",
        "stale": False,
    }


_EMIT_SEQ = {"n": 0}


def _clean_handlers(store: LedgerStore, clock: FixtureClock) -> dict[str, _Tool]:

    def authorities(_payload: Any) -> dict[str, Any]:
        return {
            "mint_authority": None,
            "freeze_authority": None,
            "has_mint_authority": False,
            "has_freeze_authority": False,
            "slot": None,
            "meta": _meta(),
        }

    def metadata(_payload: Any) -> dict[str, Any]:
        return {
            "decimals": 6,
            "supply": "1000000",
            "is_initialized": True,
            "program": "spl-token",
            "extensions": [],
            "meta": _meta(),
        }

    def holders(_payload: Any) -> dict[str, Any]:
        return {
            "holders": [
                {
                    "address": HOLDER,
                    "owner": None,
                    "amount_units": 1000,
                    "share": "0.01",
                }
            ],
            "top1_share": "0.01",
            "top5_share": "0.01",
            "top10_share": "0.01",
            "supply_units": 1000000,
            "excluded": [],
            "meta": _meta(),
        }

    def lp(_payload: Any) -> dict[str, Any]:
        return {
            "stage": "bonding_curve",
            "curve_complete": False,
            "lp_mint": None,
            "lp_burned_pct": None,
            "lp_locked_pct": None,
            "locker": None,
            "lock_expires_at": None,
            "checked": ["curve_account"],
            "meta": _meta(),
        }

    def price(_payload: Any) -> dict[str, Any]:
        return {
            "price": "0.0001",
            "source": "curve",
            "curve_progress": "0.1",
            "market_cap_lamports": 1,
            "graduated": False,
            "context_slot": 1,
            "meta": _meta(),
        }

    def liquidity(_payload: Any) -> dict[str, Any]:
        return {
            "virtual_sol_reserves_lamports": 30_000_000_000,
            "virtual_token_reserves_units": 1_000_000,
            "liquidity_lamports": 30_000_000_000,
            "curve_progress": "0.1",
            "price_impact": "0",
            "order_to_liquidity_ratio": "0",
            "graduated": False,
            "meta": _meta(),
        }

    def emit(payload: EventEmitIn) -> dict[str, Any]:
        _EMIT_SEQ["n"] += 1
        if payload.kind == "journal_note":
            event_type = "JournalNote"
            body: dict[str, Any] = {
                "source": "paper",
                "seat": "bot-05-rug",
                "note_kind": payload.note_kind,
                "text": json.dumps(payload.payload, sort_keys=True),
                "refs": [],
            }
        else:
            event_type = "Escalation"
            body = {
                "source": "paper",
                "kind": payload.payload.get("kind"),
                "seat": "bot-05-rug",
                "detail": payload.payload.get("detail"),
            }
        row = store.append(
            ts_utc=clock.utc_iso(),
            source="paper",
            correlation_id="corr-watch",
            idempotency_key=f"emit-{_EMIT_SEQ['n']}",
            type=event_type,
            payload=body,
        )
        return {"seq": int(row["seq"]), "meta": _meta()}

    mapping = {
        "onchain.authorities": authorities,
        "onchain.token_metadata": metadata,
        "onchain.top_holders": holders,
        "onchain.lp_status": lp,
        "market.price": price,
        "market.liquidity": liquidity,
        "desk.event_emit": emit,
    }
    return {name: _Tool(name, handler) for name, handler in mapping.items()}


def _open_position(store: LedgerStore, clock: FixtureClock) -> None:
    store.append(
        ts_utc=clock.utc_iso(),
        source="paper",
        correlation_id="corr-watch",
        idempotency_key="open-1",
        type="PositionOpened",
        payload={
            "source": "paper",
            "mint": MINT,
            "price_entry": "1",
            "token_units": 1000,
            "cost_basis_lamports": 1000,
            "opened_ts_utc": clock.utc_iso(),
            "ticket_id": TICKET,
            "creator": CREATOR,
        },
    )


async def _watch(
    store: LedgerStore, tools: dict[str, _Tool], clock: FixtureClock
) -> dict[str, Any]:
    return await run_rug_watch(
        tools=tools,
        store=store,
        clock=clock,
        thresholds=SafetyThresholds(),
    )


@pytest.fixture
def clock() -> FixtureClock:
    return FixtureClock(START)


@pytest.fixture
def store(tmp_path: Path) -> LedgerStore:
    ledger = LedgerStore(tmp_path / "ledger.sqlite")
    yield ledger
    ledger.close()


async def test_no_open_positions_exits_clean(store: LedgerStore, clock: FixtureClock) -> None:
    tools = _clean_handlers(store, clock)
    out = await _watch(store, tools, clock)
    assert out["status"] == "no_open_positions"
    assert out["positions"] == []
    assert out["ok"] is True
    assert all(tool.calls == [] for tool in tools.values())


async def test_clean_position(store: LedgerStore, clock: FixtureClock) -> None:
    _open_position(store, clock)
    tools = _clean_handlers(store, clock)
    out = await _watch(store, tools, clock)
    assert out["status"] == "ok"
    row = out["positions"][0]
    assert row["ticket_id"] == TICKET
    assert row["mint"] == MINT
    assert row["verdict"] == "CLEAN"
    assert row["alert"] is None
    assert {check["id"] for check in row["checks"]} >= {
        "lp_status",
        "mint_authority",
        "freeze_authority",
        "insider_sell",
        "transfer_tax",
        "suspicious_program",
    }
    for check in row["checks"]:
        assert check["checked_at"].endswith("Z")
        assert check["source"]
    escalations = store.read(types=["Escalation"], limit=None)
    assert escalations == []


async def _second_pass(
    store: LedgerStore,
    clock: FixtureClock,
    mutate: Callable[[dict[str, _Tool]], None],
) -> dict[str, Any]:
    _open_position(store, clock)
    first = _clean_handlers(store, clock)
    baseline = await _watch(store, first, clock)
    assert baseline["positions"][0]["verdict"] == "CLEAN"
    clock.advance_to(START + 30)
    tools = _clean_handlers(store, clock)
    mutate(tools)
    return await _watch(store, tools, clock)


def _assert_flag(out: dict[str, Any], check_id: str) -> None:
    row = out["positions"][0]
    assert row["verdict"] == "RED_FLAG"
    assert any(check["id"] == check_id and check["status"] == "fail" for check in row["checks"])
    assert row["alert"] is not None
    text = row["alert"]["text"]
    assert text.startswith("POSITION / TICKET-ID:")
    assert "Red Flag:" in text
    assert "Evidence:" in text
    assert "Recommended Action:" in text
    assert row["escalation_seq"] is not None


async def test_red_flag_lp_removal(store: LedgerStore, clock: FixtureClock) -> None:
    def mutate(tools: dict[str, _Tool]) -> None:
        def lp(_payload: Any) -> dict[str, Any]:
            return {
                "stage": "graduated",
                "curve_complete": True,
                "lp_mint": None,
                "lp_burned_pct": None,
                "lp_locked_pct": None,
                "checked": ["curve_account"],
                "meta": _meta(),
            }

        def liquidity(_payload: Any) -> dict[str, Any]:
            return {
                "virtual_sol_reserves_lamports": 1,
                "virtual_token_reserves_units": 1,
                "liquidity_lamports": 1,
                "curve_progress": "1",
                "price_impact": "0",
                "order_to_liquidity_ratio": "0",
                "graduated": True,
                "meta": _meta(),
            }

        tools["onchain.lp_status"] = _Tool("onchain.lp_status", lp)
        tools["market.liquidity"] = _Tool("market.liquidity", liquidity)

    out = await _second_pass(store, clock, mutate)
    _assert_flag(out, "lp_removal")
    kinds = [event["payload"]["kind"] for event in store.read(types=["Escalation"], limit=None)]
    assert "rug_flag" in kinds


async def test_red_flag_mint_event(store: LedgerStore, clock: FixtureClock) -> None:
    def mutate(tools: dict[str, _Tool]) -> None:
        def metadata(_payload: Any) -> dict[str, Any]:
            return {
                "decimals": 6,
                "supply": "2000000",
                "is_initialized": True,
                "program": "spl-token",
                "extensions": [],
                "meta": _meta(),
            }

        def authorities(_payload: Any) -> dict[str, Any]:
            return {
                "mint_authority": CREATOR,
                "freeze_authority": None,
                "has_mint_authority": True,
                "has_freeze_authority": False,
                "slot": None,
                "meta": _meta(),
            }

        tools["onchain.token_metadata"] = _Tool("onchain.token_metadata", metadata)
        tools["onchain.authorities"] = _Tool("onchain.authorities", authorities)

    out = await _second_pass(store, clock, mutate)
    _assert_flag(out, "mint_event")


async def test_red_flag_authority_change(store: LedgerStore, clock: FixtureClock) -> None:
    def mutate(tools: dict[str, _Tool]) -> None:
        def authorities(_payload: Any) -> dict[str, Any]:
            return {
                "mint_authority": None,
                "freeze_authority": CREATOR,
                "has_mint_authority": False,
                "has_freeze_authority": True,
                "slot": None,
                "meta": _meta(),
            }

        tools["onchain.authorities"] = _Tool("onchain.authorities", authorities)

    out = await _second_pass(store, clock, mutate)
    _assert_flag(out, "freeze_authority")


async def test_red_flag_insider_sell(store: LedgerStore, clock: FixtureClock) -> None:
    def mutate(tools: dict[str, _Tool]) -> None:
        def holders(_payload: Any) -> dict[str, Any]:
            return {
                "holders": [
                    {
                        "address": CREATOR,
                        "owner": None,
                        "amount_units": 10,
                        "share": "0.01",
                    }
                ],
                "top1_share": "0.01",
                "top5_share": "0.01",
                "top10_share": "0.01",
                "supply_units": 1000000,
                "excluded": [],
                "meta": _meta(),
            }

        tools["onchain.top_holders"] = _Tool("onchain.top_holders", holders)

    _open_position(store, clock)
    first = _clean_handlers(store, clock)

    def holders_first(_payload: Any) -> dict[str, Any]:
        return {
            "holders": [
                {
                    "address": CREATOR,
                    "owner": None,
                    "amount_units": 200000,
                    "share": "0.20",
                }
            ],
            "top1_share": "0.20",
            "top5_share": "0.20",
            "top10_share": "0.20",
            "supply_units": 1000000,
            "excluded": [],
            "meta": _meta(),
        }

    first["onchain.top_holders"] = _Tool("onchain.top_holders", holders_first)
    baseline = await _watch(store, first, clock)
    assert baseline["positions"][0]["verdict"] == "CLEAN"
    clock.advance_to(START + 30)
    tools = _clean_handlers(store, clock)
    mutate(tools)
    out = await _watch(store, tools, clock)
    _assert_flag(out, "insider_sell")


async def test_red_flag_transfer_tax_and_extensions(
    store: LedgerStore, clock: FixtureClock
) -> None:
    def mutate(tools: dict[str, _Tool]) -> None:
        def metadata(_payload: Any) -> dict[str, Any]:
            return {
                "decimals": 6,
                "supply": "1000000",
                "is_initialized": True,
                "program": "token-2022",
                "extensions": ["transferFeeConfig", "transferHook"],
                "meta": _meta(),
            }

        tools["onchain.token_metadata"] = _Tool("onchain.token_metadata", metadata)

    out = await _second_pass(store, clock, mutate)
    _assert_flag(out, "transfer_tax")
    row = out["positions"][0]
    assert any(
        check["id"] == "suspicious_program" and check["status"] == "fail" for check in row["checks"]
    )


async def test_blind_on_missing_live_data(store: LedgerStore, clock: FixtureClock) -> None:
    _open_position(store, clock)
    tools = _clean_handlers(store, clock)

    def boom(_payload: Any) -> dict[str, Any]:
        raise DataStale("upstream failed")

    tools["onchain.authorities"] = _Tool("onchain.authorities", boom)
    tools["onchain.token_metadata"] = _Tool("onchain.token_metadata", boom)
    tools["onchain.top_holders"] = _Tool("onchain.top_holders", boom)
    tools["onchain.lp_status"] = _Tool("onchain.lp_status", boom)
    tools["market.price"] = _Tool("market.price", boom)
    tools["market.liquidity"] = _Tool("market.liquidity", boom)
    out = await _watch(store, tools, clock)
    row = out["positions"][0]
    assert row["verdict"] == "BLIND"
    assert out["status"] == "blind"
    assert out["ok"] is False
    assert all(check["status"] != "pass" or check["id"] == "event_emit" for check in row["checks"])
    assert any(check["status"] == "blind" for check in row["checks"])
    assert row["alert"]["recommended_action"] == "Escalate"
    kinds = [event["payload"]["kind"] for event in store.read(types=["Escalation"], limit=None)]
    assert kinds == ["rug_flag"]


def test_permission_denial_when_grants_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(["rug", "watch"])
    payload = json.loads(out.getvalue())
    assert code == 1
    assert payload["ok"] is False
    assert payload["code"] == "permission_denied"
    assert "not_operator_approved" in payload["message"]


def test_cli_no_open_positions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, roster_operator_grants: None
) -> None:
    del roster_operator_grants
    monkeypatch.chdir(tmp_path)
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(["rug", "watch"])
    payload = json.loads(out.getvalue())
    assert code == 0
    assert payload["status"] == "no_open_positions"
    assert payload["message"] == "no open paper positions"


def test_watch_modules_never_reach_send_or_sign() -> None:
    forbidden = {
        "sign",
        "sign_message",
        "sign_transaction",
        "send_transaction",
        "sendTransaction",
        "send_raw_transaction",
        "Keypair",
        "place",
        "exec.place",
    }
    paths = [
        SRC / "tools" / "safety" / "watch.py",
        SRC / "tools" / "onchain" / "curve_pda.py",
        SRC / "cli" / "verbs_rug.py",
    ]
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Name):
                names.append(node.id)
            elif isinstance(node, ast.Attribute):
                names.append(node.attr)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                names.append(node.value)
            for name in names:
                assert name not in forbidden, f"{path.name} names {name}"
    assert "exec.place" not in WATCH_TOOLS
    assert "exec.quote" not in WATCH_TOOLS
    curve = bonding_curve_pda(MINT)
    assert 32 <= len(curve) <= 44
