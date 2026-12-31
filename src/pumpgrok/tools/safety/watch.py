"""Post-entry rug watch: live read-only checks over every open paper position.

RUG never closes, sells, signs or broadcasts. Missing live data is BLIND,
never CLEAN. Alerts go out as ``Escalation`` rows with ``kind: rug_flag``
through ``desk.event_emit``. Snapshots for the next pass are journaled as
``JournalNote`` ``note_kind: safety_report``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from decimal import Decimal
from typing import Any, Literal

from pydantic import ValidationError

from pumpgrok.config.settings import SafetyThresholds
from pumpgrok.core.errors import DataBlind, DataStale, PumpgrokError
from pumpgrok.core.tool import Tool
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import Clock
from pumpgrok.tools._common import SOLANA_RPC_SOURCE, fold_current_state
from pumpgrok.tools.onchain.curve_pda import bonding_curve_pda
from pumpgrok.tools.safety.checks.authority import check_freeze_authority, check_mint_authority
from pumpgrok.tools.safety.checks.readers import (
    check_token2022_extensions,
    check_top10_concentration,
)

WatchVerdict = Literal["CLEAN", "RED_FLAG", "BLIND"]
RecommendedAction = Literal["Emergency Exit", "Watch", "Escalate"]

WATCH_TOOLS: tuple[str, ...] = (
    "onchain.lp_status",
    "onchain.authorities",
    "onchain.top_holders",
    "onchain.token_metadata",
    "market.price",
    "market.liquidity",
    "desk.event_emit",
)

_SUSPICIOUS_EXTENSIONS = frozenset(
    {
        "transferHook",
        "transferFeeConfig",
        "permanentDelegate",
        "confidentialTransferMint",
        "nonTransferable",
        "pausable",
        "pausableConfig",
    }
)
_HOLDER_DROP_SHARE = Decimal("0.05")
_LIQUIDITY_DROP_FRACTION = Decimal("0.20")
_SEAT = "bot-05-rug"


def _stamp(clock: Clock) -> str:
    return clock.utc_iso()


def _check(
    check_id: str,
    status: str,
    clock: Clock,
    reason: str,
    *,
    source: str = SOLANA_RPC_SOURCE,
    value: object = None,
) -> dict[str, Any]:
    return {
        "id": check_id,
        "status": status,
        "checked_at": _stamp(clock),
        "source": source,
        "reason": reason,
        "value": value,
    }


async def _call(tool: Tool, fields: dict[str, Any]) -> dict[str, Any] | None:
    """Invoke one granted tool; any miss becomes None so the check can go BLIND."""
    try:
        payload = tool.spec.input_model.model_validate(fields)
        out = await tool(payload)
    except (DataStale, DataBlind, PumpgrokError, ValidationError, ValueError, TypeError):
        return None
    dumped = out.model_dump(mode="json")
    return dumped if isinstance(dumped, dict) else None


def _open_positions(store: LedgerStore, clock: Clock) -> list[dict[str, str]]:
    state = fold_current_state(store, clock)
    rows: list[dict[str, str]] = []
    for position in state.positions.values():
        if position.token_units <= 0:
            continue
        rows.append(
            {
                "ticket_id": position.ticket_id,
                "mint": position.mint,
                "creator": position.creator,
                "opened_ts_utc": position.opened_ts_utc,
            }
        )
    rows.sort(key=lambda row: (row["ticket_id"], row["mint"]))
    return rows


def _prior_snapshots(store: LedgerStore) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for event in store.read(types=["JournalNote"], limit=None):
        payload = event.get("payload") or {}
        if payload.get("note_kind") != "safety_report":
            continue
        try:
            body = json.loads(str(payload.get("text", "")))
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        if not isinstance(body, dict) or body.get("watch") != "rug":
            continue
        mint = body.get("mint")
        if isinstance(mint, str) and mint:
            latest[mint] = body
    return latest


def _alert_text(
    ticket_id: str,
    red_flag: str,
    evidence: str,
    action: RecommendedAction,
) -> str:
    ticket = ticket_id or "UNKNOWN"
    return (
        f"POSITION / TICKET-ID: {ticket}\n"
        f"Red Flag: {red_flag}\n"
        f"Evidence: {evidence}\n"
        f"Recommended Action: {action}"
    )


def _curve_account(mint: str) -> str | None:
    try:
        return bonding_curve_pda(mint)
    except ValueError:
        return None


def _authority_checks(
    auth: dict[str, Any] | None,
    prior: dict[str, Any] | None,
    clock: Clock,
) -> list[dict[str, Any]]:
    if auth is None:
        return [
            _check("mint_authority", "blind", clock, "mint authority unreadable"),
            _check("freeze_authority", "blind", clock, "freeze authority unreadable"),
            _check("authority_change", "blind", clock, "authority snapshot unreadable"),
        ]
    mint_row = check_mint_authority(auth)
    freeze_row = check_freeze_authority(auth)
    rows = [
        _check(
            "mint_authority",
            "fail" if mint_row.status == "fail" else "pass",
            clock,
            mint_row.reason,
            value=mint_row.value,
        ),
        _check(
            "freeze_authority",
            "fail" if freeze_row.status == "fail" else "pass",
            clock,
            freeze_row.reason,
            value=freeze_row.value,
        ),
    ]
    if prior is None:
        rows.append(
            _check(
                "authority_change",
                "pass",
                clock,
                "no prior watch snapshot; live authorities recorded",
            )
        )
        return rows
    changed = prior.get("mint_authority") != auth.get("mint_authority") or prior.get(
        "freeze_authority"
    ) != auth.get("freeze_authority")
    rows.append(
        _check(
            "authority_change",
            "fail" if changed else "pass",
            clock,
            "mint or freeze authority changed after entry"
            if changed
            else "mint and freeze authorities unchanged since last watch",
        )
    )
    return rows


def _mint_event_check(
    meta: dict[str, Any] | None,
    prior: dict[str, Any] | None,
    clock: Clock,
) -> dict[str, Any]:
    if meta is None:
        return _check("mint_event", "blind", clock, "token supply unreadable")
    supply = str(meta.get("supply", ""))
    if prior is None:
        return _check(
            "mint_event",
            "pass",
            clock,
            "no prior watch snapshot; live supply recorded",
            value=supply,
        )
    prior_supply = str(prior.get("supply", ""))
    try:
        increased = int(supply) > int(prior_supply)
    except ValueError:
        return _check("mint_event", "blind", clock, "token supply unreadable")
    return _check(
        "mint_event",
        "fail" if increased else "pass",
        clock,
        "token supply increased after entry" if increased else "token supply unchanged",
        value=supply,
    )


def _lp_checks(
    lp: dict[str, Any] | None,
    liquidity: dict[str, Any] | None,
    price: dict[str, Any] | None,
    prior: dict[str, Any] | None,
    clock: Clock,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if lp is None or price is None or liquidity is None:
        rows.append(_check("lp_status", "blind", clock, "curve or liquidity unreadable"))
        rows.append(_check("lp_removal", "blind", clock, "curve reserves unreadable"))
        return rows
    stage = str(lp.get("stage", "unknown"))
    graduated = bool(
        lp.get("curve_complete") or price.get("graduated") or liquidity.get("graduated")
    )
    if stage == "unknown":
        rows.append(_check("lp_status", "blind", clock, "liquidity stage could not be determined"))
    elif graduated:
        lock_known = lp.get("lp_locked_pct") is not None or lp.get("lp_burned_pct") is not None
        rows.append(
            _check(
                "lp_status",
                "fail" if not lock_known else "warn",
                clock,
                "curve graduated; LP lock state is unwired"
                if not lock_known
                else "curve graduated",
                value=stage,
            )
        )
    else:
        rows.append(
            _check("lp_status", "pass", clock, "token still on the bonding curve", value=stage)
        )
    current_liq = int(liquidity.get("liquidity_lamports", 0))
    if prior is None:
        rows.append(
            _check(
                "lp_removal",
                "pass",
                clock,
                "no prior watch snapshot; live liquidity recorded",
                value=current_liq,
            )
        )
        return rows
    prior_liq = int(prior.get("liquidity_lamports", 0) or 0)
    dropped = prior_liq > 0 and Decimal(current_liq) < Decimal(prior_liq) * (
        Decimal(1) - _LIQUIDITY_DROP_FRACTION
    )
    unlocked = bool(prior.get("stage") == "bonding_curve" and graduated)
    flagged = dropped or unlocked
    rows.append(
        _check(
            "lp_removal",
            "fail" if flagged else "pass",
            clock,
            "LP removed, unlocked, or curve graduated after entry"
            if flagged
            else "curve liquidity unchanged within the drop threshold",
            value=current_liq,
        )
    )
    return rows


def _holder_checks(
    top: dict[str, Any] | None,
    prior: dict[str, Any] | None,
    creator: str,
    thresholds: SafetyThresholds,
    clock: Clock,
) -> list[dict[str, Any]]:
    if top is None:
        return [
            _check("top_holders", "blind", clock, "holder sample unreadable"),
            _check("insider_sell", "blind", clock, "holder sample unreadable"),
        ]
    concentration = check_top10_concentration(top, thresholds)
    rows = [
        _check(
            "top_holders",
            concentration.status if concentration.status != "warn" else "pass",
            clock,
            concentration.reason,
            value=concentration.value,
        )
    ]
    holders = top.get("holders") or []
    if prior is None:
        rows.append(
            _check(
                "insider_sell",
                "pass",
                clock,
                "no prior watch snapshot; live holder sample recorded",
            )
        )
        return rows
    prior_holders = {
        str(row.get("address")): Decimal(str(row.get("share", "0")))
        for row in (prior.get("holders") or [])
        if isinstance(row, dict)
    }
    sold = False
    insider = False
    for row in holders:
        if not isinstance(row, dict):
            continue
        address = str(row.get("address", ""))
        share = Decimal(str(row.get("share", "0")))
        previous = prior_holders.get(address)
        if previous is None:
            continue
        if previous - share >= _HOLDER_DROP_SHARE:
            sold = True
            if creator and address == creator:
                insider = True
    if creator:
        prior_creator = prior_holders.get(creator)
        current_creator = next(
            (
                Decimal(str(row.get("share", "0")))
                for row in holders
                if isinstance(row, dict) and str(row.get("address")) == creator
            ),
            Decimal(0),
        )
        if prior_creator is not None and prior_creator - current_creator >= _HOLDER_DROP_SHARE:
            insider = True
            sold = True
    rows.append(
        _check(
            "insider_sell",
            "fail" if sold else "pass",
            clock,
            "large top-holder or insider sell after entry" if sold else "no large holder sell",
            value=insider,
        )
    )
    return rows


def _extension_checks(
    meta: dict[str, Any] | None,
    prior: dict[str, Any] | None,
    clock: Clock,
) -> list[dict[str, Any]]:
    if meta is None:
        return [
            _check("token2022_extensions", "blind", clock, "mint metadata unreadable"),
            _check("transfer_tax", "blind", clock, "mint metadata unreadable"),
            _check("suspicious_program", "blind", clock, "mint program unreadable"),
        ]
    ext_row = check_token2022_extensions(meta)
    extensions = [str(item) for item in (meta.get("extensions") or [])]
    tax = "transferFeeConfig" in extensions
    suspicious = bool(_SUSPICIOUS_EXTENSIONS.intersection(extensions))
    program = str(meta.get("program", ""))
    if program not in {"spl-token", "token-2022"}:
        suspicious = True
    changed = False
    if prior is not None:
        changed = (
            list(prior.get("extensions") or []) != extensions or prior.get("program") != program
        )
    rows = [
        _check(
            "token2022_extensions",
            "fail" if changed or ext_row.status == "warn" else "pass",
            clock,
            "Token-2022 extensions changed after entry" if changed else ext_row.reason,
            value=extensions,
        ),
        _check(
            "transfer_tax",
            "fail" if tax else "pass",
            clock,
            "transfer-fee extension present" if tax else "no transfer-fee extension",
            value=tax,
        ),
        _check(
            "suspicious_program",
            "fail" if suspicious or changed else "pass",
            clock,
            "suspicious program or extension interaction"
            if suspicious or changed
            else "token program and extensions look ordinary",
            value=program,
        ),
    ]
    return rows


def _verdict(checks: list[dict[str, Any]]) -> WatchVerdict:
    if any(row["status"] == "fail" for row in checks):
        return "RED_FLAG"
    if any(row["status"] == "blind" for row in checks):
        return "BLIND"
    return "CLEAN"


def _action(verdict: WatchVerdict, checks: list[dict[str, Any]]) -> RecommendedAction:
    if verdict == "BLIND":
        return "Escalate"
    failed = {row["id"] for row in checks if row["status"] == "fail"}
    emergency = {
        "lp_removal",
        "lp_status",
        "mint_event",
        "mint_authority",
        "freeze_authority",
        "authority_change",
        "insider_sell",
    }
    if failed & emergency:
        return "Emergency Exit"
    if failed:
        return "Escalate"
    return "Watch"


def _snapshot(
    *,
    mint: str,
    ticket_id: str,
    auth: dict[str, Any] | None,
    meta: dict[str, Any] | None,
    top: dict[str, Any] | None,
    lp: dict[str, Any] | None,
    liquidity: dict[str, Any] | None,
) -> dict[str, Any]:
    holders = []
    if top is not None:
        for row in (top.get("holders") or [])[:5]:
            if isinstance(row, dict):
                holders.append(
                    {
                        "address": row.get("address"),
                        "share": str(row.get("share", "0")),
                    }
                )
    return {
        "watch": "rug",
        "mint": mint,
        "ticket_id": ticket_id,
        "mint_authority": None if auth is None else auth.get("mint_authority"),
        "freeze_authority": None if auth is None else auth.get("freeze_authority"),
        "supply": None if meta is None else meta.get("supply"),
        "extensions": [] if meta is None else list(meta.get("extensions") or []),
        "program": None if meta is None else meta.get("program"),
        "stage": None if lp is None else lp.get("stage"),
        "liquidity_lamports": None if liquidity is None else liquidity.get("liquidity_lamports"),
        "holders": holders,
    }


async def _emit_snapshot(emit: Tool, snapshot: dict[str, Any]) -> None:
    ticket = str(snapshot.get("ticket_id") or "watch")[:64]
    await _call(
        emit,
        {
            "kind": "journal_note",
            "note_kind": "safety_report",
            "task_id": ticket,
            "payload": snapshot,
        },
    )


async def _emit_alert(emit: Tool, detail: str) -> int | None:
    out = await _call(
        emit,
        {"kind": "escalation", "payload": {"kind": "rug_flag", "detail": detail}},
    )
    if out is None:
        return None
    seq = out.get("seq")
    return int(seq) if isinstance(seq, int) else None


async def _watch_one(
    position: dict[str, str],
    tools: Mapping[str, Tool],
    prior: dict[str, Any] | None,
    thresholds: SafetyThresholds,
    clock: Clock,
) -> dict[str, Any]:
    mint = position["mint"]
    ticket_id = position["ticket_id"]
    curve = _curve_account(mint)
    curve_fields = {"mint": mint, "curve_account": curve} if curve else None
    auth = await _call(tools["onchain.authorities"], {"mint": mint})
    meta = await _call(tools["onchain.token_metadata"], {"mint": mint})
    top = await _call(tools["onchain.top_holders"], {"mint": mint})
    lp = await _call(tools["onchain.lp_status"], curve_fields) if curve_fields else None
    price = await _call(tools["market.price"], curve_fields) if curve_fields else None
    liquidity = await _call(tools["market.liquidity"], curve_fields) if curve_fields else None
    checks = [
        *_authority_checks(auth, prior, clock),
        _mint_event_check(meta, prior, clock),
        *_lp_checks(lp, liquidity, price, prior, clock),
        *_holder_checks(top, prior, position.get("creator", ""), thresholds, clock),
        *_extension_checks(meta, prior, clock),
        _check(
            "market_price",
            "blind" if price is None else "pass",
            clock,
            "curve price unreadable" if price is None else "curve price readable",
            value=None if price is None else str(price.get("price")),
        ),
    ]
    verdict = _verdict(checks)
    snapshot = _snapshot(
        mint=mint,
        ticket_id=ticket_id,
        auth=auth,
        meta=meta,
        top=top,
        lp=lp,
        liquidity=liquidity,
    )
    await _emit_snapshot(tools["desk.event_emit"], snapshot)
    alert = None
    escalation_seq = None
    if verdict != "CLEAN":
        action = _action(verdict, checks)
        failed = [row["reason"] for row in checks if row["status"] in {"fail", "blind"}]
        evidence = "; ".join(
            f"{row['id']}@{row['checked_at']} source={row['source']}"
            for row in checks
            if row["status"] in {"fail", "blind"}
        )
        flag = "BLIND/DataStale: live data missing" if verdict == "BLIND" else "; ".join(failed)
        alert = {
            "position_ticket": f"POSITION / TICKET-ID: {ticket_id or 'UNKNOWN'}",
            "red_flag": flag,
            "evidence": evidence,
            "recommended_action": action,
            "text": _alert_text(ticket_id, flag, evidence, action),
        }
        escalation_seq = await _emit_alert(tools["desk.event_emit"], alert["text"])
        if escalation_seq is None:
            checks.append(
                _check(
                    "event_emit",
                    "blind",
                    clock,
                    "escalation could not be appended",
                    source="ledger",
                )
            )
    return {
        "ticket_id": ticket_id,
        "mint": mint,
        "opened_ts_utc": position.get("opened_ts_utc", ""),
        "checks": checks,
        "verdict": verdict,
        "alert": alert,
        "escalation_seq": escalation_seq,
    }


async def run_rug_watch(
    *,
    tools: Mapping[str, Tool],
    store: LedgerStore,
    clock: Clock,
    thresholds: SafetyThresholds | None = None,
) -> dict[str, Any]:
    """Watch every open paper position. Empty books exit with a clean envelope."""
    missing = [name for name in WATCH_TOOLS if name not in tools]
    if missing:
        raise PumpgrokError(f"rug watch missing tools: {missing}")
    active = thresholds if thresholds is not None else SafetyThresholds()
    positions = _open_positions(store, clock)
    if not positions:
        return {
            "ok": True,
            "status": "no_open_positions",
            "verb": "rug watch",
            "seat": _SEAT,
            "message": "no open paper positions",
            "positions": [],
        }
    prior = _prior_snapshots(store)
    results = [
        await _watch_one(position, tools, prior.get(position["mint"]), active, clock)
        for position in positions
    ]
    if any(row["verdict"] == "RED_FLAG" for row in results):
        status = "red_flag"
    elif any(row["verdict"] == "BLIND" for row in results):
        status = "blind"
    else:
        status = "ok"
    return {
        "ok": status == "ok",
        "status": status,
        "verb": "rug watch",
        "seat": _SEAT,
        "positions": results,
    }
