#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

MarkdownRule = Literal[
    "rule-byte-budget",
    "rule-line-budget",
    "skill-frontmatter",
    "broken-link",
    "hardcoded-user-path",
    "stale-temporal-note",
]

DEFAULT_EXCLUDED_DIRS: frozenset[str] = frozenset(
    {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", "target"}
)
RULE_FILENAMES: frozenset[str] = frozenset({"AGENTS.md", "CLAUDE.md", "GEMINI.md"})
SKILL_FILENAME = "SKILL.md"
RULE_SUFFIXES: frozenset[str] = frozenset({".mdc"})

SKILL_NAME_RE: re.Pattern[str] = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MD_LINK_RE: re.Pattern[str] = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
HARDCODED_HOME_RE: re.Pattern[str] = re.compile(r"(?:/Users/[^\s/]+|/home/[^\s/]+|C:\\Users\\[^\s\\]+)")
STALE_TEMPORAL_RE: re.Pattern[str] = re.compile(
    r"\b(?:as of 20\d{2}|last updated\s*:|temporarily|until we refactor|for now\s*,)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class BudgetLimits:
    rule_max_bytes: int
    rule_max_lines: int
    skill_max_bytes: int
    skill_max_lines: int


@dataclass(frozen=True)
class Violation:
    file: str
    line: int
    rule: MarkdownRule
    message: str
    fix: str


@dataclass(frozen=True)
class MarkdownReport:
    passed: bool
    files_scanned: int
    violations: list[Violation]


def classify_target(path: Path) -> Literal["rule", "skill"] | None:
    if path.name == SKILL_FILENAME:
        return "skill"
    if path.name in RULE_FILENAMES or path.suffix.lower() in RULE_SUFFIXES:
        return "rule"
    return None


def parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    end_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}
    fields: dict[str, str] = {}
    current_key: str | None = None
    buffer: list[str] = []
    for raw_line in lines[1:end_idx]:
        if raw_line.startswith((" ", "\t")) and current_key is not None:
            buffer.append(raw_line.strip())
            fields[current_key] = " ".join(buffer).strip()
            continue
        if ":" not in raw_line:
            continue
        key, val = raw_line.split(":", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        current_key = key
        if val in (">-", ">", "|-", "|"):
            buffer = []
            fields[key] = ""
        else:
            buffer = [val] if val else []
            fields[key] = val
    return fields


def strip_fenced_code_blocks(lines: list[str]) -> list[tuple[int, str]]:
    visible: list[tuple[int, str]] = []
    in_fence = False
    for idx, line in enumerate(lines, start=1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            visible.append((idx, line))
    return visible


def check_markdown_file(
    path: Path,
    root: Path,
    kind: Literal["rule", "skill"],
    limits: BudgetLimits,
) -> list[Violation]:
    raw_bytes = path.read_bytes()
    text = raw_bytes.decode("utf-8")
    lines = text.splitlines()
    rel = path.relative_to(root).as_posix()
    violations: list[Violation] = []
    max_bytes = limits.skill_max_bytes if kind == "skill" else limits.rule_max_bytes
    max_lines = limits.skill_max_lines if kind == "skill" else limits.rule_max_lines
    if len(raw_bytes) > max_bytes:
        violations.append(
            Violation(
                file=rel,
                line=1,
                rule="rule-byte-budget",
                message=f"File size {len(raw_bytes)} bytes exceeds budget of {max_bytes} bytes.",
                fix="Move detailed guidance into references/ or replace prose with deterministic checks.",
            )
        )
    if len(lines) > max_lines:
        violations.append(
            Violation(
                file=rel,
                line=1,
                rule="rule-line-budget",
                message=f"Line count {len(lines)} exceeds budget of {max_lines} lines.",
                fix="Trim redundant prose and enforce behavior with types, lint rules, or scripts.",
            )
        )
    if kind == "skill":
        meta = parse_frontmatter(text)
        name = meta.get("name", "")
        description = meta.get("description", "")
        if not SKILL_NAME_RE.match(name):
            violations.append(
                Violation(
                    file=rel,
                    line=1,
                    rule="skill-frontmatter",
                    message=f"SKILL.md frontmatter 'name' must be lowercase-hyphenated (got '{name}').",
                    fix="Set frontmatter 'name' to a lowercase-hyphenated identifier.",
                )
            )
        if len(description) < 20:
            violations.append(
                Violation(
                    file=rel,
                    line=1,
                    rule="skill-frontmatter",
                    message="SKILL.md frontmatter 'description' is missing or too short to trigger reliably.",
                    fix="Add a concise description stating what the skill does and when to use it.",
                )
            )
    for line_no, line in strip_fenced_code_blocks(lines):
        if HARDCODED_HOME_RE.search(line):
            violations.append(
                Violation(
                    file=rel,
                    line=line_no,
                    rule="hardcoded-user-path",
                    message="Hardcoded machine-specific user directory breaks portability.",
                    fix="Use repo-relative paths, $HOME, or placeholders like <repo_root>.",
                )
            )
        if STALE_TEMPORAL_RE.search(line):
            violations.append(
                Violation(
                    file=rel,
                    line=line_no,
                    rule="stale-temporal-note",
                    message="Temporal note in rule/skill markdown drifts over time.",
                    fix="Delete the temporary note or enforce the constraint deterministically.",
                )
            )
        for match in MD_LINK_RE.finditer(line):
            href = match.group(1).strip()
            if href.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target_part = href.split("#", 1)[0]
            if not target_part:
                continue
            resolved = (path.parent / target_part).resolve()
            if not resolved.exists():
                violations.append(
                    Violation(
                        file=rel,
                        line=line_no,
                        rule="broken-link",
                        message=f"Relative markdown link target does not exist: '{href}'.",
                        fix="Update the relative path or remove the dead reference.",
                    )
                )
    return violations


def collect_targets(root: Path) -> list[tuple[Path, Literal["rule", "skill"]]]:
    if root.is_file():
        kind = classify_target(root)
        return [(root, kind)] if kind is not None else []
    targets: list[tuple[Path, Literal["rule", "skill"]]] = []
    for candidate in sorted(root.rglob("*")):
        if not candidate.is_file():
            continue
        if any(part in DEFAULT_EXCLUDED_DIRS for part in candidate.relative_to(root).parts[:-1]):
            continue
        kind = classify_target(candidate)
        if kind is not None:
            targets.append((candidate, kind))
    return targets


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Enforce lean markdown budgets, frontmatter, and valid links.")
    parser.add_argument("target", nargs="?", default=".", help="Directory or file to scan.")
    parser.add_argument("--rule-max-bytes", type=int, default=4000)
    parser.add_argument("--rule-max-lines", type=int, default=120)
    parser.add_argument("--skill-max-bytes", type=int, default=8000)
    parser.add_argument("--skill-max-lines", type=int, default=200)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    target = Path(args.target).resolve()
    if not target.exists():
        print(f"Target does not exist: {target}", file=sys.stderr)
        return 2
    limits = BudgetLimits(
        rule_max_bytes=args.rule_max_bytes,
        rule_max_lines=args.rule_max_lines,
        skill_max_bytes=args.skill_max_bytes,
        skill_max_lines=args.skill_max_lines,
    )
    root = target.parent if target.is_file() else target
    targets = collect_targets(target)
    violations: list[Violation] = []
    for file_path, kind in targets:
        violations.extend(check_markdown_file(file_path, root=root, kind=kind, limits=limits))
    report = MarkdownReport(passed=not violations, files_scanned=len(targets), violations=violations)
    if args.format == "json":
        print(json.dumps(asdict(report), indent=2))
    elif violations:
        for v in violations:
            print(f"{v.file}:{v.line} [{v.rule}] {v.message} | Fix: {v.fix}")
        print(f"FAILED: {len(violations)} markdown violation(s) across {len(targets)} file(s).")
    else:
        print(f"OK: {len(targets)} markdown rule/skill file(s) scanned, 0 violations.")
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
