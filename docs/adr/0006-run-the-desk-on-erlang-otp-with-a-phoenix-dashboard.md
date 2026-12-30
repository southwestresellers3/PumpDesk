# ADR-0006. Run the desk on Erlang/OTP with a Phoenix dashboard

- **Status:** proposed (the owner asked for Elixir/Phoenix and Erlang/OTP; the
  split between the two languages is this proposal)
- **Date:** 2026-12-30
- **Deciders:** owner

## Context and Problem Statement

The desk is a long-running set of seats with halts that only a human clears, and
it now needs a web dashboard.

## Decision Drivers

Isolated restarts; latches that survive restarts; live screens; the owner's
choice of stack.

## Considered Options

- Elixir for everything on the BEAM
- Elixir for web and seats, Erlang for the ticket lifecycle, halt latches and
  single-send as `gen_statem` behaviours

## Decision Outcome

Proposed option: the second. Releases are used; live code swapping is not,
because a half-upgraded money system is hard to reason about.

### Positive Consequences

- The safety state machines are small, separate and testable.

### Negative Consequences

- Two BEAM languages to review.

## Reversal gate

The Erlang modules add review cost without catching anything the Elixir tests
would miss after P4: move them to Elixir.
