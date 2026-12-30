# PumpDesk 2.0 upgrade plan (adopted 30 December 2026)

Status: phase 1 (decisions and baseline) is under way. No 2.0 code is built.

The first version of this plan was written on 21 December 2026 around a Rattle
core. On 30 December the owner chose Elixir and Phoenix, Erlang/OTP and Rust
with Actix Web, and to start now ([DECISIONS.md](DECISIONS.md)). The old text is
in git history.

## What 2.0 is

| Layer | Today (0.1.0, Python) | 2.0 target |
|---|---|---|
| Core: curve maths, fees, risk, ledger fold, tail measures | Python, integer lamports | Rust |
| Services: core interface, data feeds, signer | Python processes | Rust with Actix Web |
| Desk runtime | asyncio supervisor, ten seats | Erlang/OTP: one supervision tree per desk |
| Dashboard and accounts | text reports | Phoenix LiveView, one subdomain per user |
| Build | `uv` + `make` | Mix and Cargo, `make` as the wrapper |
| Bot access | plugins and CLI | one versioned agent API (Muse, Dots, read-only Discord) |
| Actuarial hedging | not built | exposure model, dependency map, feeds, hedge candidates in paper |
| HFT | not built | optional module, paper and shadow only |
| Strategy-leader profit share | under review | design and terms only, behind legal advice |

## What does not change

- The security constitution and the manipulation boundary bind every phase.
  Proposed scope changes are drafted in
  [../AMENDMENT-2026-12-30.md](../AMENDMENT-2026-12-30.md) and are not in force.
- Live trading stays off by default. `run --mode live` keeps exiting 3 until the
  nine live preconditions hold and a human creates an arm record.
- Replay determinism is the migration oracle: the smoke-10m and trading-smoke
  hashes must come out byte-identical when a component is ported.
- Reports carry no return claims (clause 8).

## Files

| File | Contents |
|---|---|
| [DECISIONS.md](DECISIONS.md) | What the owner decided, and what is only proposed |
| [BASELINE.md](BASELINE.md) | Measured latency of the Python desk |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Target architecture |
| [ROADMAP.md](ROADMAP.md) | Phases, exit criteria |
| [REQUIREMENTS.md](REQUIREMENTS.md) | Requirement ids with acceptance checks |
| [RISKS.md](RISKS.md) | Risk register, HFT limits, profit-share gates |
| [RESEARCH.md](RESEARCH.md) | Facts read on 21 December (the Rattle sections are history) |
