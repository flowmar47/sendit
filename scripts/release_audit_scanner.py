#!/usr/bin/env python3
"""
Sendit — Release Audit Scanner

Scans a codebase for patterns that indicate incomplete or non-production-ready code.
Generates a structured audit report with file paths, line numbers, and severity.

Usage:
    python release_audit_scanner.py <project-root> [--format markdown|json|sarif]
    python release_audit_scanner.py <project-root> --quick          # CI mode
    python release_audit_scanner.py <project-root> --fail-on P0
    python release_audit_scanner.py <project-root> --staged
    python release_audit_scanner.py <project-root> --diff main
    python release_audit_scanner.py <project-root> --exclude 'vendor/**,*.generated.*'

Output:
    Markdown (default): Human-readable report grouped by pattern
    JSON: Machine-readable report for CI integration
    SARIF: SARIF 2.1.0 report for GitHub Code Scanning / IDE integration
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Version & defaults
# ---------------------------------------------------------------------------
SCANNER_VERSION = "2.1.0"
DEFAULT_MAX_FILE_BYTES = 2_097_152  # 2 MiB

# ---------------------------------------------------------------------------
# Severity constants
# ---------------------------------------------------------------------------
P0 = "P0"  # blocker – must fix before release
P1 = "P1"  # high    – should fix before release
P2 = "P2"  # medium  – fix if time permits
P3 = "P3"  # low     – style / nice-to-have

SEVERITY_ORDER = {P0: 0, P1: 1, P2: 2, P3: 3}
SEVERITY_EMOJI = {P0: "🔴", P1: "🟡", P2: "🔵", P3: "⚪"}
VALID_SEVERITIES = (P0, P1, P2, P3)
FAIL_ON_CHOICES = (P0, P1, P2, P3, "none")

SARIF_LEVEL_MAP = {
    P0: "error",
    P1: "warning",
    P2: "note",
    P3: "note",
}

JS_FAMILY_EXTS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte")

# ---------------------------------------------------------------------------
# Pattern definitions
# ---------------------------------------------------------------------------
PATTERNS: dict[str, dict] = {
    "hardcoded_secrets": {
        "patterns": [
            r'''(?i)(?:aws_secret_access_key|aws_access_key_id|secret_key|api_key|private_key|app_secret|client_secret|access_token|auth_token|password|passwd|secret)\s*[:=]\s*["'][^"']{8,}["']''',
            r'''(?i)(?:AKIA|ABIA|ACCA|AGPA|AIDA|AIPA|ANPA|ANVA|APKA|AROA|ASCA|ASIA)[0-9A-Z]{16}''',
            r'''(?i)sk_live_[0-9a-zA-Z]{24,}''',           # Stripe live key
            r'''(?i)sk_test_[0-9a-zA-Z]{24,}''',           # Stripe test key
            r'''\bsk-ant-[A-Za-z0-9_-]{20,}''',            # Anthropic API key
            r'''(?i)sk-[a-zA-Z0-9]{20,}''',                # Generic AI/API key
            r'''\bgh[pousr]_[A-Za-z0-9_]{20,}''',          # GitHub classic/OAuth/App token
            r'''\bgithub_pat_[A-Za-z0-9_]{20,}''',         # GitHub fine-grained PAT
            r'''AIza[0-9A-Za-z_-]{35}''',                  # Google API key
            r'''\bxox[baprs]-[A-Za-z0-9-]{10,}''',         # Slack token
            r'''-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----''',  # PEM private key header
            r'''(?i)(?:postgres|postgresql|mysql|mongodb(?:\+srv)?|redis)://[^:\s/]+:[^@\s]+@''',
        ],
        "severity": P0,
        "description": "Hardcoded secrets or credentials",
        "file_extensions": None,
    },
    "debug_statements": {
        "patterns": [],
        "extension_patterns": {
            JS_FAMILY_EXTS: [
                r"(?i)console\.(log|warn|info|debug|dir|table|trace|assert|count|group)\s*\(",
            ],
            (".py",): [
                r"\bbreakpoint\s*\(",
                r"\bpdb\.set_trace\s*\(",
            ],
            (".rs",): [
                r"\bdbg!\s*\(",
                r"\btodo!\s*\(",
                r"\bunimplemented!\s*\(",
            ],
            (".rb",): [
                r"\bbinding\.pry\b",
                r"\bbyebug\b",
            ],
            (".php",): [
                r"\b(?:var_dump|dd)\s*\(",
            ],
        },
        "severity": P0,
        "description": "Debug statements or unimplemented stubs left in source code",
        "file_extensions": [*JS_FAMILY_EXTS, ".py", ".rs", ".rb", ".php"],
    },
    "console_error": {
        "patterns": [
            r"(?i)console\.error\s*\(",
        ],
        "severity": P2,
        "description": "Console error statements (informational — may be intentional)",
        "file_extensions": list(JS_FAMILY_EXTS),
    },
    "debugger_statements": {
        "patterns": [
            r"(?<!\w)debugger\s*;?\s*($|//|/\*)",
            r"(?<!\w)debugger\s*\n",
        ],
        "severity": P0,
        "description": "Debugger breakpoint left in source code",
        "file_extensions": list(JS_FAMILY_EXTS),
    },
    "test_only_blocks": {
        "patterns": [
            r"\.only\s*\(",                       # .only(  (Cypress, Playwright, Jest)
            r"\.skip\s*\(",                       # .skip() / describe.skip() (Playwright, Jest)
            r"\bfit\s*\(",                        # Jest focused test
            r"\bfdescribe\s*\(",                  # Jest focused describe
            r"\bxit\s*\(",                        # Jest xit()
            r"\bxdescribe\s*\(",                  # Jest xdescribe()
            r"\bfocus\s*\(",                      # Playwright/Mocha focus
            r"\bFocus\s*\(",                      # Go test focus
            r"@pytest\.mark\.skip",               # Python pytest skip
        ],
        "severity": P0,
        "description": "Test .only / focus directives that skip other tests",
        "file_extensions": [*JS_FAMILY_EXTS, ".rb", ".go", ".py"],
    },
    "empty_catches": {
        "patterns": [
            # JS/TS/Java/C#/Go/PHP: catch (...) { } or catch { } (one liner)
            r"catch\s*(?:\([^)]*\))?\s*\{\s*\}",
            # Python one-liner: except Exception: pass
            r"except\s+\w+\s*(?:as\s+\w+)?\s*:\s*pass",
            # Python one-liner: except: pass
            r"except\s*:\s*pass",
        ],
        "severity": P1,
        "description": "Empty catch/except blocks that swallow errors",
        "file_extensions": [*JS_FAMILY_EXTS, ".py", ".java", ".cs", ".go", ".rb", ".php"],
    },
    "TODO_comments": {
        "patterns": [
            r"(?i)\bTODO\s*[:\-(]",
            r"(?i)\bFIXME\s*[:\-(]",
            r"(?i)\bHACK\s*[:\-(]",
            r"(?i)\bXXX\s*[:\-(]",
            r"(?i)\bTEMP\b",
            r"(?i)\bSTUB\b",
            r"(?i)//\s*TODO",
            r"(?i)#\s*TODO",
            r"(?i)/\*\s*TODO",
            r"(?i)\{\s*/\*\s*TODO",
        ],
        "severity": P1,
        "description": "Incomplete work marked with TODO/FIXME",
        "file_extensions": None,
    },
    "placeholder_text": {
        "patterns": [
            r'(?i)"[^"]*Lorem\s+ipsum[^"]*"',
            r'(?i)"[^"]*Coming\s+soon[^"]*"',
            r'(?i)"[^"]*Not\s+implemented[^"]*"',
            r'(?i)"[^"]*Under\s+construction[^"]*"',
            r"(?i)'[^']*Lorem\s+ipsum[^']*'",
            r"(?i)'[^']*Coming\s+soon[^']*'",
            r"(?i)'[^']*Not\s+implemented[^']*'",
            r"(?i)'[^']*Under\s+construction[^']*'",
            r"(?i)`[^`]*Lorem\s+ipsum[^`]*`",
            r"(?i)`[^`]*Coming\s+soon[^`]*`",
            r"(?i)`[^`]*Not\s+implemented[^`]*`",
            r"(?i)`[^`]*Under\s+construction[^`]*`",
        ],
        "severity": P1,
        "description": "Placeholder text in UI strings",
        "file_extensions": [*JS_FAMILY_EXTS, ".html", ".css", ".scss", ".less", ".json", ".py"],
    },
    "hardcoded_urls": {
        "patterns": [
            r"(?i)https?://localhost:",
            r"(?i)https?://127\.0\.0\.1:",
            r"(?i)https?://example\.com",
            r"(?i)https?://www\.example\.com",
            r"(?i)http://0\.0\.0\.0:",
        ],
        "severity": P1,
        "description": "Hardcoded localhost or example URLs",
        "file_extensions": None,
    },
    "commented_code": {
        "patterns": [],  # handled via block detection, not line regex
        "severity": P2,
        "description": "Blocks of 3+ consecutive commented-out code lines",
        "file_extensions": None,
    },
    "large_files": {
        "patterns": [],  # handled via file-size check, not line regex
        "severity": P2,
        "description": "Files exceeding the line-count threshold",
        "file_extensions": None,
    },
}


def _compile_patterns(raw_patterns: dict[str, dict]) -> dict[str, dict]:
    """Pre-compile all regex patterns in PATTERNS once at module load."""
    compiled: dict[str, dict] = {}
    for category, config in raw_patterns.items():
        entry = dict(config)
        entry["compiled_patterns"] = [
            (pat, re.compile(pat)) for pat in config.get("patterns", [])
        ]
        if "extension_patterns" in config:
            entry["compiled_extension_patterns"] = {
                exts: [(pat, re.compile(pat)) for pat in pats]
                for exts, pats in config["extension_patterns"].items()
            }
        compiled[category] = entry
    return compiled


COMPILED_PATTERNS: dict[str, dict] = _compile_patterns(PATTERNS)

# Patterns that indicate a match is documentation/commentary about the
# pattern itself, not an actual offence in production code.
SKIP_REGEX_PATTERNS: list[re.Pattern] = [
    re.compile(r"e\.g\.,"),
    re.compile(r"example:"),
    re.compile(r"documentation"),
    re.compile(r"look for ", re.IGNORECASE),
    re.compile(r"zero occurrences", re.IGNORECASE),
    re.compile(r"remove placeholder|stub function|commented.out", re.IGNORECASE),
]

# Files and directories to skip
SKIP_DIRS = {
    "node_modules", ".git", ".svn", ".hg", ".next", "dist", "build", "out",
    ".vercel", ".turbo", "coverage", ".nyc_output", ".cache", "storybook-static",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox",
    ".venv", "venv", "env", ".env", ".idea", ".vscode",
    ".svelte-kit", ".output", ".nuxt", ".netlify", ".astro", ".docusaurus",
    ".vite", "playwright-report", "cypress/screenshots",
}
_SINGLE_SKIP_DIRS = {d for d in SKIP_DIRS if "/" not in d}
_MULTI_SKIP_DIRS = {d.strip("/") for d in SKIP_DIRS if "/" in d}

SKIP_FILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb",
    ".env.example", ".env.template", ".gitignore", ".dockerignore",
    ".gitattributes", ".gitmodules", ".editorconfig", ".DS_Store",
    ".eslintignore", ".prettierignore", ".release-audit-ignore",
    "CHANGELOG.md", "LICENSE", "README.md",
}

SKIP_EXTENSIONS = {
    ".lock", ".map",
    ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico",
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
    ".mp3", ".mp4", ".wav", ".webm", ".ogg",
    ".pdf", ".zip", ".gz", ".bz2", ".xz", ".7z",
    ".pyc", ".pyo", ".so", ".dylib", ".dll", ".exe", ".wasm",
}

SKIP_SUFFIXES = (
    ".min.js",
    ".min.css",
    ".bundle.js",
    ".tar.gz",
    ".d.ts",
)

# Regex to detect commented-out code (language-aware heuristics)
_COMMENT_LINE_RE = re.compile(
    r"^\s*"                        # leading whitespace
    r"(?:"                         # comment prefix alternatives
    r"//|"                         #   C-style single-line
    r"#|"                          #   Python / shell
    r"--\s?|"                      #   SQL
    r"<!--"                        #   HTML comment open
    r")"
    r"\s*"                         # optional space after comment marker
)
_CODE_INDICATORS = re.compile(
    r"(?:"
    r"\b(if|else|for|while|return|import|export|const|let|var|def|class|function)\b"
    r"|"
    r"[=;{}<>]\s*"              # operators / punctuation
    r"|"
    r"\b\w+\s*\("                # function call
    r")"
)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------
@dataclass
class Finding:
    category: str
    severity: str
    description: str
    pattern: str
    file: str
    line: int
    content: str


@dataclass
class ScanResult:
    findings: list[Finding] = field(default_factory=list)
    files_scanned: int = 0
    files_skipped: int = 0
    duration_seconds: float = 0.0
    project_root: str = ""
    detected_stacks: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Stack detection
# ---------------------------------------------------------------------------
def detect_stacks(root: Path) -> list[str]:
    """Detect technology stacks present in *root* based on manifest files."""
    stacks: list[str] = []

    if (root / "package.json").is_file():
        stacks.append("Node.js")
    if (root / "Cargo.toml").is_file():
        stacks.append("Rust")
    if (root / "go.mod").is_file():
        stacks.append("Go")
    if (
        (root / "pyproject.toml").is_file()
        or (root / "requirements.txt").is_file()
        or (root / "setup.py").is_file()
        or (root / "setup.cfg").is_file()
    ):
        stacks.append("Python")
    if (root / "Gemfile").is_file():
        stacks.append("Ruby")
    if (root / "pubspec.yaml").is_file():
        stacks.append("Flutter/Dart")
    if (root / "composer.json").is_file():
        stacks.append("PHP")
    if (
        (root / "pom.xml").is_file()
        or (root / "build.gradle").is_file()
        or (root / "build.gradle.kts").is_file()
    ):
        stacks.append("Java/JVM")
    if (root / "Package.swift").is_file() or any(
        p.suffix in (".xcodeproj", ".xcworkspace") for p in root.iterdir()
    ) if root.is_dir() else False:
        stacks.append("Apple")

    return stacks


# ---------------------------------------------------------------------------
# Glob matching, .gitignore & .release-audit-ignore parsing
# ---------------------------------------------------------------------------
_GLOB_CACHE: dict[str, re.Pattern] = {}


def _compile_glob(pattern: str) -> re.Pattern:
    """Compile a gitignore/exclude glob (with recursive '**') into a regex."""
    cached = _GLOB_CACHE.get(pattern)
    if cached is not None:
        return cached

    pat = pattern.replace("\\", "/").strip()
    anchored = pat.startswith("/")
    pat = pat.lstrip("/").rstrip("/")

    parts: list[str] = []
    i = 0
    n = len(pat)
    while i < n:
        if pat[i : i + 3] == "**/":
            parts.append("(?:.+/)?")
            i += 3
        elif pat[i : i + 2] == "**":
            parts.append(".*")
            i += 2
        elif pat[i] == "*":
            parts.append("[^/]*")
            i += 1
        elif pat[i] == "?":
            parts.append("[^/]")
            i += 1
        elif pat[i] == "[":
            j = i + 1
            if j < n and pat[j] in ("!", "^"):
                j += 1
            if j < n and pat[j] == "]":
                j += 1
            while j < n and pat[j] != "]":
                j += 1
            if j >= n:
                parts.append(r"\[")
                i += 1
            else:
                inner = pat[i + 1 : j]
                if inner.startswith("!"):
                    inner = "^" + inner[1:]
                parts.append(f"[{inner}]")
                i = j + 1
        else:
            parts.append(re.escape(pat[i]))
            i += 1

    body = "".join(parts)
    regex_str = f"^{body}$" if anchored else f"(?:^|/){body}$"
    compiled = re.compile(regex_str)
    _GLOB_CACHE[pattern] = compiled
    return compiled


def matches_glob(rel_posix: str, pattern: str) -> bool:
    """Return True if POSIX *rel_posix* matches glob *pattern* (supports '**')."""
    pat = pattern.replace("\\", "/").strip()
    if not pat:
        return False
    return bool(_compile_glob(pat).search(rel_posix))


def parse_gitignore(root: Path) -> list[str]:
    """Read .gitignore from *root* and return a list of glob patterns."""
    gitignore_path = root / ".gitignore"
    patterns: list[str] = []
    if not gitignore_path.is_file():
        return patterns
    with open(gitignore_path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):      # blank / comment
                continue
            if line.startswith("!"):                    # negation – skip for simplicity
                continue
            if line.endswith("/"):
                line = line[:-1]
            patterns.append(line)
    return patterns


def matches_gitignore_pattern(rel_path: str, patterns: list[str]) -> bool:
    """Return True if *rel_path* matches any .gitignore pattern."""
    rel_posix = rel_path.replace("\\", "/")
    rel_parts = rel_posix.split("/")
    for pat in patterns:
        clean = pat.lstrip("/").rstrip("/")
        if not clean:
            continue
        if matches_glob(rel_posix, pat):
            return True
        if "/" not in clean and clean in rel_parts[:-1]:
            return True
    return False


def parse_audit_ignore(root: Path) -> list[re.Pattern]:
    """Read .release-audit-ignore from *root* and return compiled regex patterns.

    Each non-empty, non-comment line is treated as a regex pattern.
    """
    audit_ignore_path = root / ".release-audit-ignore"
    patterns: list[re.Pattern] = []
    if not audit_ignore_path.is_file():
        return patterns
    with open(audit_ignore_path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                patterns.append(re.compile(line))
            except re.error:
                pass
    return patterns


# ---------------------------------------------------------------------------
# File filtering
# ---------------------------------------------------------------------------
def should_skip_file(
    file_path: Path,
    *,
    exclude_globs: list[str] | None = None,
    gitignore_patterns: list[str] | None = None,
    scanner_path: Path | None = None,
    root: Path | None = None,
) -> bool:
    """Determine if a file should be skipped during scanning."""
    if root is not None:
        try:
            rel = file_path.relative_to(root)
        except ValueError:
            rel = file_path
    else:
        rel = file_path

    rel_posix = rel.as_posix()
    rel_parts = rel.parts

    # Single-segment skip dirs (parent directory segments only)
    if any(part in _SINGLE_SKIP_DIRS for part in rel_parts[:-1]):
        return True

    # Multi-segment skip dirs (e.g. "cypress/screenshots")
    padded_rel = f"/{rel_posix}"
    if any(f"/{multi_dir}/" in padded_rel for multi_dir in _MULTI_SKIP_DIRS):
        return True

    if file_path.name in SKIP_FILES:
        return True

    lower_name = file_path.name.lower()
    if lower_name.endswith(SKIP_SUFFIXES):
        return True
    if file_path.suffix.lower() in SKIP_EXTENSIONS:
        return True

    # Skip dotfiles (e.g. .DS_Store, .env.example, .gitignore) while still
    # allowing non-dot files inside .github/ (like .github/workflows/*.yml).
    if file_path.name.startswith("."):
        return True

    if exclude_globs:
        for g in exclude_globs:
            if matches_glob(rel_posix, g):
                return True

    if gitignore_patterns:
        if matches_gitignore_pattern(rel_posix, gitignore_patterns):
            return True

    # Never scan the scanner itself
    if scanner_path and file_path.resolve() == scanner_path:
        return True

    return False


def _is_binary_or_oversized(file_path: Path, max_file_bytes: int) -> bool:
    """Return True if *file_path* exceeds *max_file_bytes* or contains null bytes."""
    try:
        if file_path.stat().st_size > max_file_bytes:
            return True
        with open(file_path, "rb") as fh:
            sample = fh.read(8192)
        return b"\x00" in sample
    except OSError:
        return True


# ---------------------------------------------------------------------------
# False-positive filtering
# ---------------------------------------------------------------------------
def is_false_positive(line: str, relative_path: str, scanner_filename: str) -> bool:
    """Return True if *line* looks like a documentation / meta reference."""
    rel_posix = relative_path.replace("\\", "/")

    # Skip findings in documentation files
    doc_exts = {".md", ".mdx", ".rst", ".txt"}
    if Path(rel_posix).suffix.lower() in doc_exts:
        return True

    # Skip findings in test fixture directories
    fixture_dirs = {"test", "tests", "__fixtures__", "__snapshots__"}
    if any(part in fixture_dirs for part in Path(rel_posix).parts[:-1]):
        return True

    # Lines that are documenting patterns themselves
    for pat in SKIP_REGEX_PATTERNS:
        if pat.search(line):
            return True

    # Lines inside regex definitions in this scanner
    stripped = line.strip()
    if stripped.startswith('r"') and any(
        kw in stripped for kw in ("TODO", "FIXME", "HACK", "XXX", "TEMP", "STUB")
    ):
        if r"\b" in stripped or r"\s" in stripped:
            return True

    # Markdown table rows that reference patterns
    if "|" in stripped and any(
        kw in stripped for kw in ("TODO", "FIXME", "Lorem", "Coming soon", "console.log", "localhost")
    ):
        return True

    return False


# ---------------------------------------------------------------------------
# Scanning helpers
# ---------------------------------------------------------------------------
def _read_file_lines(file_path: Path) -> list[str] | None:
    """Read lines from a file; return None on failure."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.readlines()
    except OSError:
        return None


