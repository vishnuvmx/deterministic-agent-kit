#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def resolve_verify_script(cwd: Path) -> Path | None:
    plugin_root = Path(__file__).resolve().parent.parent
    candidates = (
        cwd / ".agents" / "skills" / "deterministic-code-quality" / "scripts" / "verify_all.sh",
        cwd / "skills" / "deterministic-code-quality" / "scripts" / "verify_all.sh",
        plugin_root / "skills" / "deterministic-code-quality" / "scripts" / "verify_all.sh",
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def main() -> int:
    raw = sys.stdin.read()
    if not raw.strip():
        print("{}")
        return 0
    try:
        payload: object = json.loads(raw)
    except json.JSONDecodeError:
        print("{}")
        return 0
    if not isinstance(payload, dict):
        print("{}")
        return 0
    if payload.get("continuationActive") is True:
        print("{}")
        return 0
    if payload.get("terminationReason") != "NO_TOOL_CALL":
        print("{}")
        return 0
    cwd_raw = payload.get("cwd")
    if not isinstance(cwd_raw, str) or not cwd_raw:
        print("{}")
        return 0
    cwd = Path(cwd_raw).resolve()
    script = resolve_verify_script(cwd)
    if script is None:
        print("{}")
        return 0
    has_config = (cwd / "boundaries.config.json").is_file() or (
        cwd / ".agents" / "boundaries.config.json"
    ).is_file()
    if not has_config and not (cwd / "pyproject.toml").is_file() and not (cwd / "tsconfig.json").is_file():
        print("{}")
        return 0
    if not (cwd / ".git").exists():
        print("{}")
        return 0
    result = subprocess.run(
        ["bash", str(script), "--repo", str(cwd), "--changed-only"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        print("{}")
        return 0
    combined = (result.stdout + "\n" + result.stderr).strip()
    summary = combined if len(combined) <= 2000 else f"{combined[:1200]}\n...\n{combined[-700:]}"
    output = {
        "decision": "continue",
        "reason": f"Deterministic verification failed. Fix every violation before stopping:\n{summary}",
    }
    print(json.dumps(output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
