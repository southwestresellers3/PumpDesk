# PumpDesk 2.0: phased roadmap

Phase numbers are local to this plan. Every phase lands by pull request with the
repository's gates green, replay hash pairs in CHANGELOG.md, a receipt per pull
request, and `run --mode live` still exiting 3.

| Phase | Goal | Depends on |
|---|---|---|
| 2.0-P1 | Decisions and baseline | none |
| 2.0-P2 | Project layout: Mix and Cargo | P1 |
| 2.0-P3 | Rust core with parity | P2 |
| 2.0-P4 | OTP desk | P3 |
| 2.0-P5 | Dashboard and agent API | P4 |
| 2.0-P6 | Data and actuarial tables | P3; a licence note per paid source |
| 2.0-P7 | Hedging seats, paper | P4, P6 |
| 2.0-P8 | Side by side and cutover | P5, P7 |
| 2.0-P9 | Live path in the Rust signer | P8, and a human arm |
| Later | HFT module (shadow); profit-share design | P8; legal advice |

## 2.0-P1 Decisions and baseline

Exit: the Python hot path measured and the script committed (BASELINE.md); ADRs
0005 to 0009; owner decisions recorded (DECISIONS.md); the scope amendment
drafted for the owner.

## 2.0-P2 Project layout

Exit: `elixir/` (desk and hosted service as separate applications) and `rust/`
(workspace: core, services, signer) build and test from `make`; toolchain
versions pinned; CI runs them; smoke-10m and trading-smoke hashes unchanged.

## 2.0-P3 Rust core with parity

Exit: curve and fee maths, the risk checks and the ledger fold in Rust; zero
differences from Python over the replay fixtures and at least 1,000,000
generated inputs per function; same replay hashes; latency table beside
BASELINE.md.

## 2.0-P4 OTP desk

Exit: a ten-seat replay cycle under OTP matches the Python ledger hash; the core
service killed 100 times in a soak loses and duplicates no row; KILL, FLOOR
HALTED, BLIND and single-send tests pass; health and metrics contracts kept.

## 2.0-P5 Dashboard and agent API

Exit: sign-up with a passkey yields a working subdomain; a desk pairs and shows
positions, decisions, halts, data freshness and latency; approvals verified on
the desk; tests show one user cannot read or change another's desk and the
service cannot arm, widen a limit or place an order; Muse and Dots complete the
same read and paper session through the agent API.

## 2.0-P6 Data and actuarial tables

Exit: a licence note per source; bought data kept outside the repository;
survival and rug tables by token age with window, sample size and biases; each
live feed fails closed and shows its freshness.

## 2.0-P7 Hedging seats

Exit: exposure per position and book; expected shortfall and ruin estimates;
hedge candidates scored on recorded data with cost and would-have-saved figures;
every hedge passes RISK; no return claims.

## 2.0-P8 Side by side and cutover

Exit: at least 14 days of paper beside the Python desk on the same feed, every
difference explained; security review with no open high finding; owner approves
the cutover in a pull request.

## 2.0-P9 Live path

Exit: the Rust signer keeps the single-send rule and instruction allowlist with
the same tests as the Python signer; live stays gated by the nine preconditions
and a human arm record.

## Planned features carried into 2.0

- From v5, still open: a second recorded dataset and the first strategy
  comparison (P6); the rest of the live path (P9); sizing and go-live checks,
  which are the owner's; removal of the paper-only halt exemptions before any
  live trading.
- Community: signal log, leaderboard and Discord paper reports (P5); profit
  share stays behind legal advice and a human-approved amendment.
