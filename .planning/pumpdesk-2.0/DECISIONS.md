# PumpDesk 2.0: owner decisions

## 30 December 2026

The owner was asked: run the planning tool as it stood, then start phase 1 with
these three choices. The answer was "Yes, start phase 1".

| # | Decision | Effect |
|---|---|---|
| D-1 | Rust replaces the Rattle core planned on 21 December, and work starts now. | Replaces the 21 December sequencing answer (RISKS.md Q1: start after v5 closes). The v5 milestone still has open phases and stays open. |
| D-2 | Each user runs their own desk and keys. The dashboard is a window into it. | The hosted service holds no keys and places no orders (ADR-0008). |
| D-3 | Merge the open Python data pull requests (304 to 306) once builds run again, then freeze the Python. | After that the Python desk changes only for fixes, and serves as the reference the new code is compared with. |

The owner also asked, in the request that started this work, for Elixir and
Phoenix, Erlang/OTP and Rust with Actix Web, a LiveView dashboard with a
subdomain per user, secure input of trading settings, observability over the
whole desk, the planned features finished, new bots, and a paid information
source for actuarial hedging.

## Proposed, not yet decided

These were in the plan document shared with the question and were not asked
about on their own. Each can be reversed by saying so.

| # | Proposal | Where |
|---|---|---|
| O-1 | Ticket lifecycle, halts and single-send written in Erlang as OTP state machines; web and seat code in Elixir | ADR-0006 |
| O-2 | Elixir calls Rust over a local connection; a native (NIF) path only if measured need | ADR-0007 |
| O-3 | Mix and Cargo replace the planned Bazel build; Temporal waits until a job needs it | ADR-0009 |
| O-4 | No live code swapping on the desk | ADR-0006 |
| O-5 | Buy the Bitquery pump.fun history first (free samples, then one month). Buying is the owner's act. | REQUIREMENTS.md P2-DATA |

## Still open

- Which paid source and budget (O-5).
- The dashboard's domain.
- Jurisdictions and legal counsel for the profit-share programme (RISKS.md Q5).
- Whether the ten LLM seats stay Python behind a local service through the OTP
  cutover (RISKS.md Q8; the plan assumes they do).
