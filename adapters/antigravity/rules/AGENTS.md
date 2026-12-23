# Deterministic Code Quality Rules

Activate and follow the `deterministic-code-quality` skill for every code, guardrail, or rule change.

1. Enforce invariants in strict types; never bypass errors with `any` or bare suppressions.
2. Put architectural boundaries in file paths and folder names.
3. Do not write explanatory code comments; only allow shebangs, `SPDX-License-Identifier:`, or links to external issues / upstream dependencies.
4. Convert recurring mistakes into lint, type, or boundary rules instead of adding markdown prose.
5. Run deterministic verification before claiming completion and report any skipped check explicitly.
6. Defer formal verification (TLA+, Lean) until architecture is settled and critical invariants justify it.
