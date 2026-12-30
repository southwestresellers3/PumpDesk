# ADR-0009. Build with Mix and Cargo, and defer Temporal

- **Status:** proposed
- **Date:** 2026-12-30
- **Deciders:** owner

## Context and Problem Statement

The 21 December plan used Bazel, mainly because Rattle is Bazel-native, and
Temporal for durable work. Rattle is gone (ADR-0005). Elixir support in Bazel
is thin.

## Decision Drivers

Contributors should build with the usual tools; fewer servers to operate.

## Considered Options

- Bazel across all languages
- Mix and Cargo behind `make`

## Decision Outcome

Proposed option: Mix and Cargo behind `make`. Temporal is added when a job
needs to survive restarts in a way OTP supervision and the ledger do not cover.

### Positive Consequences

- Standard tools, no extra server.

### Negative Consequences

- No single cross-language build graph.

## Reversal gate

Cross-language builds drift or CI time becomes the bottleneck (P2 onwards); or a
durable job appears that the ledger cannot carry.
