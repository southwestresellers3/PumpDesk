# PumpDesk 2.0: requirements

Every requirement has a measurable acceptance check. Targets are engineering
measurements on named machines and fixtures, never trading results.

## Baseline (P1)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-BASE-01 | Measure the Python desk's L1 to L3 latency | BASELINE.md with p50, p99, p99.9, machine, Python version and fixture; script committed |
| P2-BASE-02 | Record the architecture decisions | ADRs 0005 to 0009, each with what would reverse it |
| P2-BASE-03 | Record the owner's decisions | DECISIONS.md, with the date |
| P2-BASE-04 | Draft the scope amendment | Draft exists; no rule file changed by an agent |

## Build (P2)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-BLD-01 | One command builds and tests Python, Elixir, Erlang and Rust | `make check` covers all four and fails if any fails |
| P2-BLD-02 | Pinned toolchains and locked dependencies | Versions pinned in the repository; `mix.lock`, `Cargo.lock`, `uv.lock` committed |
| P2-BLD-03 | Dependency audit for the new ecosystems | Hex and Cargo audits run in CI and block on a high finding |

## Core (P3)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-CORE-01 | Curve fill and fee maths in Rust, integers only | A lint forbids floating point in the core |
| P2-CORE-02 | Parity with Python | 0 differences over the replay fixtures and at least 1,000,000 generated inputs per function |
| P2-CORE-05 | Versioned local interface | OpenAPI file merged before handlers; contract tests pass |
| P2-CORE-06 | Risk checks in the core | Every RiskEngine refusal reason reproduced by a fixture test |
| P2-CORE-07 | Ledger fold in the core | Folding the smoke-10m ledger gives the Python state |
| P2-CORE-08 | Replay hashes unchanged | smoke-10m and trading-smoke equal the pins, twice in a row |
| P2-CORE-10 | Bounded tick window | Decide time does not grow with run length: last-quarter median within 1.2x of the first on soak-3d |

## Desk runtime (P4, P8)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-HOST-01 | Supervision tree for seats, feeds, bus, recorder | A seat crash restarts that seat only |
| P2-HOST-05 | Core crash recovery | 100 kills during a soak; no lost or duplicated row; same final hash |
| P2-HOST-06 | Latches carried over | KILL, FLOOR HALTED, BLIND and single-send tests pass, including across a restart |
| P2-HOST-07 | Health and metrics contracts kept | `/healthz`, `/readyz`, `/metrics` match today's schema tests |
| P2-HOST-08 | Clock rule kept | A test bars wall-clock reads in decision modules and the core |
| P2-HOST-09 | Cutover by evidence | 14 days side by side; every report difference explained |

## Dashboard (P5)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-WEB-01 | Subdomain per user from one wildcard record and certificate | Sign-up yields a working host with no DNS change |
| P2-WEB-02 | Passkey sign-in bound to the subdomain | Test: a credential or cookie from one subdomain is refused on another |
| P2-WEB-03 | Desk connects outbound and is paired | An unpaired or wrong-token desk is refused |
| P2-WEB-04 | Signed approvals | The desk rejects an approval or arm record not signed by its user's passkey or not matching the exact ticket or limits |
| P2-WEB-05 | No key ever accepted | Tests reject key or seed shaped input on every form and API field |
| P2-WEB-06 | Observability | Positions, decisions, halts, freshness, latency and ledger head shown; stale data marked |
| P2-WEB-07 | Tenant isolation | Tests show no cross-account read or write |

## Bots (P5)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-BOT-01 | Contract-first agent API | OpenAPI merged before handlers |
| P2-BOT-02 | Least-privilege scopes | No scope can arm, change limits, move funds or post outside the allowlist |
| P2-BOT-03 | Muse and Dots | The same scripted read and paper session passes on both |
| P2-BOT-05 | Discord inside policy | Posts only through `notify.alert` to allowlisted channels |
| P2-BOT-06 | Untrusted input | Bot and Discord text treated as data; injection fixtures refused |

## Data and hedging (P6, P7)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-DATA-01 | Licence note before any paid source | Note names price, allowed use, storage and redistribution terms |
| P2-DATA-02 | Bought data stays out of git | A check fails a commit that adds it |
| P2-DATA-03 | Bought data is never promotion evidence | Grading test rejects it |
| P2-HEDGE-01 | Exposure report | Per position and book: notional, mint, creator wallet, shared dependency |
| P2-HEDGE-02 | Dependency map | Sourced and timestamped per token |
| P2-HEDGE-03 | Tail measures | Expected shortfall and ruin with window, sample size, biases; "insufficient data" below the minimum |
| P2-HEDGE-04 | Feeds | Fail-closed parser and freshness metric; stale input yields BLIND |
| P2-HEDGE-06 | Hedges in paper | Through RISK veto and tickets |
| P2-HEDGE-07 | Effectiveness | Cost and would-have-saved on recorded data; no return claims |

## HFT module (later)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-HFT-01 | Off by default, separately deployed | Not in the default image |
| P2-HFT-02 | User-owned infrastructure | Teardown leaves nothing; no cloud or wallet secret held by the desk |
| P2-HFT-03 | RPC round trip | p99 under 10 ms over 24 h, or the measured figure and why |
| P2-HFT-05 | Shadow first | No send path reachable in shadow mode |
| P2-HFT-06 | Manipulation limits as code | Every limit in RISKS.md section 2 has a test |
| P2-HFT-07 | Kill switch | Stops new intents within one decision cycle |
| P2-HFT-09 | Live only through human gates | Live exits 3 until an approved amendment and the live gate |

## Profit share (design only)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-SHARE-01 | Opt-in design | Off by default; leaving takes one action |
| P2-SHARE-02 | Verifiable private record | Commit before outcome, reveal later |
| P2-SHARE-03 | Fee on realised gains only | High-water mark |
| P2-SHARE-04 | Conflict controls | Leader cannot see follower orders before they fill |
| P2-SHARE-05 | Boundary controls | Followers do not buy in concert |
| P2-SHARE-06 | Legal and policy gate | Written advice and a human-approved amendment before any build |

## Safety across phases

| Id | Requirement | Acceptance |
|---|---|---|
| P2-SAFE-01 | Live refused by default | Exit 3 on every default start, both runtimes |
| P2-SAFE-02 | No keys outside the signer | Guards extended to Elixir, Erlang and Rust sources |
| P2-SAFE-03 | Ownership | Every new path has one owning seat; G-1 passes |
| P2-SAFE-04 | Security review | No open high finding at cutover |
