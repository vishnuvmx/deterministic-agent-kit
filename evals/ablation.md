# Blank-Chat Ablation Check

Use this test whenever you add a rule, change a skill, or switch models. Delete any prose rule that does not beat zero instructions.

## Setup

Pick **one real, small task** from your repository (for example: add a validation helper, fix a bug, or add an endpoint). Create three fresh branches from the same commit.

## Runs (3 Blank Chats)

| Run | What the Agent Gets | Proof Artifact |
| :--- | :--- | :--- |
| **A — Baseline** | Zero rules, zero skill, zero hook. Just your task prompt. | `git diff` + manual check |
| **B — Tools Only** | Zero markdown rules. Task prompt + *"Run `verify_all.sh --repo . --changed-only --artifact proof.md`."* | `git diff` + `proof.md` |
| **C — Full Kit** | `AGENTS.md` + `SKILL.md` + Stop hook + `verify_all.sh`. | `git diff` + `proof.md` |

## Scoring Rubric (Cut Ruthlessly)

Compare `git diff` and `proof.md` across A, B, and C:

1. **Shortcuts caught**: Did B or C prevent `any`, `@ts-ignore`, `# type: ignore`, workaround comments, or boundary leaks that appeared in A?
2. **Noise & scope creep**: Did B or C touch unrelated files, add unneeded abstractions, or get stuck in hook retries?
3. **Proof quality**: Does `proof.md` confirm the exact checks executed and explicitly list anything skipped?
4. **Prose vs. tool delta**: If **B matches or beats C**, delete the markdown rule and keep only the deterministic script.

## What to Keep

- Keep a **script/lint rule** only if it catches a real mistake from Run A.
- Keep a **markdown rule** only if Run C clearly beats Run B on the same task.
- Replace synthetic `examples/passing/` files with 1–2 real golden modules from your own repo when you want stronger taste signals than adjectives.
