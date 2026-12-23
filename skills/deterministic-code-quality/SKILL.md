---
name: deterministic-code-quality
description: >-
  Enforces deterministic, model-agnostic code quality guardrails based on Lauren Tan's
  "hardened environment" approach: strict types for invariants, lint rules for recurring
  mistakes, architectural boundaries in file paths, banning non-link comments, lean markdown
  rules, isolated verification runs, and deferring formal verification until systems mature.
  Use when writing, refactoring, reviewing, or scaffolding code, configuring agent guardrails,
  fixing recurring AI mistakes, or setting up repo verification.
---

# Deterministic Code Quality

Treat the repository as memory. Do not rely on prompt memory, manual PR review, or markdown prose to prevent bad code. Enforce invariants with compilers, linters, path layouts, and runnable scripts that exit non-zero on violations.

## Execution Protocol

Follow these steps for non-trivial code changes or repo hardening tasks. For small edits, run `--changed-only` so unrelated legacy files do not block you.

1. **Inspect existing guardrails first**
   Check for `tsconfig.json`, `pyproject.toml`, `ruff.toml`, `eslint.config.*`, `boundaries.config.json`, `AGENTS.md`, and CI workflows. Reuse the repository's existing runner before adding new tooling.

2. **Encode invariants in strict types before writing logic**
   - Model domain rules, states, and units with strict types (branded/newtype IDs, discriminated unions, frozen/readonly structs, exhaustive matches, non-null defaults).
   - Never use `any`, untyped dicts, bare `object`, broad casts, or `type: ignore` / `@ts-ignore` to silence type errors.
   - Make illegal states unrepresentable so the compiler rejects bugs deterministically.

3. **Place architectural context in paths and filenames**
   - Separate responsibilities by folder and extension (for example: `client/`, `server/`, `hot-path/`, `domain/`, `adapters/`, `*.client.ts`, `*.server.ts`).
   - Do not import across forbidden boundaries; update `boundaries.config.json` (or ESLint/import-linter rules) whenever you introduce a new boundary.
   - See [Hardening Playbook](./references/hardening-playbook.md) for layout and rule recipes.

4. **Implement without explanatory code comments**
   - Do not write inline or block comments to explain logic, justify shortcuts, leave TODOs, or excuse workarounds.
   - Fix root causes instead of adding suppression comments (`eslint-disable`, `noqa`, `type: ignore`, `@ts-ignore`, `nolint`).
   - Only allow comments that are required interpreter headers (`#!`), `SPDX-License-Identifier:`, or explicit links to external issues or upstream dependencies (`https://...`, `issue #123`, `GH-123`, `upstream: <ref>`).

5. **Run deterministic verification in an isolated environment**
   - Execute [verify_all.sh](./scripts/verify_all.sh) with `--changed-only` for targeted edits, or full-repo mode in CI / PR checks.
   - Pass `--artifact <path>` when you need a saved proof report (checks executed, exit code, skipped tools, diff stat) instead of a chat summary.
   - Prefer isolated agent environments, containers, or CI VMs for heavy suites; see [github-verify.yml](./templates/github-verify.yml).
   - When a check fails, fix the code or type definition and re-run until exit code is `0`. Never weaken or bypass a failing check to pass.

6. **Promote recurring mistakes into deterministic rules**
   - Whenever the same mistake occurs twice across sessions or models, do not just add prose to `AGENTS.md`.
   - Convert it into a lint rule, strict type constraint, or boundary rule so future agents receive immediate command-line feedback.
   - Use [check_comments.py](./scripts/check_comments.py), [check_boundaries.py](./scripts/check_boundaries.py), and [check_markdown_budget.py](./scripts/check_markdown_budget.py) directly when no native rule exists yet.

7. **Keep markdown rules lean and drift-free**
   - Before editing `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, or `SKILL.md`, ask: can a compiler, linter, or script enforce this instead? If yes, enforce it in code and omit the prose.
   - Keep rule files concise, free of hardcoded local paths, and free of date-stamped temporary notes.
   - Validate edits with [check_markdown_budget.py](./scripts/check_markdown_budget.py).

8. **Defer formal verification until the system matures**
   - Do not introduce TLA+, Lean, or rigid formal specs during early experimentation or unstable product discovery.
   - Only propose formal verification when architecture is settled and a critical concurrency, state-machine, or security invariant justifies the cost.
   - Consult [Formal Verification Gate](./references/formal-verification-gate.md) before writing any formal spec.

## Quick Commands

```bash
bash <skill_dir>/scripts/verify_all.sh --repo .
python3 <skill_dir>/scripts/check_comments.py .
python3 <skill_dir>/scripts/check_boundaries.py --config boundaries.config.json .
python3 <skill_dir>/scripts/check_markdown_budget.py .
```

## Stop Conditions (Never Claim Done Unless All Hold)

- Strict type check passes with zero new suppressions.
- Linter and boundary checks pass with exit code `0`.
- Disallowed code comments check passes with exit code `0`.
- Modified markdown rule/skill files pass budget, frontmatter, and link checks.
- Relevant tests pass in the active or isolated verification environment.
- Any unresolved failure or skipped check (for example missing toolchain) is reported explicitly.
