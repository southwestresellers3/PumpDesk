# ADR-0007. Call the Rust core over a local interface

- **Status:** proposed
- **Date:** 2026-12-30
- **Deciders:** owner

## Context and Problem Statement

The BEAM host needs the Rust core. A crash inside a NIF ends the whole host.

## Decision Drivers

Fault isolation; one contract for tests; measured speed.

## Considered Options

- NIF (Rustler) as the default
- Local HTTP and WebSocket interface served by Actix Web
- Port over standard input and output

## Decision Outcome

Proposed option: the local Actix Web interface, contract first (ADR-0003). A NIF
is added only where a measured budget is missed, with a parity test.

### Positive Consequences

- A core crash is a restart of one process.

### Negative Consequences

- Each call costs a local round trip, not yet measured. The Python risk check
  takes about 1 ms at the median today (`.planning/pumpdesk-2.0/BASELINE.md`).

## Reversal gate

The measured round trip pushes the risk step over its budget in P3.
