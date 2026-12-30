# ADR-0005. Write the 2.0 core and services in Rust

- **Status:** accepted
- **Date:** 2026-12-30
- **Deciders:** owner

## Context and Problem Statement

The 21 December plan put a Rattle core behind an Elixir host. Rattle is an
unmaintained research preview for x86-64 Linux. The spike proved the per-trade
size cap's contracts but produced no whole-program verdict.

## Decision Drivers

Money maths must be exact and replayable; the toolchain must build in CI for
contributors; the owner asked for Rust with Actix Web.

## Considered Options

- Rattle core with a Rust fallback (the 21 December plan)
- Rust core

## Decision Outcome

Chosen option: Rust for the core, the services (Actix Web) and the signer.

### Positive Consequences

- One compiled language, a maintained toolchain, no x86-64-only limit.

### Negative Consequences

- No machine-checked proofs; contracts are kept as property and parity tests.

## Reversal gate

Parity with the Python core cannot be reached (P2-CORE-02).
