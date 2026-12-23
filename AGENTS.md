# Repository Rules

Codebase checks are the source of truth. Follow `skills/deterministic-code-quality/SKILL.md` for all code, guardrail, and rule changes.

## Mandatory Loop

1. Model invariants in strict types; never bypass errors with `any`, untyped dicts, or bare suppressions.
2. Keep architectural boundaries in paths and filenames (`client/`, `server/`, `hot-path/`, `shared/`, `adapters/`).
3. Do not write explanatory code comments; only allow shebangs, `SPDX-License-Identifier:`, or links to external issues / upstream dependencies.
4. Turn recurring mistakes into lint, type, or boundary rules instead of growing this file.
5. Do not add TLA+/Lean formal specs until architecture is settled and a critical invariant warrants the cost.
6. Run `bash skills/deterministic-code-quality/scripts/verify_all.sh --repo .` before claiming work is complete.

## Hard Constraints

- Never disable, weaken, or skip failing checks to make a task pass.
- Report missing tools explicitly rather than assuming checks passed.
- Keep markdown rule edits lean; validate with `python3 skills/deterministic-code-quality/scripts/check_markdown_budget.py .`.
