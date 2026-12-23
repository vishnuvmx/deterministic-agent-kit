# Deterministic Agent Kit

Reusable, model-agnostic AI agent skill and executable guardrails based on Lauren Tan's hardened-environment approach: treat the codebase as memory and enforce quality deterministically rather than relying on fragile prompt prose.

## Core Principles Mapped to Enforceable Controls

| Principle | Where It Lives |
| :--- | :--- |
| Enforce invariants in strict types | `skills/deterministic-code-quality/templates/tsconfig.strict.json`, `pyproject.strict.toml` |
| Turn recurring mistakes into lint rules | `templates/eslint.boundaries.mjs`, `references/hardening-playbook.md` |
| Put context in file paths and folders | `scripts/check_boundaries.py`, `examples/boundaries.config.json` |
| Ban most code comments | `scripts/check_comments.py` (allows shebangs, SPDX, external issue/upstream links) |
| Keep markdown rules lean | `scripts/check_markdown_budget.py` (size, line, frontmatter, link, drift checks) |
| Offload checks to isolated environments | `scripts/verify_all.sh`, `templates/github-verify.yml`, `templates/Dockerfile.verify` |
| Save formal verification for mature systems | `references/formal-verification-gate.md` |

## Why This Survives Model Switches

Models vary in prompt adherence, context focus, and rationalization habits. Every rule in `skills/deterministic-code-quality/SKILL.md` points to a binary command that exits `0` on pass and non-zero with line-numbered fix hints on failure. Regardless of model, the stop condition is deterministic verification passing—not prose compliance.

## Layout

```text
deterministic-agent-kit/
  AGENTS.md
  install.sh
  pyproject.toml
  skills/
    deterministic-code-quality/
      SKILL.md
      references/
        hardening-playbook.md
        formal-verification-gate.md
      scripts/
        check_comments.py
        check_boundaries.py
        check_markdown_budget.py
        verify_all.sh
      templates/
        tsconfig.strict.json
        pyproject.strict.toml
        eslint.boundaries.mjs
        github-verify.yml
        Dockerfile.verify
  adapters/
    antigravity/
    claude/
    cursor/
  examples/
    boundaries.config.json
    passing/
    failing/
  tests/
    test_guardrails.py
```

## Install Anywhere

### Via `npx` (Recommended for Antigravity Desktop & Other Machines)

```bash
npx github:vishnuvmx/deterministic-agent-kit --target antigravity-global
npx github:vishnuvmx/deterministic-agent-kit --target antigravity-plugin --dest /path/to/repo
npx github:vishnuvmx/deterministic-agent-kit --target repo --dest /path/to/repo
npx github:vishnuvmx/deterministic-agent-kit --target claude-global
npx github:vishnuvmx/deterministic-agent-kit --target cursor-repo --dest /path/to/repo
npx github:vishnuvmx/deterministic-agent-kit verify --repo /path/to/repo --changed-only --artifact proof.md
```

Use [evals/ablation.md](evals/ablation.md) to run a 3-way blank-chat check and prune any rule that does not beat zero instructions.

### From a Local Clone

```bash
./install.sh --target antigravity-global
./install.sh --target antigravity-plugin --dest /path/to/repo
./install.sh --target repo --dest /path/to/repo
./install.sh --target claude-global
./install.sh --target claude-repo --dest /path/to/repo
./install.sh --target cursor-repo --dest /path/to/repo
```

Add `--symlink` to link instead of copying, `--dry-run` to preview, or `--force` to overwrite an existing destination.

## Verify This Kit

```bash
bash skills/deterministic-code-quality/scripts/verify_all.sh \
  --repo . \
  --exclude 'examples/failing/*' \
  --boundaries examples/boundaries.config.json
python3 -m unittest discover -s tests -v
```
