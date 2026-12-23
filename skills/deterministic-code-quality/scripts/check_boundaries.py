#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import json
import posixpath
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal, cast

BoundaryRuleKind = Literal["forbidden-import", "forbidden-external", "filename-pattern"]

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
JS_TS_EXTS: frozenset[str] = frozenset({".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"})
SUPPORTED_EXTS: frozenset[str] = PYTHON_EXTS | JS_TS_EXTS

JS_IMPORT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"""(?:^|[\s;])(?:import|export)\s+(?:type\s+)?(?:[\s\S]*?\s+from\s+)?["']([^"']+)["']"""),
    re.compile(r"""\brequire\(\s*["']([^"']+)["']\s*\)"""),
    re.compile(r"""\bimport\(\s*["']([^"']+)["']\s*\)"""),
)


@dataclass(frozen=True)
class BoundaryRule:
    id: str
    from_globs: tuple[str, ...]
    forbid_import_globs: tuple[str, ...]
    forbid_external_modules: tuple[str, ...]
    message: str
    fix: str


@dataclass(frozen=True)
class FilenameRule:
    id: str
    dir_glob: str
    must_match_regex: str
    message: str
    fix: str


@dataclass(frozen=True)
class BoundaryConfig:
    root: str
    rules: tuple[BoundaryRule, ...]
    filename_rules: tuple[FilenameRule, ...]


@dataclass(frozen=True)
class ImportRef:
    line: int
    raw: str
    resolved_candidates: tuple[str, ...]
    is_relative: bool


@dataclass(frozen=True)
class Violation:
    file: str
    line: int
    rule_id: str
    kind: BoundaryRuleKind
    target: str
    message: str
    fix: str


@dataclass(frozen=True)
class BoundaryReport:
    passed: bool
    files_scanned: int
    violations: list[Violation]


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    norm = pattern.replace("\\", "/")
    out: list[str] = ["^"]
    i = 0
    length = len(norm)
    while i < length:
        if norm[i : i + 3] == "**/":
            out.append("(?:.*/)?")
            i += 3
            continue
        if norm[i : i + 2] == "**":
            out.append(".*")
            i += 2
            continue
        ch = norm[i]
        if ch == "*":
            out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(ch))
        i += 1
    out.append("$")
    return re.compile("".join(out))


def matches_any_glob(path_str: str, patterns: tuple[str, ...]) -> bool:
    norm = path_str.replace("\\", "/").lstrip("./")
    return any(glob_to_regex(pat).match(norm) for pat in patterns)


def require_str(obj: dict[str, object], key: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"Expected non-empty string for '{key}'.")
    return value


def optional_str_tuple(obj: dict[str, object], key: str) -> tuple[str, ...]:
    value = obj.get(key, [])
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"Expected list of strings for '{key}'.")
    return tuple(cast(list[str], value))


def load_config(config_path: Path) -> BoundaryConfig:
    raw_obj: object = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw_obj, dict):
        raise TypeError("Config root must be a JSON object.")
    root_val = raw_obj.get("root", ".")
    if not isinstance(root_val, str) or not root_val:
        raise ValueError("Config 'root' must be a non-empty string.")
    raw_rules = raw_obj.get("rules", [])
    if not isinstance(raw_rules, list):
        raise TypeError("Config 'rules' must be a list.")
    rules: list[BoundaryRule] = []
    for item in raw_rules:
        if not isinstance(item, dict):
            raise TypeError("Each rule must be a JSON object.")
        rules.append(
            BoundaryRule(
                id=require_str(item, "id"),
                from_globs=optional_str_tuple(item, "fromGlobs"),
                forbid_import_globs=optional_str_tuple(item, "forbidImportGlobs"),
                forbid_external_modules=optional_str_tuple(item, "forbidExternalModules"),
                message=require_str(item, "message"),
                fix=require_str(item, "fix"),
            )
        )
    raw_filename_rules = raw_obj.get("filenameRules", [])
    if not isinstance(raw_filename_rules, list):
        raise TypeError("Config 'filenameRules' must be a list.")
    filename_rules: list[FilenameRule] = []
    for item in raw_filename_rules:
        if not isinstance(item, dict):
            raise TypeError("Each filename rule must be a JSON object.")
        filename_rules.append(
            FilenameRule(
                id=require_str(item, "id"),
                dir_glob=require_str(item, "dirGlob"),
                must_match_regex=require_str(item, "mustMatchRegex"),
                message=require_str(item, "message"),
                fix=require_str(item, "fix"),
            )
        )
    return BoundaryConfig(root=root_val, rules=tuple(rules), filename_rules=tuple(filename_rules))


