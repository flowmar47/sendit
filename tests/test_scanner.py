"""Comprehensive unit tests for Sendit release_audit_scanner."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
SCANNER_PATH = SCRIPTS_DIR / "release_audit_scanner.py"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import release_audit_scanner as scanner  # noqa: E402


def _write(base: Path, rel: str, content: str | bytes) -> Path:
    target = base / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        target.write_bytes(content)
    else:
        target.write_text(content, encoding="utf-8")
    return target


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCANNER_PATH), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class TestCompiledPatterns(unittest.TestCase):
    def test_patterns_precompiled(self) -> None:
        self.assertIn("hardcoded_secrets", scanner.COMPILED_PATTERNS)
        for pat_str, compiled in scanner.COMPILED_PATTERNS["hardcoded_secrets"]["compiled_patterns"]:
            self.assertIsInstance(pat_str, str)
            self.assertIsInstance(compiled, re.Pattern)
        ext_pats = scanner.COMPILED_PATTERNS["debug_statements"]["compiled_extension_patterns"]
        self.assertTrue(len(ext_pats) >= 5)


class TestDetectors(unittest.TestCase):
    def test_todo_hash_comment_regression(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "app.py", "# TODO: implement rate limiting\n")
            _write(root, "deploy.sh", "#!/usr/bin/env bash\n# TODO: add rollback\n")
            _write(root, "worker.rb", "# FIXME: handle timeout\n")

            res = scanner.scan_project(str(root))
            files = {f.file for f in res.findings if f.category == "TODO_comments"}
            self.assertEqual(files, {"app.py", "deploy.sh", "worker.rb"})

    def test_hardcoded_secrets_expanded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            secret_lines = [
                'GH_PAT = "' + "ghp" + "_" + "0" * 26 + '"',
                'GH_FINE = "' + "github" + "_pat_" + "0" * 26 + '"',
                'ANTHROPIC = "' + "sk" + "-ant-" + "0" * 24 + '"',
                'GOOGLE = "' + "AI" + "za" + "0" * 35 + '"',
                'SLACK = "' + "xoxb" + "-" + "0" * 10 + "-" + "a" * 10 + '"',
                'PEM = "' + "-----BEGIN RSA " + "PRIVATE KEY-----" + '"',
                'DB1 = "' + "postgresql" + "://" + "admin" + ":" + "dummy_pw" + '@db.internal:5432/prod"',
                'DB2 = "' + "mongodb+srv" + "://" + "user" + ":" + "dummy_pw" + '@cluster0.example.net/app"',
                'DB3 = "' + "redis" + "://" + "default" + ":" + "dummy_pw" + '@cache.internal:6379/0"',
                'AWS = "' + "AK" + "IA" + "0" * 16 + '"',
                'STRIPE = "' + "sk" + "_live_" + "0" * 24 + '"',
            ]
            _write(root, "config.py", "\n".join(secret_lines) + "\n")

            res = scanner.scan_project(str(root))
            matched_lines = {
                f.line for f in res.findings if f.category == "hardcoded_secrets"
            }
            self.assertEqual(matched_lines, set(range(1, len(secret_lines) + 1)))

    def test_language_specific_debug_statements(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "src/index.ts", "console.log('hi');\nconsole.error('err');\ndebugger;\n")
            _write(root, "src/app.mjs", "console.debug('dbg');\n")
            _write(root, "src/Comp.svelte", "<script>console.info('x');</script>\n")
            _write(root, "src/main.py", "console.log('not js')\nbreakpoint()\npdb.set_trace()\n")
            _write(root, "src/lib.rs", "fn f() { dbg!(1); todo!(); unimplemented!(); }\n")
            _write(root, "src/job.rb", "binding.pry\nbyebug\n")
            _write(root, "src/view.php", "<?php\nvar_dump($x);\ndd($y);\n")
            _write(root, "src/main.go", 'package main\nfunc f() { _ = "console.log(1)" }\n')

            res = scanner.scan_project(str(root))
            by_file: dict[str, list[scanner.Finding]] = {}
            for f in res.findings:
                by_file.setdefault(f.file, []).append(f)

            self.assertIn("debug_statements", {f.category for f in by_file["src/index.ts"]})
            self.assertIn("console_error", {f.category for f in by_file["src/index.ts"]})
            self.assertIn("debugger_statements", {f.category for f in by_file["src/index.ts"]})
            self.assertEqual([f.category for f in by_file["src/app.mjs"]], ["debug_statements"])
            self.assertEqual([f.category for f in by_file["src/Comp.svelte"]], ["debug_statements"])
            # Python ignores console.log but catches breakpoint/pdb.set_trace
            py_debug = [f for f in by_file["src/main.py"] if f.category == "debug_statements"]
            self.assertEqual([f.line for f in py_debug], [2, 3])
            self.assertEqual([f.line for f in by_file["src/lib.rs"]], [1])
            self.assertEqual([f.line for f in by_file["src/job.rb"]], [1, 2])
            self.assertEqual([f.line for f in by_file["src/view.php"]], [2, 3])
            self.assertNotIn("src/main.go", by_file)

    def test_other_detectors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "app.spec.ts", "it.only('works', () => {});\n")
            _write(root, "ui.tsx", 'const msg = "Coming soon";\nconst url = "http://localhost:3000/api";\n')
            _write(
                root,
                "old.py",
                "# def dead_code():\n#     x = 1\n#     return x\n",
            )
            _write(root, "big.py", "\n".join(f"x_{i} = {i}" for i in range(15)) + "\n")

            res = scanner.scan_project(str(root), large_file_threshold=10)
            cats = {f.category for f in res.findings}
            self.assertTrue(
                {"test_only_blocks", "placeholder_text", "hardcoded_urls", "commented_code", "large_files"}
                <= cats
            )

    def test_empty_catches_multiline_dedup_and_false_positives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                "handlers.js",
                "\n".join([
                    "try { a(); } catch (e) {}",
                    "try {",
                    "  b();",
                    "} catch (err) {",
                    "  // ignore for now",
                    "",
                    "}",
                    "try {",
                    "  c();",
                    "} catch (err2)",
                    "{",
                    "  /* comment only */",
                    "}",
                    "try { d(); } catch (ok) { log(ok); }",
                ]) + "\n",
            )
            _write(
                root,
                "handlers.py",
                "\n".join([
                    "try: a()",
                    "except Exception: pass",
                    "try:",
                    "    b()",
                    "except ValueError:",
                    "    # swallow",
                    "",
                    "    pass",
                    "try:",
                    "    c()",
                    "except RuntimeError:",
                    "    handle()",
                ]) + "\n",
            )
            _write(
                root,
                "handlers.rb",
                "begin\n  a\nrescue StandardError\n  # ignore\nend\n",
            )
            # Fixture dir should honor is_false_positive()
            _write(root, "tests/fixture.py", "try: a()\nexcept Exception:\n    pass\n")

            res = scanner.scan_project(str(root))
            catches = [(f.file, f.line) for f in res.findings if f.category == "empty_catches"]
            self.assertEqual(
                catches,
                [
                    ("handlers.js", 1),
                    ("handlers.js", 4),
                    ("handlers.js", 10),
                    ("handlers.py", 2),
                    ("handlers.py", 5),
                    ("handlers.rb", 3),
                ],
            )


class TestSkippingAndFiltering(unittest.TestCase):
    def test_skip_suffixes_dirs_dotfiles_and_github(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "dist.min.js", "console.log('minified');")
            _write(root, "styles.min.css", "/* TODO: css */")
            _write(root, "app.bundle.js", "console.log('bundle');")
            _write(root, "archive.tar.gz", "console.log('tar');")
            _write(root, "types.d.ts", "// TODO: types")
            _write(root, "cypress/screenshots/fail.js", "console.log('shot');")
            _write(root, "apps/web/cypress/screenshots/a.js", "console.log('shot2');")
            _write(root, ".git/config", "password = '" + "dummy" + "_pass_123'")
            _write(root, ".DS_Store", b"\x00\x01\x02")
            _write(root, ".env.example", "API_KEY = '" + "dummy" + "_key_123456'")
            _write(root, ".gitignore", "# TODO: ignore")
            _write(
                root,
                ".github/workflows/deploy.yml",
                "env:\n  TOKEN: " + "ghp" + "_" + "0" * 26 + "\n",
            )
            _write(root, "vendor/lib.js", "console.log('root vendor');")
            _write(root, "packages/ui/vendor/nested/lib.js", "console.log('nested vendor');")
            _write(root, "src/clean.py", "def ok():\n    return 1\n")

            res = scanner.scan_project(str(root), exclude_globs=["vendor/**"])
            finding_files = {f.file for f in res.findings}
            self.assertEqual(finding_files, {".github/workflows/deploy.yml"})

    def test_max_file_bytes_and_binary_skip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "big.py", "# TODO: huge\n" + ("x = 1\n" * 100))
            _write(root, "blob.dat", b"TODO: hidden\x00binary")
            _write(root, "small.py", "# TODO: small\n")

            res = scanner.scan_project(str(root), max_file_bytes=200)
            self.assertEqual([f.file for f in res.findings], ["small.py"])

    def test_audit_ignore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, ".release-audit-ignore", "TODO.*PROJ-\\d+\n")
            _write(root, "app.py", "# TODO: PROJ-123 allowed\n# TODO: not allowed\n")

            res_filtered = scanner.scan_project(str(root))
            self.assertEqual([f.line for f in res_filtered.findings], [2])

            res_raw = scanner.scan_project(str(root), no_audit_ignore=True)
            self.assertEqual([f.line for f in res_raw.findings], [1, 2])


class TestFormatsStacksAndGit(unittest.TestCase):
    def test_detect_stacks_and_report_formats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "package.json", '{"name":"demo"}')
            _write(root, "pyproject.toml", '[project]\nname="demo"\n')
            _write(root, "Cargo.toml", '[package]\nname="demo"\n')
            _write(root, "go.mod", "module demo\n")
            _write(root, "Gemfile", 'source "https://rubygems.org"\n')
            _write(root, "src/app.py", "# TODO: fix me\n")
            _write(root, "src/app.ts", "console.log('x');\n")

            res = scanner.scan_project(str(root))
            self.assertEqual(
                res.detected_stacks,
                ["Node.js", "Rust", "Go", "Python", "Ruby"],
            )

            # Markdown TOC anchors match GitHub heading slugs
            md = scanner.format_markdown(res, str(root))
            self.assertIn("**Detected stacks:** Node.js, Rust, Go, Python, Ruby", md)
            toc_anchors = re.findall(r"- \[[^\]]+\]\(#([^)]+)\)", md)
            headings = re.findall(r"^## (.+)$", md, flags=re.MULTILINE)
            heading_slugs = {scanner._github_heading_slug(h) for h in headings}
            self.assertTrue(len(toc_anchors) >= 2)
            for anchor in toc_anchors:
                self.assertIn(anchor, heading_slugs)

            # JSON output
            payload = json.loads(scanner.format_json(res, str(root)))
            self.assertEqual(payload["detected_stacks"], res.detected_stacks)
            self.assertEqual(payload["total_findings"], 2)

            # SARIF 2.1.0 output
            sarif = json.loads(scanner.format_sarif(res, str(root)))
            self.assertEqual(sarif["version"], "2.1.0")
            self.assertIn("sarif-schema-2.1.0.json", sarif["$schema"])
            run = sarif["runs"][0]
            self.assertEqual(run["tool"]["driver"]["name"], "Sendit")
            self.assertEqual(len(run["results"]), 2)
            first = run["results"][0]
            self.assertIn(first["level"], ("error", "warning", "note"))
            self.assertIn("ruleId", first)
            loc = first["locations"][0]["physicalLocation"]
            self.assertIn("uri", loc["artifactLocation"])
            self.assertGreaterEqual(loc["region"]["startLine"], 1)

    def test_fail_on_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, "app.py", "# TODO: medium/high item\n")  # P1

            p0_gate = _run_cli(str(root), "--fail-on", "P0")
            self.assertEqual(p0_gate.returncode, 0)

            p1_gate = _run_cli(str(root), "--fail-on", "P1")
            self.assertEqual(p1_gate.returncode, 1)

            _write(root, "app.py", "breakpoint()\n")  # P0
            none_gate = _run_cli(str(root), "--fail-on", "none")
            self.assertEqual(none_gate.returncode, 0)

    def test_staged_and_diff_git_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.com",
            }

            def git(*cmd: str) -> None:
                subprocess.run(
                    ["git", "-C", str(root), *cmd],
                    check=True,
                    capture_output=True,
                    env=env,
                )

            git("init")
            _write(root, "old_bad.py", "# TODO: pre-existing\n")
            _write(root, "changed.py", "def ok():\n    return 1\n")
            git("add", "old_bad.py", "changed.py")
            git("commit", "-m", "initial")

            # Modify tracked file (unstaged) and stage a new file
            _write(root, "changed.py", "# TODO: unstaged change\n")
            _write(root, "staged_only.py", "breakpoint()\n")
            git("add", "staged_only.py")

            staged_res = scanner.scan_project(str(root), staged=True)
            self.assertEqual([f.file for f in staged_res.findings], ["staged_only.py"])

            diff_proc = _run_cli(str(root), "--diff", "HEAD", "--format", "json", "--fail-on", "none")
            self.assertEqual(diff_proc.returncode, 0, diff_proc.stderr)
            diff_json = json.loads(diff_proc.stdout)
            self.assertEqual(
                {f["file"] for f in diff_json["findings"]},
                {"changed.py", "staged_only.py"},
            )


if __name__ == "__main__":
    unittest.main()
