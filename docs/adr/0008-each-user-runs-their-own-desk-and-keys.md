# ADR-0008. Each user runs their own desk and keys

- **Status:** accepted
- **Date:** 2026-12-30
- **Deciders:** owner

## Context and Problem Statement

A dashboard with a subdomain per user could either run users' desks for them or
be a window into desks they run.

## Decision Drivers

Constitution clause 1 (no keys in the desk); custody and licensing risk;
blast radius of a compromised web service.

## Considered Options

- Hosted desks holding users' keys
- Self-run desks, hosted window

## Decision Outcome

Chosen option: self-run desks. The desk connects out to the hosted service. The
service holds no key and no order authority, and the desk verifies each
approval itself.

### Positive Consequences

- A compromised service cannot sign or send.

### Negative Consequences

- Users must run a desk; there is no sign-up-and-trade path.

## Reversal gate

Only with legal advice, the needed licences and a new human-approved
constitution amendment.
