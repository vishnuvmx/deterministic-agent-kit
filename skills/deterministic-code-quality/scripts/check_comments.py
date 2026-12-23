#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import fnmatch
import io
import json
import re
import subprocess
import sys
import tokenize
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

CommentRule = Literal["disallowed-comment", "disallowed-suppression", "disallowed-docstring"]

DEFAULT_EXCLUDED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        "dist",
        "build",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        ".next",
        "target",
    }
)

PYTHON_EXTS: frozenset[str] = frozenset({".py", ".pyi"})
C_LIKE_EXTS: frozenset[str] = frozenset(
    {
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".go",
        ".rs",
        ".java",
        ".kt",
        ".c",
        ".cc",
        ".cpp",
        ".h",
        ".hpp",
        ".css",
        ".scss",
    }
)
JS_TS_EXTS: frozenset[str] = frozenset({".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"})
HASH_EXTS: frozenset[str] = frozenset({".sh", ".bash", ".yml", ".yaml", ".toml"})
SUPPORTED_EXTS: frozenset[str] = PYTHON_EXTS | C_LIKE_EXTS | HASH_EXTS

EXTERNAL_URL_RE: re.Pattern[str] = re.compile(
    r"https?://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?::\d+)?(?:/\S*)?"
)
ISSUE_REF_RE: re.Pattern[str] = re.compile(
    r"(?:\bissue\s+#\d+|\bGH-\d+|\bupstream:\s*\S+|\bdepends-on:\s*\S+)",
    re.IGNORECASE,
)
SPDX_RE: re.Pattern[str] = re.compile(r"\bSPDX-License-Identifier:\s*\S+")
SUPPRESSION_RE: re.Pattern[str] = re.compile(
    r"(?:\btype:\s*ignore\b|\bnoqa\b|\beslint-disable(?:-next-line|-line)?\b|"
    r"@ts-(?:ignore|expect-error|nocheck)\b|\bnolint\b|\bbiome-ignore\b|"
    r"\bprettier-ignore\b|\bpyright:\s*ignore\b|\bmypy:\s*ignore-errors\b)",
    re.IGNORECASE,
)
REGEX_PREFIX_KEYWORDS: frozenset[str] = frozenset(
    {
        "return",
        "throw",
        "case",
        "in",
        "of",
        "typeof",
        "void",
        "delete",
        "await",
        "yield",
        "new",
        "else",
        "do",
    }
)
REGEX_PREFIX_CHARS: frozenset[str] = frozenset("([{,;=:!?&|^~+-*%<>")


@dataclass(frozen=True)
class CommentToken:
    line: int
    column: int
    text: str


@dataclass(frozen=True)
class Violation:
    file: str
    line: int
    column: int
    rule: CommentRule
    snippet: str
    message: str
    fix: str


@dataclass(frozen=True)
class ScanReport:
    passed: bool
    files_scanned: int
    violations: list[Violation]


def is_excluded(path: Path, root: Path, exclude_globs: tuple[str, ...]) -> bool:
    rel = path.relative_to(root).as_posix()
    if any(part in DEFAULT_EXCLUDED_DIRS for part in path.relative_to(root).parts[:-1]):
        return True
    return any(fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(path.name, pattern) for pattern in exclude_globs)


def is_allowed_comment(comment: CommentToken, allow_spdx: bool) -> bool:
    stripped = comment.text.strip()
    if comment.line == 1 and stripped.startswith("#!"):
        return True
    if allow_spdx and SPDX_RE.search(stripped):
        return True
    return bool(EXTERNAL_URL_RE.search(stripped) or ISSUE_REF_RE.search(stripped))


def classify_comment(comment: CommentToken) -> tuple[CommentRule, str, str]:
    if SUPPRESSION_RE.search(comment.text):
        return (
            "disallowed-suppression",
            "Suppression directive without an external issue or upstream link.",
            "Fix the underlying type or lint error, or link an external issue/upstream bug.",
        )
    return (
        "disallowed-comment",
        "Explanatory or workaround code comment is disallowed.",
        "Remove the comment and encode intent in types/names, or link an external issue or upstream dependency.",
    )


def scan_python_comments(source: str) -> list[CommentToken]:
    comments: list[CommentToken] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                comments.append(CommentToken(line=tok.start[0], column=tok.start[1] + 1, text=tok.string))
    except tokenize.TokenError:
        return comments
    return comments


