# Deterministic Code Quality

Treat the repository as memory. Prefer strict types, architectural path boundaries, and deterministic checks over prose rules.

After code edits, run `verify_all.sh --repo . --changed-only` (from the repo's `skills/deterministic-code-quality/scripts/verify_all.sh`, `.agents/skills/deterministic-code-quality/scripts/verify_all.sh`, or this plugin's bundled skill) and fix every failure before finishing. Never weaken or bypass a failing check with suppressions (`any`, `type: ignore`, `@ts-ignore`, `noqa`, `eslint-disable`).

For deeper guidance on strict types, boundary configs, comment hygiene, markdown budgets, and the formal verification gate, activate the `deterministic-code-quality` skill.
