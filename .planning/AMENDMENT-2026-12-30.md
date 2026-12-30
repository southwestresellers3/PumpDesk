# Draft amendment: web dashboard, several users and bought data

**Status: DRAFT for the owner. Nothing here is in force.** The rules change only
when a human approves a pull request that edits the rule files themselves
(`rules/pumpgrok-team.mdc`, `docs/RISK_POLICY.md`). No agent applies this.

PumpDesk 2.0 (`pumpdesk-2.0/DECISIONS.md`) needs three things that today's scope
rules leave out. No trading limit, no live precondition and no manipulation rule
changes.

## A-1 A web dashboard is in scope

Today: a web dashboard or UI beyond text reports is a non-goal.

Proposed: the desk has a web dashboard for reading its state and entering
settings. It can do nothing the operator CLI could not do for that operator.

## A-2 Several users, one desk each

Today: multi-tenant packaging is a non-goal; the desk is a single-operator tool.

Proposed: a hosted service may serve several users. Each user runs their own
desk and signer. The service relays a user's own input to that user's own desk
and shows that desk's state. It holds no private key, places no order, and can
read and change nothing on a desk without that desk's user.

## A-3 Bought data, for research only

Today: data is self-recorded only (D8, AF-10).

Proposed: a licensed, bought source may be used for research and for the
actuarial tables, after a licence note per source is written (P2-HEDGE-05).

- Bought data is never committed to this public repository and never appears
  in a fixture.
- Bought or backfilled data never counts as promotion evidence. Only recorded,
  complete, long, gap-light data does, as today.
- Feed content stays untrusted data (constitution clause 7).

## A-4 Additions to the constitution

Proposed text to add under clause 1:

> No web form, API, chat surface or hosted service accepts, stores or relays a
> seed phrase, private key or recovery phrase.

Proposed text to add under clause 2:

> An approval or arm record entered through a dashboard counts only when the
> user's own desk has verified that it was signed by that user's registered
> passkey and names the exact ticket or the exact arm limits. The hosted service
> cannot create, extend or widen one.

The existing caps (1.0 SOL notional, 168 hours), the single-send rule, the RISK
veto and the daily loss halt stay as they are.