def scan_python_docstrings(source: str, rel_path: str) -> list[Violation]:
    violations: list[Violation] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return violations
    nodes: list[ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef] = [tree]
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nodes.append(node)
    for owner in nodes:
        if not owner.body:
            continue
        first = owner.body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            snippet = first.value.value.strip().splitlines()[0][:80] if first.value.value.strip() else ""
            violations.append(
                Violation(
                    file=rel_path,
                    line=first.lineno,
                    column=first.col_offset + 1,
                    rule="disallowed-docstring",
                    snippet=snippet,
                    message="Python prose docstring is disallowed under --strict-docstrings.",
                    fix="Remove the docstring and express contract through types and function names.",
                )
            )
    return violations


def scan_c_like_comments(source: str, allow_regex_literals: bool) -> list[CommentToken]:
    comments: list[CommentToken] = []
    length = len(source)
    i = 0
    line = 1
    col = 1
    can_start_regex = True
    prev_word = ""

    def advance(count: int = 1) -> None:
        nonlocal i, line, col
        for _ in range(count):
            if i >= length:
                return
            if source[i] == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

    while i < length:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < length else ""

        if ch in ("'", '"', "`"):
            quote = ch
            prev_word = ""
            can_start_regex = False
            advance()
            while i < length:
                cur = source[i]
                if cur == "\\":
                    advance(2)
                    continue
                advance()
                if cur == quote:
                    break
            continue

        if ch == "/" and nxt == "/":
            start_line, start_col, start_idx = line, col, i
            while i < length and source[i] != "\n":
                advance()
            comments.append(CommentToken(line=start_line, column=start_col, text=source[start_idx:i]))
            continue

        if ch == "/" and nxt == "*":
            start_line, start_col, start_idx = line, col, i
            advance(2)
            while i < length:
                if source[i] == "*" and i + 1 < length and source[i + 1] == "/":
                    advance(2)
                    break
                advance()
            comments.append(CommentToken(line=start_line, column=start_col, text=source[start_idx:i]))
            continue

        if allow_regex_literals and ch == "/" and (can_start_regex or prev_word in REGEX_PREFIX_KEYWORDS):
            in_class = False
            save_i, save_line, save_col = i, line, col
            advance()
            closed = False
            while i < length:
                cur = source[i]
                if cur == "\n":
                    break
                if cur == "\\":
                    advance(2)
                    continue
                if cur == "[":
                    in_class = True
                    advance()
                    continue
                if cur == "]":
                    in_class = False
                    advance()
                    continue
                if cur == "/" and not in_class:
                    advance()
                    closed = True
                    break
                advance()
            if closed:
                can_start_regex = False
                prev_word = ""
                continue
            i, line, col = save_i, save_line, save_col

        if ch.isalpha() or ch in ("_", "$"):
            start_idx = i
            while i < length and (source[i].isalnum() or source[i] in ("_", "$")):
                advance()
            prev_word = source[start_idx:i]
            can_start_regex = prev_word in REGEX_PREFIX_KEYWORDS
            continue

        if ch.isspace():
            advance()
            continue

        prev_word = ""
        can_start_regex = ch in REGEX_PREFIX_CHARS
        advance()

    return comments


def scan_hash_comments(source: str, is_yaml: bool) -> list[CommentToken]:
    comments: list[CommentToken] = []
    length = len(source)
    i = 0
    line = 1
    col = 1
    at_token_start = True

    def advance(count: int = 1) -> None:
        nonlocal i, line, col
        for _ in range(count):
            if i >= length:
                return
            if source[i] == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

    while i < length:
        ch = source[i]
        if ch == "\n":
            advance()
            at_token_start = True
            continue
        if ch == "'":
            at_token_start = False
            advance()
            while i < length:
                if source[i] == "'":
                    if is_yaml and i + 1 < length and source[i + 1] == "'":
                        advance(2)
                        continue
                    advance()
                    break
                advance()
            continue
        if ch == '"':
            at_token_start = False
            advance()
            while i < length:
                if source[i] == "\\":
                    advance(2)
                    continue
                cur = source[i]
                advance()
                if cur == '"':
                    break
            continue
        if ch == "#" and (at_token_start or (line == 1 and col == 1)):
            start_line, start_col, start_idx = line, col, i
            while i < length and source[i] != "\n":
                advance()
            comments.append(CommentToken(line=start_line, column=start_col, text=source[start_idx:i]))
            at_token_start = True
            continue
        at_token_start = ch.isspace()
        advance()

    return comments


