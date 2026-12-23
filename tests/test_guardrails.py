from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import cast

KIT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = KIT_ROOT / "skills" / "deterministic-code-quality" / "scripts"
CHECK_COMMENTS = SCRIPTS_DIR / "check_comments.py"
CHECK_BOUNDARIES = SCRIPTS_DIR / "check_boundaries.py"
CHECK_MARKDOWN = SCRIPTS_DIR / "check_markdown_budget.py"
VERIFY_ALL = SCRIPTS_DIR / "verify_all.sh"
STOP_HOOK = KIT_ROOT / "adapters" / "antigravity" / "scripts" / "stop_verify_hook.py"


def run_json_script(script: Path, args: list[str]) -> tuple[int, dict[str, object]]:
    proc = subprocess.run(
        [sys.executable, str(script), *args, "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    payload = cast(dict[str, object], json.loads(proc.stdout))
    return proc.returncode, payload


class CommentGuardrailTests(unittest.TestCase):
    def test_allows_shebang_spdx_links_and_strings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            py_file = root / "ok.py"
            py_file.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env python3",
                        "# SPDX-License-Identifier: MIT",
                        "# https://github.com/org/repo/issues/12",
                        "# GH-42",
                        "# upstream: org/lib",
                        'URL = "https://example.com/#not-a-comment"',
                        'HASH = "# also not a comment"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            ts_file = root / "ok.ts"
            ts_file.write_text(
                "\n".join(
                    [
                        "// issue #99",
                        "/* depends-on: upstream-pkg */",
                        'export const endpoint = "https://api.example.com/v1";',
                        "export const urlRe = /https?:\\/\\/example\\.com/;",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            code, report = run_json_script(CHECK_COMMENTS, [str(root)])
            self.assertEqual(code, 0, report)
            self.assertTrue(report["passed"])
            self.assertEqual(report["violations"], [])

    def test_rejects_explanatory_and_suppression_comments(self) -> None:
        code, report = run_json_script(CHECK_COMMENTS, [str(KIT_ROOT / "examples" / "failing")])
        self.assertEqual(code, 1)
        violations = cast(list[dict[str, object]], report["violations"])
        rules = {v["rule"] for v in violations}
        self.assertIn("disallowed-comment", rules)
        self.assertIn("disallowed-suppression", rules)
        self.assertGreaterEqual(len(violations), 4)

    def test_strict_docstrings_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            py_file = root / "doc.py"
            py_file.write_text('def run() -> int:\n    """Prose docstring."""\n    return 1\n', encoding="utf-8")
            code_default, _ = run_json_script(CHECK_COMMENTS, [str(root)])
            self.assertEqual(code_default, 0)
            code_strict, report = run_json_script(CHECK_COMMENTS, [str(root), "--strict-docstrings"])
            self.assertEqual(code_strict, 1)
            violations = cast(list[dict[str, object]], report["violations"])
            self.assertEqual(violations[0]["rule"], "disallowed-docstring")


class BoundaryGuardrailTests(unittest.TestCase):
    def test_passing_examples_pass(self) -> None:
        cfg = KIT_ROOT / "examples" / "boundaries.config.json"
        code, report = run_json_script(CHECK_BOUNDARIES, [str(KIT_ROOT), "--config", str(cfg)])
        self.assertEqual(code, 0, report)
        self.assertTrue(report["passed"])

    def test_failing_examples_and_filename_rule(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src" / "client").mkdir(parents=True)
            (root / "src" / "server").mkdir(parents=True)
            (root / "src" / "hot-path").mkdir(parents=True)
            (root / "src" / "client" / "view.ts").write_text(
                'import { readFileSync } from "node:fs";\nimport { db } from "../server/db";\n',
                encoding="utf-8",
            )
            (root / "src" / "server" / "db.ts").write_text("export const db = 1;\n", encoding="utf-8")
            (root / "src" / "hot-path" / "calc.py").write_text(
                "import requests\nfrom ..server import db\n",
                encoding="utf-8",
            )
            cfg = root / "boundaries.config.json"
            cfg.write_text(
                json.dumps(
                    {
                        "root": "src",
                        "rules": [
                            {
                                "id": "no-server-in-client",
                                "fromGlobs": ["client/**"],
                                "forbidImportGlobs": ["server/**"],
                                "forbidExternalModules": ["node:fs"],
                                "message": "Forbidden client dependency.",
                                "fix": "Use API boundary.",
                            },
                            {
                                "id": "pure-hot-path",
                                "fromGlobs": ["hot-path/**"],
                                "forbidImportGlobs": ["server/**"],
                                "forbidExternalModules": ["requests"],
                                "message": "Forbidden hot-path dependency.",
                                "fix": "Keep hot path pure.",
                            },
                        ],
                        "filenameRules": [
                            {
                                "id": "hot-suffix",
                                "dirGlob": "hot-path/**",
                                "mustMatchRegex": r"\.hot\.(ts|py)$",
                                "message": "Missing .hot suffix.",
                                "fix": "Rename file.",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            code, report = run_json_script(CHECK_BOUNDARIES, [str(root), "--config", str(cfg)])
            self.assertEqual(code, 1)
            violations = cast(list[dict[str, object]], report["violations"])
            rule_ids = {v["rule_id"] for v in violations}
            self.assertEqual(rule_ids, {"no-server-in-client", "pure-hot-path", "hot-suffix"})


class MarkdownGuardrailTests(unittest.TestCase):
    def test_kit_markdown_passes_budget_and_links(self) -> None:
        code, report = run_json_script(CHECK_MARKDOWN, [str(KIT_ROOT)])
        self.assertEqual(code, 0, report)
        self.assertTrue(report["passed"])

    def test_catches_bad_frontmatter_links_home_path_and_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / "SKILL.md"
            skill.write_text(
                "\n".join(
                    [
                        "---",
                        "name: Bad_Name",
                        "description: short",
                        "---",
                        "See [missing](./does-not-exist.md).",
                        "Stored at /Users/alice/project.",
                        "Temporarily keep old behavior as of 2025.",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            code, report = run_json_script(CHECK_MARKDOWN, [str(root)])
            self.assertEqual(code, 1)
            violations = cast(list[dict[str, object]], report["violations"])
            rules = {v["rule"] for v in violations}
            self.assertTrue(
                {
                    "skill-frontmatter",
                    "broken-link",
                    "hardcoded-user-path",
                    "stale-temporal-note",
                }.issubset(rules),
                rules,
            )


class StopHookTests(unittest.TestCase):
    def test_stop_hook_skips_when_continuation_active(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(STOP_HOOK)],
            input=json.dumps(
                {
                    "continuationActive": True,
                    "terminationReason": "NO_TOOL_CALL",
                    "cwd": str(KIT_ROOT),
                }
            ),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(json.loads(proc.stdout), {})

    def _setup_git_repo(self, repo: Path) -> None:
        scripts = repo / "skills" / "deterministic-code-quality" / "scripts"
        scripts.mkdir(parents=True)
        for name in ("check_comments.py", "check_boundaries.py", "check_markdown_budget.py", "verify_all.sh"):
            target = scripts / name
            target.write_bytes((SCRIPTS_DIR / name).read_bytes())
            target.chmod(0o755)
        (repo / "pyproject.toml").write_text("[tool.mypy]\nstrict = true\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "init", "-b", "main"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, capture_output=True)
        subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@local",
                "commit",
                "-m",
                "init",
            ],
            check=True,
            capture_output=True,
        )

    def test_stop_hook_blocks_on_changed_failing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self._setup_git_repo(repo)
            (repo / "bad.py").write_text("# shortcut comment\nx = 1\n", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(STOP_HOOK)],
                input=json.dumps(
                    {
                        "continuationActive": False,
                        "terminationReason": "NO_TOOL_CALL",
                        "cwd": str(repo),
                    }
                ),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0)
            out = cast(dict[str, object], json.loads(proc.stdout))
            self.assertEqual(out.get("decision"), "continue")
            self.assertIn("disallowed-comment", str(out.get("reason", "")))

    def test_stop_hook_ignores_untouched_legacy_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "legacy.py").write_text("# old comment\nx = 1\n", encoding="utf-8")
            self._setup_git_repo(repo)
            (repo / "clean.py").write_text("y: int = 2\n", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(STOP_HOOK)],
                input=json.dumps(
                    {
                        "continuationActive": False,
                        "terminationReason": "NO_TOOL_CALL",
                        "cwd": str(repo),
                    }
                ),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(json.loads(proc.stdout), {})


class VerifyRunnerAndInstallerTests(unittest.TestCase):
    def test_verify_all_passes_on_clean_kit(self) -> None:
        proc = subprocess.run(
            [
                "bash",
                str(VERIFY_ALL),
                "--repo",
                str(KIT_ROOT),
                "--exclude",
                "examples/failing/*",
                "--boundaries",
                str(KIT_ROOT / "examples" / "boundaries.config.json"),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + "\n" + proc.stderr)
        self.assertIn("VERIFICATION PASSED.", proc.stdout)

    def test_verify_all_writes_proof_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            artifact = Path(tmp) / "proof.md"
            proc = subprocess.run(
                [
                    "bash",
                    str(VERIFY_ALL),
                    "--repo",
                    str(KIT_ROOT),
                    "--exclude",
                    "examples/failing/*",
                    "--boundaries",
                    str(KIT_ROOT / "examples" / "boundaries.config.json"),
                    "--artifact",
                    str(artifact),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + "\n" + proc.stderr)
            self.assertTrue(artifact.is_file())
            content = artifact.read_text(encoding="utf-8")
            self.assertIn("# Verification Proof", content)
            self.assertIn("**Exit Code**: 0", content)
            self.assertIn("check_comments: PASS", content)
            self.assertIn("check_boundaries: PASS", content)

    def test_verify_all_writes_proof_artifact_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "bad.py").write_text("# shortcut\nx = 1\n", encoding="utf-8")
            artifact = repo / "out" / "proof.md"
            proc = subprocess.run(
                [
                    "bash",
                    str(VERIFY_ALL),
                    "--repo",
                    str(repo),
                    "--skip-native",
                    "--artifact",
                    str(artifact),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertTrue(artifact.is_file())
            content = artifact.read_text(encoding="utf-8")
            self.assertIn("**Exit Code**: 1", content)
            self.assertIn("check_comments: FAIL", content)
            self.assertIn("native checks: --skip-native set", content)

    def test_install_plugin_assembles_valid_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            proc = subprocess.run(
                [
                    "bash",
                    str(KIT_ROOT / "install.sh"),
                    "--target",
                    "antigravity-plugin",
                    "--dest",
                    str(dest),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            plugin_dir = dest / ".agents" / "plugins" / "deterministic-code-quality"
            self.assertTrue((plugin_dir / "plugin.json").is_file())
            self.assertTrue((plugin_dir / "hooks.json").is_file())
            self.assertTrue((plugin_dir / "rules" / "AGENTS.md").is_file())
            self.assertTrue((plugin_dir / "skills" / "deterministic-code-quality" / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
