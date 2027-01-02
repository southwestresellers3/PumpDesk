# Paper ticket orders

How SNIPER and EXIT place paper fills for a RISK-cleared desk ticket. This path is paper only. It never signs, never broadcasts, and never opens the live send path.

## Human-only setup

These steps are human-only. Seats do not set tokens, autonomy, or the kill switch.

1. Create per-seat gateway tokens, each at least 32 bytes and all different. Export them as `DESK_GATEWAY_TOKEN_<SHORT>` (for example `DESK_GATEWAY_TOKEN_SNIPER` and `DESK_GATEWAY_TOKEN_EXIT`). The gateway README lists the rest.
2. Start the gateway from the repo root:

```bash
make gateway
```

   The process serves `POST /mcp/<short>` on `127.0.0.1:8787` by default. `GET /healthz` is unauthenticated. Live mode is refused.
3. Leave autonomy at `manual-ticket`, or set paper autonomy:

```bash
uv run pumpgrok state autonomy autonomous-paper --by human:<name> --seat desk
```

   `manual-ticket` still requires an unconsumed human approval recorded for that ticket. `autonomous-paper` lets the risk engine mint its own `autonomous_paper` approval. Live mode ignores the ledger and stays `manual-ticket`.
4. Allocate a ticket:

```bash
uv run pumpgrok ticket create --mint <mint>
```

## SNIPER paper BUY

SNIPER holds `exec.place`. POST JSON-RPC to `/mcp/sniper` with `Authorization: Bearer $DESK_GATEWAY_TOKEN_SNIPER`.

`tools/call` name `exec_place` arguments:

- `ticket_id` (`SOL-YYYYMMDD-NNN`)
- `mint`
- `side`: `buy`
- `size_lamports`
- `max_slippage_bps` (the adapter caps this at the engine limit of 300)
- `decision_id` (ULID, one per attempt)
- `approval_id` (`apr-` plus a ULID). Under `autonomous-paper` the engine mints the approval it consumes; the field is still required by the tool schema.

The fill is priced from live RPC: bonding-curve virtual reserves while the curve is open, or the canonical PumpSwap pool vaults after graduation. The row lands in `var/ledger.sqlite`.

## EXIT paper SELL

EXIT holds `exec.place` for sells. POST to `/mcp/exit` with `DESK_GATEWAY_TOKEN_EXIT`. Same ticket fields, `side`: `sell`, and `token_units` (or `size_lamports`). The gateway marks open positions before the order so the mark-freshness check can pass.

## What still refuses

Every existing risk check still runs: max trade and token fraction, max positions, daily-loss halt, slippage cap, kill switch, and liquidity floor. A kill latch at `var/desk/KILLSWITCH` refuses new orders. Missing live reserves refuse with `no_reserves` or `data_unavailable`. A complete curve with no PumpSwap pool still refuses `post_graduation_no_reserves`.

`pumpgrok paper buy` and `pumpgrok paper sell` stay refused. `pumpgrok run --mode live` still exits 3 until a human arm meets the nine live-gate preconditions.
