# Hardening Playbook

Concise implementation recipes for moving rules out of prompt memory and into deterministic tooling.

## 1. Strict Type Constraints

- **TypeScript**: Start from [tsconfig.strict.json](../templates/tsconfig.strict.json). Enable `strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noImplicitOverride`, `noPropertyAccessFromIndexSignature`, and `noFallthroughCasesInSwitch`. Replace stringly-typed IDs and raw numbers with branded types and discriminated unions.
- **Python**: Start from [pyproject.strict.toml](../templates/pyproject.strict.toml). Enable `mypy --strict` (with `disallow_any_expr` where practical) and `from __future__ import annotations`. Model invariants with frozen dataclasses, `NewType`, `Literal`, and `Final`.
- **Go / Rust**: Prefer domain wrapper types over raw `string`/`int`, exhaustive `switch`/`match` checks, and `golangci-lint` / `clippy` with `-D warnings`.

## 2. Turning Recurring Mistakes into Lint Rules

Follow this escalation loop whenever an agent repeats a mistake:

1. Reproduce the bad pattern in a minimal failing test fixture.
2. Add a deterministic rule (ESLint `no-restricted-imports` / `no-restricted-syntax`, Ruff `TID`/`BLE`/`S`/`ARG` selectors, custom AST rule, or `boundaries.config.json` entry).
3. Verify the rule fails on the fixture and passes on valid code.
4. Remove any redundant prose rule from `AGENTS.md` / `CLAUDE.md` once the lint rule enforces it.

Common high-value agent lint rules:
- Forbid unsafe casts (`as any`, `cast(Any, ...)`), bare `except:`, and silent error swallowing.
- Forbid direct `process.env` / `os.environ` reads outside `config/`.
- Forbid I/O or network clients inside `domain/` and `hot-path/`.
- Forbid suppression directives lacking an external issue URL.

## 3. Architectural Boundaries in Paths and Names

Encode layer separation directly in directory structure and filenames so both agents and automated checks see constraints immediately:

```text
src/
  client/       *.client.ts    UI only; forbidden from importing server/ or db/
  server/       *.server.ts    Request handlers, secrets, persistence
  hot-path/     *.hot.ts       Pure CPU logic; forbidden from I/O, db/, network clients
  shared/       *.ts           Pure types and schemas only
  adapters/     *.adapter.ts   External service wrappers
```

Use [eslint.boundaries.mjs](../templates/eslint.boundaries.mjs) for JS/TS repos or [check_boundaries.py](../scripts/check_boundaries.py) for polyglot repos.

## 4. Comment Policy

Allowed comments:
- Line 1 shebang (`#!`) in scripts.
- `SPDX-License-Identifier:` headers.
- External issue references (`https://github.com/org/repo/issues/123`, `issue #123`, `GH-123`).
- Upstream dependency references (`upstream: <repo/ref>`, `depends-on: <pkg/ref>`).

Disallowed comments:
- Narration of what code does (use clear names and types instead).
- Justifications for hacks or skipped edge cases (fix the design or open an issue and link it).
- Unlinked suppression pragmas (`# type: ignore`, `# noqa`, `// @ts-ignore`, `// eslint-disable`).
- Stale `TODO` notes without an external issue link.

## 5. Isolated Verification

Run checks outside the developer's interactive loop whenever possible:
- Use [github-verify.yml](../templates/github-verify.yml) for CI enforcement on pull requests.
- Use [Dockerfile.verify](../templates/Dockerfile.verify) to execute `verify_all.sh` in a reproducible container or cloud VM.
- Keep verification output concise and line-numbered so agents can parse and repair failures in one pass.

## 6. Lean Markdown Governance

Review every diff to `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, or `SKILL.md` like production code:
- Reject instructions that duplicate an automated compiler/lint rule.
- Reject hardcoded machine paths or time-bound notes that decay silently.
- Put bulky examples and per-language details in `references/`, never in always-on rule files.