def scan_file(
    path: Path,
    root: Path,
    allow_spdx: bool,
    strict_docstrings: bool,
) -> list[Violation]:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTS:
        return []
    try:
        source = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return []
    rel = path.relative_to(root).as_posix()
    violations: list[Violation] = []
    if suffix in PYTHON_EXTS:
        comments = scan_python_comments(source)
        if strict_docstrings:
            violations.extend(scan_python_docstrings(source, rel))
    elif suffix in C_LIKE_EXTS:
        comments = scan_c_like_comments(source, allow_regex_literals=suffix in JS_TS_EXTS)
    else:
        comments = scan_hash_comments(source, is_yaml=suffix in {".yml", ".yaml"})
    for comment in comments:
        if is_allowed_comment(comment, allow_spdx=allow_spdx):
            continue
        rule, message, fix = classify_comment(comment)
        snippet = comment.text.strip().splitlines()[0][:80] if comment.text.strip() else ""
        violations.append(
            Violation(
                file=rel,
                line=comment.line,
                column=comment.column,
                rule=rule,
                snippet=snippet,
                message=message,
                fix=fix,
            )
        )
    return violations


def collect_files(target: Path, exclude_globs: tuple[str, ...]) -> tuple[Path, list[Path]]:
    if target.is_file():
        return target.parent, [target]
    files: list[Path] = []
    for candidate in sorted(target.rglob("*")):
        if not candidate.is_file():
            continue
        if candidate.suffix.lower() not in SUPPORTED_EXTS:
            continue
        if is_excluded(candidate, target, exclude_globs):
            continue
        files.append(candidate)
    return target, files


def collect_changed_files(target: Path, exclude_globs: tuple[str, ...]) -> list[Path]:
    diff_proc = subprocess.run(
        ["git", "-C", str(target), "diff", "--name-only", "--diff-filter=ACMR", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if diff_proc.returncode != 0:
        raise RuntimeError(diff_proc.stderr.strip() or "git diff failed")
    untracked_proc = subprocess.run(
        ["git", "-C", str(target), "ls-files", "--others", "--exclude-standard"],
        capture_output=True,
        text=True,
        check=False,
    )
    if untracked_proc.returncode != 0:
        raise RuntimeError(untracked_proc.stderr.strip() or "git ls-files failed")
    rel_paths = dict.fromkeys(
        line.strip()
        for line in (diff_proc.stdout + "\n" + untracked_proc.stdout).splitlines()
        if line.strip()
    )
    files: list[Path] = []
    for rel in sorted(rel_paths):
        candidate = (target / rel).resolve()
        if not candidate.is_file():
            continue
        if candidate.suffix.lower() not in SUPPORTED_EXTS:
            continue
        if is_excluded(candidate, target, exclude_globs):
            continue
        files.append(candidate)
    return files


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Enforce deterministic comment allowlist.")
    parser.add_argument("target", nargs="?", default=".", help="Directory or file to scan.")
    parser.add_argument("--exclude", action="append", default=[], help="Glob pattern to exclude.")
    parser.add_argument("--changed-only", action="store_true", help="Scan only git-modified and untracked files.")
    parser.add_argument("--disallow-spdx", action="store_true", help="Reject SPDX-License-Identifier headers.")
    parser.add_argument("--strict-docstrings", action="store_true", help="Also disallow Python prose docstrings.")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="Output format.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    target = Path(args.target).resolve()
    if not target.exists():
        print(f"Target does not exist: {target}", file=sys.stderr)
        return 2
    if args.changed_only:
        if not target.is_dir():
            print("--changed-only requires a repository directory target.", file=sys.stderr)
            return 2
        try:
            root = target
            files = collect_changed_files(target, tuple(args.exclude))
        except RuntimeError as exc:
            print(f"Failed to resolve changed files: {exc}", file=sys.stderr)
            return 2
    else:
        root, files = collect_files(target, tuple(args.exclude))
    violations: list[Violation] = []
    for file_path in files:
        violations.extend(
            scan_file(
                file_path,
                root=root,
                allow_spdx=not args.disallow_spdx,
                strict_docstrings=bool(args.strict_docstrings),
            )
        )
    report = ScanReport(passed=not violations, files_scanned=len(files), violations=violations)
    if args.format == "json":
        print(json.dumps(asdict(report), indent=2))
    elif violations:
        for v in violations:
            print(f"{v.file}:{v.line}:{v.column} [{v.rule}] {v.message} ({v.snippet}) | Fix: {v.fix}")
        print(f"FAILED: {len(violations)} comment violation(s) across {len(files)} file(s).")
    else:
        print(f"OK: {len(files)} file(s) scanned, 0 comment violations.")
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
