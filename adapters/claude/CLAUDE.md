# Deterministic Code Quality

Use the `deterministic-code-quality` skill (`.claude/skills/deterministic-code-quality/SKILL.md` or `.agents/skills/deterministic-code-quality/SKILL.md`) for code changes and repo hardening.

- Encode invariants in strict types; forbid `any` and unlinked suppressions.
- Enforce architectural separation in directory paths and filenames.
- Ban explanatory code comments; allow only shebangs, `SPDX-License-Identifier:`, or links to external issues / upstream dependencies.
- Turn recurring mistakes into lint, type, or boundary rules instead of growing this file.
- Defer TLA+/Lean formal verification until architecture matures and critical invariants justify the cost.
- Run `bash .agents/skills/deterministic-code-quality/scripts/verify_all.sh --repo .` before finishing.