def _get_category_patterns(config: dict, ext: str) -> list[tuple[str, re.Pattern]]:
    """Return compiled (pattern_str, compiled_regex) pairs for *ext*."""
    patterns: list[tuple[str, re.Pattern]] = []
    if "compiled_patterns" in config:
        patterns.extend(config["compiled_patterns"])
    elif config.get("patterns"):
        patterns.extend((p, re.compile(p)) for p in config["patterns"])

    if "compiled_extension_patterns" in config:
        for exts, ext_pats in config["compiled_extension_patterns"].items():
            if ext in exts:
                patterns.extend(ext_pats)
    elif "extension_patterns" in config:
        for exts, ext_pats in config["extension_patterns"].items():
            if ext in exts:
                patterns.extend((p, re.compile(p)) for p in ext_pats)

    return patterns


def scan_file_regex(
    file_path: Path,
    relative_path: str,
    lines: list[str],
    scanner_filename: str,
    categories: dict[str, dict],
) -> list[Finding]:
    """Scan a file using pre-compiled per-line regex patterns."""
    matches: list[Finding] = []
    ext = file_path.suffix.lower()

    for category, config in categories.items():
        if config["file_extensions"] is not None and ext not in config["file_extensions"]:
            continue

        compiled_list = _get_category_patterns(config, ext)
        if not compiled_list:
            continue

        for line_num, line in enumerate(lines, start=1):
            for pattern_str, compiled_re in compiled_list:
                if compiled_re.search(line):
                    content = line.strip()[:120]
                    if is_false_positive(content, relative_path, scanner_filename):
                        continue
                    matches.append(Finding(
                        category=category,
                        severity=config["severity"],
                        description=config["description"],
                        pattern=pattern_str,
                        file=relative_path,
                        line=line_num,
                        content=content,
                    ))
                    break  # first match per line per category

    return matches


