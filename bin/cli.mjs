#!/usr/bin/env node
import { spawnSync } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const kitRoot = resolve(here, "..");
const installScript = resolve(kitRoot, "install.sh");
const verifyScript = resolve(kitRoot, "skills/deterministic-code-quality/scripts/verify_all.sh");

const args = process.argv.slice(2);
const command = args[0];

if (!command || command === "-h" || command === "--help" || command === "help") {
  console.log(`deterministic-agent-kit

Usage:
  npx github:vishnuvmx/deterministic-agent-kit install --target <mode> [--dest <path>] [--symlink] [--force] [--dry-run]
  npx github:vishnuvmx/deterministic-agent-kit --target <mode> [--dest <path>] [--symlink] [--force] [--dry-run]
  npx github:vishnuvmx/deterministic-agent-kit verify [--repo <path>] [--boundaries <config>] [--exclude <glob>] [--changed-only] [--artifact <path>] [--with-tests]

Targets:
  antigravity-global   Install into ~/.gemini/config/skills/deterministic-code-quality
  antigravity-plugin   Install full Antigravity plugin into <dest>/.agents/plugins/deterministic-code-quality
  repo                 Install into <dest>/.agents/skills/deterministic-code-quality (+ AGENTS.md if missing)
  claude-global        Install into ~/.claude/skills/deterministic-code-quality
  claude-repo          Install into <dest>/.claude/skills/deterministic-code-quality (+ CLAUDE.md if missing)
  cursor-repo          Install into <dest>/.cursor/rules/deterministic-quality.mdc`);
  process.exit(0);
}

let scriptToRun = installScript;
let forwardArgs = args;

if (command === "install") {
  scriptToRun = installScript;
  forwardArgs = args.slice(1);
} else if (command === "verify") {
  scriptToRun = verifyScript;
  forwardArgs = args.slice(1);
}

const result = spawnSync("bash", [scriptToRun, ...forwardArgs], {
  stdio: "inherit",
});

if (result.error) {
  console.error(result.error.message);
  process.exit(1);
}

process.exit(result.status ?? 1);
