"""On-demand live price source for gateway paper ticket fills.

Unlike :class:`~pumpgrok.datafeed.price.LivePriceSource`, this source reads
Solana RPC at ``curve()`` time. Open bonding curves price from virtual
reserves. Completed curves price from the canonical PumpSwap pool. Missing
or undecodable accounts return None so the adapter fails closed.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from pumpgrok.datafeed.pumpswap import (
    PumpSwapDecodeError,
    bonding_curve_pda,
    canonical_pumpswap_pool_pda,
    decode_account_bytes,
    decode_curve_prefix,
    decode_pool_vaults,
    token_account_amount,
)
from pumpgrok.execution.paper_adapter.models import CurveSnapshot
from pumpgrok.replay.clock import Clock
from pumpgrok.tools.onchain.rpc import RpcClient, RpcError

log = logging.getLogger(__name__)

LIVE_SOURCE = "rpc"
PUMPSWAP_VENUE = "pumpswap"
CURVE_VENUE = "curve"


class OnDemandLivePriceSource:
    """RPC-backed paper price source bound by identity in the paper factory."""

    def __init__(self, rpc: RpcClient, clock: Clock) -> None:
        self._rpc = rpc
        self._clock = clock
        self._observer: Callable[[CurveSnapshot], None] | None = None
        self.observer_failures = 0

    def set_observer(self, observer: Callable[[CurveSnapshot], None] | None) -> None:
        """Install a synchronous observer of each snapshot ``curve()`` returns."""
        if observer is not None and not callable(observer):
            raise TypeError("observer must be callable or None")
        self._observer = observer

    async def curve(self, mint: str) -> CurveSnapshot | None:
        """Latest live snapshot for ``mint``, or None when pricing is unavailable."""
        try:
            snapshot = await self._read(mint)
        except (RpcError, PumpSwapDecodeError, ValueError, TypeError, KeyError):
            log.info("on-demand price read failed mint=%s", mint)
            return None
        if snapshot is None:
            return None
        if self._observer is not None:
            try:
                self._observer(snapshot)
            except Exception:
                self.observer_failures += 1
                log.exception("live price observer failed; admission unchanged")
        return snapshot

    async def _read(self, mint: str) -> CurveSnapshot | None:
        curve_state = await self._curve_state(mint)
        if curve_state is not None and not curve_state[2]:
            s_lamports, t_units, _complete = curve_state
            return self._snapshot(mint, s_lamports, t_units, complete=False, venue=CURVE_VENUE)
        pool = await self._pumpswap_reserves(mint)
        if pool is None:
            return None
        s_lamports, t_units = pool
        return self._snapshot(mint, s_lamports, t_units, complete=True, venue=PUMPSWAP_VENUE)

    async def _curve_state(self, mint: str) -> tuple[int, int, bool] | None:
        account = bonding_curve_pda(mint)
        result = await self._rpc.call("getAccountInfo", [account, {"encoding": "base64"}])
        value = _account_value(result)
        if value is None:
            return None
        return decode_curve_prefix(decode_account_bytes(value))

    async def _pumpswap_reserves(self, mint: str) -> tuple[int, int] | None:
        pool_account = canonical_pumpswap_pool_pda(mint)
        result = await self._rpc.call("getAccountInfo", [pool_account, {"encoding": "base64"}])
        value = _account_value(result)
        if value is None:
            return None
        base_vault, quote_vault, virtual_quote = decode_pool_vaults(
            decode_account_bytes(value), mint=mint
        )
        t_units = await self._vault_amount(base_vault)
        quote_units = await self._vault_amount(quote_vault)
        s_lamports = quote_units + virtual_quote
        if s_lamports <= 0 or t_units <= 0:
            return None
        return s_lamports, t_units

    async def _vault_amount(self, vault: str) -> int:
        result = await self._rpc.call("getAccountInfo", [vault, {"encoding": "jsonParsed"}])
        value = _account_value(result)
        if value is None:
            raise PumpSwapDecodeError("vault account is missing")
        return token_account_amount(value)

    def _snapshot(
        self,
        mint: str,
        s_lamports: int,
        t_units: int,
        *,
        complete: bool,
        venue: str,
    ) -> CurveSnapshot:
        return CurveSnapshot(
            mint=mint,
            s_lamports=s_lamports,
            t_units=t_units,
            complete=complete,
            source=LIVE_SOURCE,
            venue="pumpswap" if venue == PUMPSWAP_VENUE else "curve",
            ts=None,
        )


def _account_value(result: Any) -> dict[str, Any] | None:
    if not isinstance(result, dict):
        return None
    value = result.get("value")
    if value is None:
        return None
    if not isinstance(value, dict):
        raise PumpSwapDecodeError("account value is not an object")
    return value
