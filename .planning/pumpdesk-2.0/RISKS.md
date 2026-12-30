# PumpDesk 2.0: risks, limits and open questions

Updated 30 December 2026 for the decisions in DECISIONS.md. Phase names in
sections 2 and 3 (P9a, P9b) are the later modules of ROADMAP.md.

## 1. Risk register

| Id | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| RK-07 | Three new languages raise contributor and review cost | High | Medium | Phase-by-phase migration; each phase leaves a working desk |
| RK-08 | Money semantics cross a process boundary | Medium | High | Versioned contract, integers only, parity tests (P2-CORE-02, P2-CORE-05) |
| RK-10 | Paid data licences forbid the planned use | Medium | Medium | Licence note before any source (P2-DATA-01) |
| RK-11 | HFT activity drifts into prohibited behaviour | Medium | Severe | Section 2 limits as tests; shadow mode first; human amendment gate |
| RK-12 | Profit share is a regulated financial service | High | Severe | Section 3 gate: legal advice before any build |
| RK-14 | Sub-10 ms RPC round trip read as faster trading results | Medium | Medium | Report send and land latency side by side; no return claims |
| RK-15 | The hosted service becomes a way into users' desks | Medium | Severe | The desk verifies every approval itself; the service holds no key or order authority (P2-WEB-04, P2-WEB-07) |
| RK-16 | Hosting other people's trading is treated as a financial service | Medium | Severe | Self-custody design (ADR-0008); legal advice before outside users |
| RK-17 | A rewrite of a losing strategy set stays losing | High | High | The paper record decides promotion as today; actuarial tables to find out why |

The 21 December register also had RK-01 to RK-06 (Rattle and Bazel), RK-09
(Temporal) and RK-13 (waiting for v5). The owner's decisions of 30 December and
ADR-0009 retire them; see git history.

## 2. HFT module: manipulation limits and live gate

These limits extend `docs/RISK_POLICY.md` section 4 for the HFT module. Each
becomes a test (P2-HFT-06). None of them can be relaxed by config.

1. No front-running or sandwiching of anyone: no trade placed because of
   another party's pending or in-flight transaction, the desk's own followers
   and users included.
2. No reading of other parties' pending transactions to trade around them,
   through any private relay, bundle service or block engine.
3. No launch-bundle or block-engine bundle participation (RISK_POLICY 4.1,
   "Insider or bundle participation").
4. No order whose purpose is volume, candles or holder count; no self-trading
   across the operator's wallets (wash trading).
5. No spoofing or layering: every order is meant to fill; no resting-order
   tricks on any venue that has them.
6. Segregation: the HFT module never sees follower, ticket or approval flow
   from the rest of the desk before it is public (RISK_POLICY 4.1,
   "Front-running of desk-adjacent flow").
7. Per-token and per-minute send caps, set by RISK in version-controlled
   config.
8. Kill, FLOOR HALTED and BLIND stop new HFT intents within one decision cycle.

Live gate. Today's constitution caps an arm record at 1.0 SOL notional and 168
hours (clause 2) and makes every send single-send with no auto-retry (clause
3). A high-frequency module that sends often needs those clauses read for
throughput, or amended. This plan does not decide that. Before any live HFT
send: the owner reviews a drafted amendment, a human approves it in a pull
request (RISK cannot approve its own work, G-2), the nine live preconditions
hold, and a human creates the arm record.

## 3. Strategy-leader profit share: gates

The design follows `docs/ROADMAP.md` section 3.1 (Under review). Under today's
policy several parts would breach `docs/RISK_POLICY.md` 4.1 as written:

- relaying a leader's trades to followers is "signalling an intent to buy in
  concert" (coordinated buying);
- a bot posting leader signals in Discord is social posting and, for a token
  held, shilling;
- a leader who sees follower flow could trade ahead of it.

So the build needs, in this order: written legal advice for each jurisdiction
the programme serves (for example Australian financial services and managed
investment scheme rules, United States investment adviser and commodity
trading advisor rules), terms of service drafted by counsel, and a
human-approved amendment to RISK_POLICY 4.1 and the constitution that states
the narrow exception and its controls. Accepted terms do not replace a licence
where one is required. Custody does not change: followers keep their own
wallets and approve their own trades, and the desk never logs in to anyone's
account (clause 1).

What P9b produces before those gates: the design, the terms brief for counsel
and the drafted amendment. What it does not produce: fee collection, signal
relay or onboarding.

## 4. Open questions for the owner

| Id | Question | Plan default if unanswered |
|---|---|---|
| Q1 | Start 2.0 now beside v5, or after v5 closes? | ANSWERED 2026-12-30 by the owner: now (replaces the 21 December answer) |
| Q2 | Rattle for the core? | ANSWERED 2026-12-30 by the owner: no, Rust |
| Q3 | How does the host call the core? | Local interface, NIF only if measured need (proposed, ADR-0007) |
| Q4 | Version naming: product "PumpDesk 2.0" versus package 0.1.0 and internal milestones v2 to v5 | Package becomes 2.0.0 at M2 cutover; internal milestone named v6 |
| Q5 | Which jurisdictions would the profit-share programme serve, and who is legal counsel? | P9b stays design-only |
| Q6 | Which paid data sources and budget for the hedging layer? | Free sources first; paid only with a licence note |
| Q7 | Temporal? | Deferred until a job needs it (proposed, ADR-0009) |
| Q8 | Do the ten LLM seats stay Python (behind a Port or HTTP) or move to Elixir? | Stay Python through M2 |
| Q9 | Which RPC provider and AWS region would the HFT template target first? | Measure two providers in two regions in P9a |