def scan_commented_code(
    file_path: Path,
    relative_path: str,
    lines: list[str],
) -> list[Finding]:
    """Detect blocks of 3+ consecutive commented-out code lines."""
    findings: list[Finding] = []
    ext = file_path.suffix.lower()
    code_exts = {
        ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte",
        ".java", ".c", ".cpp", ".h", ".go", ".rb", ".rs", ".php", ".cs",
    }
    if ext not in code_exts:
        return findings

    config = PATTERNS["commented_code"]
    block_start: int | None = None
    block_count = 0

    for i, line in enumerate(lines):
        if _COMMENT_LINE_RE.match(line) and _CODE_INDICATORS.search(line):
            if block_start is None:
                block_start = i + 1
            block_count += 1
        else:
            if block_count >= 3:
                findings.append(Finding(
                    category="commented_code",
                    severity=config["severity"],
                    description=config["description"],
                    pattern="consecutive_commented_code",
                    file=relative_path,
                    line=block_start,
                    content=f"{block_count}-line block of commented-out code",
                ))
            block_start = None
            block_count = 0

    if block_count >= 3:
        findings.append(Finding(
            category="commented_code",
            severity=config["severity"],
            description=config["description"],
            pattern="consecutive_commented_code",
            file=relative_path,
            line=block_start,
            content=f"{block_count}-line block of commented-out code",
        ))

    return findings


