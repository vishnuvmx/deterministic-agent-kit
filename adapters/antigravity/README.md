# Deterministic Code Quality

**Deterministic Code Quality** is an Antigravity plugin that turns code quality into a hardened, self-verifying loop instead of relying on prompt memory or manual review.

It combines three layers in one toggleable bundle:

| Layer | What it provides | When it runs |
| --- | --- | --- |
| **Skill** (`deterministic-code-quality`) | Execution protocol, strict typing guidance, boundary recipes, comment hygiene, and verification scripts | Loaded on demand for coding, refactoring, review, and repo hardening |
| **Always-on Rule** (`rules/AGENTS.md`) | Concise baseline instructions to verify changes and avoid suppressions | Active in every session while the plugin is enabled |
| **Stop Hook** (`hooks.json`) | Runs `verify_all.sh --repo <cwd> --changed-only` and asks the agent to continue if checks fail | Automatically before the agent stops on repos with `pyproject.toml`, `tsconfig.json`, or `boundaries.config.json` |

## What's Inside

- `plugin.json` — Plugin manifest, icon reference, and starter prompts.
- `assets/logo.png` — Plugin icon.
- `rules/AGENTS.md` — Always-on quality guardrail rule.
- `hooks.json` — `Stop` hook running `scripts/stop_verify_hook.py`.
- `skills/deterministic-code-quality/` — Bundled skill with:
  - `SKILL.md` — Step-by-step execution protocol and stop conditions.
  - `scripts/verify_all.sh` — Unified runner for changed-only or full-repo verification.
  - `scripts/check_comments.py` — Flags disallowed explanatory and suppression comments.
  - `scripts/check_boundaries.py` — Enforces path-based architectural import boundaries.
  - `scripts/check_markdown_budget.py` — Keeps rule and skill markdown lean and drift-free.
  - `references/` — Hardening playbook and formal verification gate.
  - `templates/` — Reusable CI verification workflow template.

## Starter Prompts

- *Harden this repository with deterministic type, boundary, and comment guardrails*
- *Run deterministic verification on my changed files and fix every violation*
- *Promote this recurring AI mistake into a lint, type, or boundary rule*

## Requirements

- **Python 3** (`python3` on `PATH`) for the stop hook and standalone guardrail scripts.
- **Bash** (`bash` on `PATH`) for running `verify_all.sh`.
- Optional project tools (such as `ruff`, `mypy`, `tsc`, `eslint`, or `pytest`) are auto-detected and reused when present.

## Notes

- In repos without `pyproject.toml`, `tsconfig.json`, `boundaries.config.json`, or `.git`, the stop hook exits cleanly without blocking your turn.
- Toggle this plugin on or off anytime from **Customizations → Plugins**.