def strip_js_comments_preserve_lines(source: str) -> str:
    out: list[str] = []
    i = 0
    length = len(source)
    while i < length:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < length else ""
        if ch in ("'", '"', "`"):
            quote = ch
            out.append(ch)
            i += 1
            while i < length:
                cur = source[i]
                out.append(cur)
                i += 1
                if cur == "\\" and i < length:
                    out.append(source[i])
                    i += 1
                    continue
                if cur == quote:
                    break
            continue
        if ch == "/" and nxt == "/":
            while i < length and source[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i < length:
                if source[i] == "*" and i + 1 < length and source[i + 1] == "/":
                    i += 2
                    break
                if source[i] == "\n":
                    out.append("\n")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def extract_js_imports(source: str, rel_file: str) -> list[ImportRef]:
    cleaned = strip_js_comments_preserve_lines(source)
    parent_dir = posixpath.dirname(rel_file)
    refs: list[ImportRef] = []
    for pattern in JS_IMPORT_PATTERNS:
        for match in pattern.finditer(cleaned):
            spec = match.group(1)
            line_no = cleaned.count("\n", 0, match.start(1)) + 1
            if spec.startswith("."):
                joined = posixpath.normpath(posixpath.join(parent_dir, spec))
                stem = posixpath.splitext(joined)[0]
                candidates = tuple(dict.fromkeys([joined, stem]))
                refs.append(ImportRef(line=line_no, raw=spec, resolved_candidates=candidates, is_relative=True))
            else:
                refs.append(ImportRef(line=line_no, raw=spec, resolved_candidates=(spec,), is_relative=False))
    return refs


def extract_python_imports(source: str, rel_file: str) -> list[ImportRef]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    parent_parts = [p for p in posixpath.dirname(rel_file).split("/") if p]
    refs: list[ImportRef] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mod_path = alias.name.replace(".", "/")
                refs.append(
                    ImportRef(
                        line=node.lineno,
                        raw=alias.name,
                        resolved_candidates=(mod_path, f"{mod_path}.py"),
                        is_relative=False,
                    )
                )
        elif isinstance(node, ast.ImportFrom):
            mod_name = node.module or ""
            if node.level > 0:
                up = max(0, node.level - 1)
                base_parts = parent_parts[: len(parent_parts) - up] if up <= len(parent_parts) else []
                base = "/".join(base_parts)
                sub = mod_name.replace(".", "/")
                candidates: list[str] = []
                full = posixpath.normpath(posixpath.join(base, sub)) if sub else base
                if full:
                    candidates.extend([full, f"{full}.py"])
                for alias in node.names:
                    child = posixpath.normpath(posixpath.join(full, alias.name)) if full else alias.name
                    candidates.extend([child, f"{child}.py"])
                raw = f"{'.' * node.level}{mod_name}"
                refs.append(
                    ImportRef(
                        line=node.lineno,
                        raw=raw,
                        resolved_candidates=tuple(dict.fromkeys(candidates)),
                        is_relative=True,
                    )
                )
            elif mod_name:
                mod_path = mod_name.replace(".", "/")
                candidates = [mod_path, f"{mod_path}.py"]
                for alias in node.names:
                    child = f"{mod_path}/{alias.name}"
                    candidates.extend([child, f"{child}.py"])
                refs.append(
                    ImportRef(
                        line=node.lineno,
                        raw=mod_name,
                        resolved_candidates=tuple(dict.fromkeys(candidates)),
                        is_relative=False,
                    )
                )
    return refs


def matches_external_module(raw: str, forbidden: tuple[str, ...]) -> bool:
    return any(raw == mod or raw.startswith((f"{mod}/", f"{mod}.")) for mod in forbidden)


def check_file(path: Path, scan_root: Path, config: BoundaryConfig) -> list[Violation]:
    rel_file = path.relative_to(scan_root).as_posix()
    violations: list[Violation] = []
    for fname_rule in config.filename_rules:
        if matches_any_glob(rel_file, (fname_rule.dir_glob,)) and not re.search(
            fname_rule.must_match_regex, path.name
        ):
            violations.append(
                Violation(
                    file=rel_file,
                    line=1,
                    rule_id=fname_rule.id,
                    kind="filename-pattern",
                    target=path.name,
                    message=fname_rule.message,
                    fix=fname_rule.fix,
                )
            )
    matching_rules = [rule for rule in config.rules if matches_any_glob(rel_file, rule.from_globs)]
    if not matching_rules:
        return violations
    try:
        source = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return violations
    suffix = path.suffix.lower()
    refs = (
        extract_python_imports(source, rel_file)
        if suffix in PYTHON_EXTS
        else extract_js_imports(source, rel_file)
    )
    for ref in refs:
        for rule in matching_rules:
            if not ref.is_relative and matches_external_module(ref.raw, rule.forbid_external_modules):
                violations.append(
                    Violation(
                        file=rel_file,
                        line=ref.line,
                        rule_id=rule.id,
                        kind="forbidden-external",
                        target=ref.raw,
                        message=rule.message,
                        fix=rule.fix,
                    )
                )
                continue
            if rule.forbid_import_globs and any(
                matches_any_glob(cand, rule.forbid_import_globs) for cand in ref.resolved_candidates
            ):
                violations.append(
                    Violation(
                        file=rel_file,
                        line=ref.line,
                        rule_id=rule.id,
                        kind="forbidden-import",
                        target=ref.raw,
                        message=rule.message,
                        fix=rule.fix,
                    )
                )
    return violations


def collect_files(scan_root: Path) -> list[Path]:
    files: list[Path] = []
    for candidate in sorted(scan_root.rglob("*")):
        if not candidate.is_file() or candidate.suffix.lower() not in SUPPORTED_EXTS:
            continue
        if any(part in DEFAULT_EXCLUDED_DIRS for part in candidate.relative_to(scan_root).parts[:-1]):
            continue
        files.append(candidate)
    return files


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Enforce path-based architectural boundaries.")
    parser.add_argument("target", nargs="?", default=".", help="Base repository directory.")
    parser.add_argument("--config", required=True, help="Path to boundaries.config.json.")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="Output format.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    base_dir = Path(args.target).resolve()
    config_path = Path(args.config).resolve()
    if not config_path.is_file():
        print(f"Boundary config not found: {config_path}", file=sys.stderr)
        return 2
    try:
        config = load_config(config_path)
    except (TypeError, ValueError, json.JSONDecodeError, OSError) as exc:
        print(f"Invalid boundary config: {exc}", file=sys.stderr)
        return 2
    scan_root = (base_dir / config.root).resolve()
    if not scan_root.is_dir():
        print(f"Boundary root directory not found: {scan_root}", file=sys.stderr)
        return 2
    files = collect_files(scan_root)
    violations: list[Violation] = []
    for file_path in files:
        violations.extend(check_file(file_path, scan_root=scan_root, config=config))
    report = BoundaryReport(passed=not violations, files_scanned=len(files), violations=violations)
    if args.format == "json":
        print(json.dumps(asdict(report), indent=2))
    elif violations:
        for v in violations:
            print(f"{v.file}:{v.line} [{v.rule_id}] {v.message} (import: {v.target}) | Fix: {v.fix}")
        print(f"FAILED: {len(violations)} boundary violation(s) across {len(files)} file(s).")
    else:
        print(f"OK: {len(files)} file(s) scanned, 0 boundary violations.")
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