_PY_EXCEPT_HEAD_RE = re.compile(r"^\s*except\b[^:]*:\s*(?:#.*)?$")
_RB_RESCUE_HEAD_RE = re.compile(r"^\s*rescue\b.*$")
_BRACE_CATCH_OPEN_RE = re.compile(
    r"\bcatch\b(?:\s*\([^)]*\))?\s*\{\s*(?://.*|/\*.*\*/\s*)?$"
)
_BRACE_CATCH_HEAD_RE = re.compile(r"\bcatch\b(?:\s*\([^)]*\))?\s*(?://.*)?$")


def _strip_c_comments(line: str, in_block_comment: bool) -> tuple[str, bool]:
    """Strip C-style // and /* ... */ comments from *line*."""
    out: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        if in_block_comment:
            end = line.find("*/", i)
            if end == -1:
                return "".join(out), True
            in_block_comment = False
            i = end + 2
        else:
            if line[i : i + 2] == "//":
                break
            if line[i : i + 2] == "/*":
                in_block_comment = True
                i += 2
            else:
                out.append(line[i])
                i += 1
    return "".join(out), in_block_comment


def scan_empty_catches(
    file_path: Path,
    relative_path: str,
    lines: list[str],
    *,
    scanner_filename: str = "",
    already_matched_lines: set[int] | None = None,
) -> list[Finding]:
    """Detect empty catch/except/rescue blocks spanning multiple lines.

    Handles blank lines and comment-only bodies, deduplicates against
    single-line matches on the same line, and honors is_false_positive().
    """
    findings: list[Finding] = []
    ext = file_path.suffix.lower()
    config = PATTERNS["empty_catches"]
    brace_exts = {*JS_FAMILY_EXTS, ".java", ".cs", ".go", ".php"}

    if ext not in ({".py", ".rb"} | brace_exts):
        return findings

    matched_lines = set(already_matched_lines) if already_matched_lines else set()
    total = len(lines)

    for i in range(total):
        line_num = i + 1
        if line_num in matched_lines:
            continue

        raw_line = lines[i]
        stripped = raw_line.strip()

        if ext == ".py" and _PY_EXCEPT_HEAD_RE.match(raw_line):
            base_indent = len(raw_line) - len(raw_line.lstrip())
            j = i + 1
            while j < total:
                cand = lines[j].strip()
                if not cand or cand.startswith("#"):
                    j += 1
                    continue
                break
            if j < total:
                cand = lines[j].strip()
                cand_indent = len(lines[j]) - len(lines[j].lstrip())
                if cand_indent > base_indent and cand in ("pass", "..."):
                    k = j + 1
                    while k < total:
                        nxt = lines[k].strip()
                        if not nxt or nxt.startswith("#"):
                            k += 1
                            continue
                        break
                    is_only_stmt = (
                        k >= total
                        or (len(lines[k]) - len(lines[k].lstrip())) <= base_indent
                    )
                    if is_only_stmt:
                        content = f"{stripped} / {cand}"[:120]
                        if not is_false_positive(content, relative_path, scanner_filename):
                            findings.append(Finding(
                                category="empty_catches",
                                severity=config["severity"],
                                description=config["description"],
                                pattern="multiline_empty_except",
                                file=relative_path,
                                line=line_num,
                                content=content,
                            ))
                            matched_lines.add(line_num)

        elif ext == ".rb" and _RB_RESCUE_HEAD_RE.match(raw_line):
            j = i + 1
            while j < total:
                cand = lines[j].strip()
                if not cand or cand.startswith("#"):
                    j += 1
                    continue
                break
            if j < total and lines[j].strip() == "end":
                content = f"{stripped} / end"[:120]
                if not is_false_positive(content, relative_path, scanner_filename):
                    findings.append(Finding(
                        category="empty_catches",
                        severity=config["severity"],
                        description=config["description"],
                        pattern="multiline_empty_rescue",
                        file=relative_path,
                        line=line_num,
                        content=content,
                    ))
                    matched_lines.add(line_num)

        elif ext in brace_exts:
            body_start: int | None = None
            if _BRACE_CATCH_OPEN_RE.search(raw_line):
                body_start = i + 1
            elif _BRACE_CATCH_HEAD_RE.search(raw_line):
                j = i + 1
                in_comment = False
                while j < total and j <= i + 5:
                    cleaned, in_comment = _strip_c_comments(lines[j], in_comment)
                    cleaned_s = cleaned.strip()
                    if not cleaned_s:
                        j += 1
                        continue
                    if cleaned_s == "{":
                        body_start = j + 1
                    break

            if body_start is not None:
                in_comment = False
                j = body_start
                limit = min(total, body_start + 100)
                while j < limit:
                    cleaned, in_comment = _strip_c_comments(lines[j], in_comment)
                    cleaned_s = cleaned.strip()
                    if not cleaned_s:
                        j += 1
                        continue
                    if cleaned_s in ("}", "};"):
                        content = f"{stripped} {{ }}"[:120]
                        if not is_false_positive(content, relative_path, scanner_filename):
                            findings.append(Finding(
                                category="empty_catches",
                                severity=config["severity"],
                                description=config["description"],
                                pattern="multiline_empty_catch",
                                file=relative_path,
                                line=line_num,
                                content=content,
                            ))
                            matched_lines.add(line_num)
                    break

    return findings


