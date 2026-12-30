# PumpDesk 2.0: target architecture

A plan. Nothing below is built. Decided and proposed items are told apart in
[DECISIONS.md](DECISIONS.md).

## 1. Shape

```
  Browser ── HTTPS ──> Hosted service (Phoenix LiveView, accounts, passkeys)
                              ^
                              | outbound connection opened by the user's desk
  User's machine:             |
  +---------------------------+---------------------------------------------+
  |  Desk (Erlang/OTP release)                                              |
  |   supervision tree: seats, ticket lifecycle, halts, event bus, recorder |
  |        |  local HTTP / WebSocket                                        |
  |        v                                                                |
  |  Rust services (Actix Web): core (curve, fees, risk, ledger fold,       |
  |  exposure and tail measures), data feeds                                |
  |        |  intents only, never keys                                      |
  |        v                                                                |
  |  desk-signer (Rust, own uid, one key, off by default)                   |
  +-------------------------------------------------------------------------+
  Muse (tools), Dots (chat), Discord (read-only) ──> versioned agent API
```

## 2. Components

### 2.1 Rust core and services

- The core does integer arithmetic only, takes time and randomness from the
  caller, and keeps a bounded tick window per token (BASELINE.md shows why).
- Actix Web serves the local interface: typed extractors, middleware
  (authentication, tracing, limits), WebSockets and streaming for feeds, TLS
  where a call leaves the machine, and its test utilities.
- The interface is written as an OpenAPI contract before the handlers
  (ADR-0003).
- A NIF is built only if the measured local round trip misses a budget, because
  a crash in a NIF takes the whole desk down.

### 2.2 Desk runtime (Erlang/OTP)

- One supervision tree per desk. A failed seat restarts alone.
- Ticket lifecycle, halts and single-send are `gen_statem` machines, proposed in
  Erlang (ADR-0006). Halts that only a human clears keep that rule across
  restarts, so they are rebuilt from the ledger, never held only in memory.
- Market state in ETS; feeds and seats talk over the event bus with the same
  P0 lane for kills and halts as today.
- The ledger stays append-only and hash-chained, one per desk.
- Releases, not live code swapping.

### 2.3 Hosted service (Phoenix)

- LiveView screens, PubSub, Presence and Channels; LiveDashboard and telemetry
  for the operator of the service; Ecto and PostgreSQL for accounts only.
- One wildcard DNS record and certificate for `*.desk.<domain>`. A user picks a
  name at sign-up; the request's host selects the account.
- Origin checks list the wildcard; cookies and passkeys are bound to the exact
  subdomain, so one user's session never reaches another's.
- The user's desk opens the connection out and authenticates with a pairing
  token. No inbound port on the user's machine.
- The service stores accounts and what is needed to show a desk's state. It
  stores no key and no order authority (ADR-0008).

### 2.4 What a user can enter

Risk limits, strategy parameters inside the declared bounds, paper capital,
ticket approvals by ticket id, data source API keys (write-only, stored on the
user's desk), and an arm record inside the existing caps. Approvals and arm
records are signed with the user's passkey and verified by the desk. No field
accepts a private key or seed phrase.

### 2.5 Actuarial hedging

The exposure model, dependency map, feeds and hedge candidates of
`docs/ROADMAP.md` section 2, worked by five new seats:

| Seat | Job | Writes to an exchange |
|---|---|---|
| ACTUARY | survival and rug rates by token age, expected shortfall, ruin | no |
| HEDGER | proposes hedges in paper | no; proposals go through RISK and tickets |
| MAPPER | programs, oracles and venues each position depends on | no |
| SENTINEL | incidents, outages, listing notices | no |
| PEG | stablecoins held as reserve | no |

SNIPER and EXIT stay the only seats that place orders.

### 2.6 Later modules

The HFT module (user-deployed, shadow mode first) and the profit-share design
keep the limits and gates in [RISKS.md](RISKS.md). Where the 21 December text
said Port or Rattle, read the local interface and the Rust core.
