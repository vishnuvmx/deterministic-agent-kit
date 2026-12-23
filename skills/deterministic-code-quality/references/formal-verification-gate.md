# Formal Verification Gate

Formal verification (TLA+, Lean, Alloy, Kani, Dafny) makes AI-assisted verification high-leverage because models lower the cost of writing specs and proofs. Applying it too early locks in the wrong design.

## Decision Matrix

| Signal | Action |
| :--- | :--- |
| Product direction, API shape, or data model is still changing weekly | **Defer.** Use strict types, lint rules, and fast property/unit tests. |
| Failure is easily reversible with low blast radius (UI tweak, formatting, glue code) | **Defer.** Rely on static typing and integration tests. |
| Architecture and boundaries are stable, core flows are settled | **Candidate.** Audit critical invariants below. |
| Critical invariant has high failure cost (money, auth/security, distributed consensus, lock-free queues, irreversible migrations) | **Adopt.** Model the invariant explicitly and gate CI on verification. |

## Required Preconditions Before Introducing TLA+ or Lean

All four must hold:

1. Component boundaries are fixed and enforced in directory structure.
2. Domain invariants are already expressed in strict runtime/compile-time types.
3. Standard unit, integration, and property-based tests pass reliably.
4. You can state the single invariant or safety/liveness property being proven in one sentence.

## Minimal Rollout Sequence

1. Scope to **one** high-risk module or protocol (never the whole app).
2. Store specs beside the owning boundary (for example `specs/<module>.tla` or `specs/<module>.lean`).
3. Pair the formal model with executable conformance tests or model-based trace checks so implementation and spec cannot drift.
4. Run the verifier inside isolated CI / cloud VMs, not as a blocking local editor hook.
5. Re-evaluate the spec only when the settled invariant changes; delete obsolete specs immediately.