def scan_large_file(
    file_path: Path,
    relative_path: str,
    lines: list[str],
    threshold: int,
) -> list[Finding]:
    """Flag files that exceed the line-count threshold."""
    count = len(lines)
    if count > threshold:
        config = PATTERNS["large_files"]
        return [Finding(
            category="large_files",
            severity=config["severity"],
            description=config["description"],
            pattern="large_file_threshold",
            file=relative_path,
            line=1,
            content=f"{count} lines (threshold: {threshold})",
        )]
    return []


# ---------------------------------------------------------------------------
# Git changed-files helper
# ---------------------------------------------------------------------------
def get_git_changed_files(
    root: Path,
    *,
    staged: bool = False,
    diff_ref: str | None = None,
) -> list[Path]:
    """Return paths of changed files in *root* using git diff."""
    cmd = ["git", "-C", str(root), "diff"]
    if staged:
        cmd.append("--cached")
    cmd.extend(["--name-only", "-z", "--diff-filter=ACMR", "--relative"])
    if diff_ref:
        cmd.append(diff_ref)

    proc = subprocess.run(cmd, capture_output=True, check=False)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(err or f"git diff exited with code {proc.returncode}")

    raw = proc.stdout.decode("utf-8", errors="replace")
    return [root / p for p in raw.split("\0") if p]


# ---------------------------------------------------------------------------
# Project scan
# ---------------------------------------------------------------------------
def scan_project(
    project_root: str,
    *,
    exclude_globs: list[str] | None = None,
    gitignore_patterns: list[str] | None = None,
    quick_mode: bool = False,
    large_file_threshold: int = 500,
    severity_threshold: str = P3,
    no_audit_ignore: bool = False,
    staged: bool = False,
    diff_ref: str | None = None,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> ScanResult:
    """Scan the project directory (or git-changed files when staged/diff_ref set)."""
    root = Path(project_root).resolve()
    if not root.exists():
        print(f"Error: Directory not found: {project_root}", file=sys.stderr)
        sys.exit(1)

    start = time.monotonic()
    scanner_path = Path(__file__).resolve()
    scanner_filename = scanner_path.name
    result = ScanResult(
        project_root=str(root),
        detected_stacks=detect_stacks(root),
    )

    # Determine which categories are active
    active_categories = dict(COMPILED_PATTERNS)
    if quick_mode:
        active_categories.pop("large_files", None)
        active_categories.pop("commented_code", None)

    threshold_rank = SEVERITY_ORDER.get(severity_threshold, 3)
    active_categories = {
        k: v for k, v in active_categories.items()
        if SEVERITY_ORDER.get(v["severity"], 3) <= threshold_rank
    }

    regex_categories = {
        k: v for k, v in active_categories.items()
        if v.get("compiled_patterns") or v.get("compiled_extension_patterns")
    }
    do_commented_code = "commented_code" in active_categories
    do_empty_catches = "empty_catches" in active_categories
    do_large_files = "large_files" in active_categories

    if staged or diff_ref:
        try:
            candidate_files = get_git_changed_files(
                root, staged=staged, diff_ref=diff_ref
            )
        except RuntimeError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            sys.exit(2)
    else:
        candidate_files = root.rglob("*")

    for file_path in candidate_files:
        if not file_path.is_file():
            continue

        if should_skip_file(
            file_path,
            exclude_globs=exclude_globs,
            gitignore_patterns=gitignore_patterns,
            scanner_path=scanner_path,
            root=root,
        ):
            result.files_skipped += 1
            continue

        if _is_binary_or_oversized(file_path, max_file_bytes):
            result.files_skipped += 1
            continue

        result.files_scanned += 1
        relative_path = file_path.relative_to(root).as_posix()
        lines = _read_file_lines(file_path)
        if lines is None:
            continue

        regex_findings = scan_file_regex(
            file_path, relative_path, lines, scanner_filename, regex_categories
        )
        result.findings.extend(regex_findings)

        if do_commented_code:
            result.findings.extend(
                scan_commented_code(file_path, relative_path, lines)
            )

        if do_empty_catches:
            single_line_catches = {
                f.line for f in regex_findings if f.category == "empty_catches"
            }
            result.findings.extend(
                scan_empty_catches(
                    file_path,
                    relative_path,
                    lines,
                    scanner_filename=scanner_filename,
                    already_matched_lines=single_line_catches,
                )
            )

        if do_large_files:
            result.findings.extend(
                scan_large_file(file_path, relative_path, lines, large_file_threshold)
            )

    result.duration_seconds = round(time.monotonic() - start, 3)
    result.findings.sort(
        key=lambda f: (SEVERITY_ORDER.get(f.severity, 99), f.file, f.line)
    )

    if not no_audit_ignore:
        audit_patterns = parse_audit_ignore(root)
        if audit_patterns:
            result.findings = [
                f for f in result.findings
                if not any(
                    p.search(f.content) or p.search(f.file)
                    for p in audit_patterns
                )
            ]

    return result


# ---------------------------------------------------------------------------
# Output formatters
# ---------------------------------------------------------------------------
def _github_heading_slug(heading_text: str) -> str:
    """Convert a Markdown heading text (without leading '# ') to a GitHub slug."""
    cleaned = re.sub(r"[^\w\s-]", "", heading_text.strip().lower(), flags=re.UNICODE)
    return re.sub(r" ", "-", cleaned)


def format_markdown(result: ScanResult, project_root: str) -> str:
    """Format findings as a Markdown report."""
    lines: list[str] = []
    findings = result.findings
    project_name = Path(result.project_root or project_root).resolve().name
    stacks_str = ", ".join(result.detected_stacks) if result.detected_stacks else "none"

    lines.append("# Release Audit Report\n")
    lines.append(f"**Project:** `{project_name}`  ")
    lines.append(f"**Root:** `{result.project_root}`  ")
    lines.append(f"**Detected stacks:** {stacks_str}  ")
    lines.append(f"**Total findings:** {len(findings)}  ")
    lines.append(f"**Files scanned:** {result.files_scanned} | **Skipped:** {result.files_skipped}  ")
    lines.append(f"**Duration:** {result.duration_seconds}s\n")
    lines.append("---\n")

    if not findings:
        lines.append("\n## ✅ Result: CLEAN\n")
        lines.append("No production-blocking patterns found. Codebase is ready for release.\n")
        return "\n".join(lines)

    by_category: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        by_category[f.category].append(f)

    sorted_categories = sorted(
        by_category,
        key=lambda c: (SEVERITY_ORDER.get(by_category[c][0].severity, 99), c),
    )

    lines.append("## Table of Contents\n")
    for cat in sorted_categories:
        cat_findings = by_category[cat]
        count = len(cat_findings)
        display_name = cat.replace("_", " ").title()
        emoji = SEVERITY_EMOJI.get(cat_findings[0].severity, "⚪")
        heading_text = f"{emoji} {display_name} ({count} finding{'s' if count != 1 else ''})"
        anchor = _github_heading_slug(heading_text)
        lines.append(f"- [{emoji} {display_name} ({count})](#{anchor})")
    lines.append("")

    for cat in sorted_categories:
        cat_findings = by_category[cat]
        display_name = cat.replace("_", " ").title()
        count = len(cat_findings)
        primary_sev = cat_findings[0].severity
        emoji = SEVERITY_EMOJI.get(primary_sev, "⚪")

        lines.append(f"\n## {emoji} {display_name} ({count} finding{'s' if count != 1 else ''})\n")

        sev_counts: dict[str, int] = defaultdict(int)
        for f in cat_findings:
            sev_counts[f.severity] += 1
        breakdown = ", ".join(
            f"{SEVERITY_EMOJI.get(s, '?')} {s}: {c}"
            for s, c in sorted(sev_counts.items(), key=lambda x: SEVERITY_ORDER[x[0]])
        )
        lines.append(f"*Severity breakdown: {breakdown}*\n")

        for f in cat_findings:
            f_emoji = SEVERITY_EMOJI.get(f.severity, "⚪")
            lines.append(f"- {f_emoji} **{f.severity}** `{f.file}:{f.line}`")
            lines.append(f"  - {f.content}")
        lines.append("")

    counts = defaultdict(int)
    for f in findings:
        counts[f.severity] += 1

    lines.append("\n---\n")
    lines.append("\n## Summary\n")
    for sev in (P0, P1, P2, P3):
        c = counts.get(sev, 0)
        if c:
            label = {P0: "blocker", P1: "high", P2: "medium", P3: "low"}[sev]
            lines.append(f"- {SEVERITY_EMOJI[sev]} **{c}** {sev} ({label})")

    if counts.get(P0, 0) > 0:
        lines.append(f"\n**Status: 🔴 BLOCKED** — {counts[P0]} blocker(s) must be resolved.")
    elif counts.get(P1, 0) > 0:
        lines.append(f"\n**Status: 🟡 CAUTION** — {counts[P1]} high-severity issue(s) should be resolved.")
    else:
        lines.append("\n**Status: ✅ APPROVED** — No blockers. Proceed with release.")

    lines.append("\n---\n")
    lines.append(f"*Scanned {result.files_scanned} files ({result.files_skipped} skipped) in {result.duration_seconds}s*\n")

    return "\n".join(lines)


def format_json(result: ScanResult, project_root: str) -> str:
    """Format findings as JSON."""
    counts: dict[str, int] = defaultdict(int)
    for f in result.findings:
        counts[f.severity] += 1

    report = {
        "project": Path(result.project_root or project_root).resolve().name,
        "path": result.project_root,
        "detected_stacks": result.detected_stacks,
        "total_findings": len(result.findings),
        "files_scanned": result.files_scanned,
        "files_skipped": result.files_skipped,
        "duration_seconds": result.duration_seconds,
        "summary": {
            "P0_blocker": counts.get(P0, 0),
            "P1_high": counts.get(P1, 0),
            "P2_medium": counts.get(P2, 0),
            "P3_low": counts.get(P3, 0),
        },
        "findings": [asdict(f) for f in result.findings],
    }
    return json.dumps(report, indent=2)


def format_sarif(result: ScanResult, project_root: str) -> str:
    """Format findings as SARIF 2.1.0 JSON."""
    rules = [
        {
            "id": cat,
            "name": cat.replace("_", " ").title(),
            "shortDescription": {"text": cfg["description"]},
            "defaultConfiguration": {
                "level": SARIF_LEVEL_MAP.get(cfg["severity"], "warning"),
            },
            "properties": {
                "severity": cfg["severity"],
                "tags": ["release-readiness", cfg["severity"].lower()],
            },
        }
        for cat, cfg in PATTERNS.items()
    ]

    results = [
        {
            "ruleId": f.category,
            "level": SARIF_LEVEL_MAP.get(f.severity, "warning"),
            "message": {
                "text": f"{f.description}: {f.content}",
            },
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {
                            "uri": f.file.replace("\\", "/"),
                            "uriBaseId": "%SRCROOT%",
                        },
                        "region": {
                            "startLine": max(1, f.line),
                        },
                    }
                }
            ],
            "properties": {
                "severity": f.severity,
                "pattern": f.pattern,
            },
        }
        for f in result.findings
    ]

    sarif_doc = {
        "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/main/sarif-2.1/schema/sarif-schema-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "Sendit",
                        "version": SCANNER_VERSION,
                        "informationUri": "https://github.com/flowmar47/sendit",
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(sarif_doc, indent=2)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scan a codebase for non-production-ready patterns.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
Examples:
    python release_audit_scanner.py ./my-project
    python release_audit_scanner.py ./my-project --format json
    python release_audit_scanner.py ./my-project --format sarif > results.sarif
    python release_audit_scanner.py ./my-project --quick --fail-on P0
    python release_audit_scanner.py ./my-project --staged
    python release_audit_scanner.py ./my-project --diff main
    python release_audit_scanner.py ./my-project --severity-threshold P1
    python release_audit_scanner.py ./my-project --exclude 'vendor/**,*.generated.*'
    python release_audit_scanner.py ./my-project --large-file-threshold 800
    python release_audit_scanner.py ./my-project --no-audit-ignore
        """,
    )
    parser.add_argument("project_root", help="Root directory of the project to scan")
    parser.add_argument(
        "--format", choices=["markdown", "json", "sarif"], default="markdown",
        help="Output format (default: markdown)",
    )
    parser.add_argument(
        "--quick", action="store_true", dest="quick_mode",
        help="CI mode: skip large_files and commented_code checks",
    )
    parser.add_argument(
        "--severity-threshold", dest="severity_threshold",
        choices=[P0, P1, P2, P3], default=P3,
        help="Only show findings at or above this severity (default: P3 = all)",
    )
    parser.add_argument(
        "--fail-on", dest="fail_on",
        choices=list(FAIL_ON_CHOICES), default=P0,
        help="Exit non-zero if findings exist at or above this severity, or 'none' (default: P0)",
    )
    parser.add_argument(
        "--exclude", dest="exclude_globs", default="",
        help="Comma-separated glob patterns to exclude (e.g. 'vendor/**,*.generated.*')",
    )
    parser.add_argument(
        "--large-file-threshold", dest="large_file_threshold", type=int, default=500,
        help="Line count threshold for large_files warning (default: 500)",
    )
    parser.add_argument(
        "--max-file-bytes", dest="max_file_bytes", type=int, default=DEFAULT_MAX_FILE_BYTES,
        help=f"Skip files larger than this byte count (default: {DEFAULT_MAX_FILE_BYTES})",
    )
    parser.add_argument(
        "--no-audit-ignore", dest="no_audit_ignore", action="store_true",
        help="Bypass .release-audit-ignore filtering",
    )

    git_group = parser.add_mutually_exclusive_group()
    git_group.add_argument(
        "--staged", action="store_true",
        help="Scan only git-staged files",
    )
    git_group.add_argument(
        "--diff", dest="diff_ref", metavar="REF", default=None,
        help="Scan only files changed relative to git REF (e.g. main, HEAD~1)",
    )

    args = parser.parse_args()

    exclude = [g.strip() for g in args.exclude_globs.split(",") if g.strip()] if args.exclude_globs else []
    gitignore = parse_gitignore(Path(args.project_root))

    result = scan_project(
        args.project_root,
        exclude_globs=exclude or None,
        gitignore_patterns=gitignore or None,
        quick_mode=args.quick_mode,
        large_file_threshold=args.large_file_threshold,
        severity_threshold=args.severity_threshold,
        no_audit_ignore=args.no_audit_ignore,
        staged=args.staged,
        diff_ref=args.diff_ref,
        max_file_bytes=args.max_file_bytes,
    )

    if args.format == "json":
        print(format_json(result, args.project_root))
    elif args.format == "sarif":
        print(format_sarif(result, args.project_root))
    else:
        print(format_markdown(result, args.project_root))

    if args.fail_on == "none":
        sys.exit(0)

    fail_rank = SEVERITY_ORDER[args.fail_on]
    should_fail = any(
        SEVERITY_ORDER.get(f.severity, 99) <= fail_rank for f in result.findings
    )
    sys.exit(1 if should_fail else 0)


if __name__ == "__main__":
    main()
