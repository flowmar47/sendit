#!/usr/bin/env python3
"""
Sendit — Release Audit Scanner

Scans a codebase for patterns that indicate incomplete or non-production-ready code.
Generates a structured audit report with file paths, line numbers, and severity.

Usage:
    python release_audit_scanner.py <project-root> [--format json|markdown]
    python release_audit_scanner.py <project-root> --quick          # CI mode
    python release_audit_scanner.py <project-root> --severity-threshold P1
    python release_audit_scanner.py <project-root> --exclude 'vendor/**,*.generated.*'

Output:
    Markdown (default): Human-readable report grouped by pattern
    JSON: Machine-readable report for CI integration
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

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
            r'''(?i)sk-[a-zA-Z0-9]{20,}''',                # Generic AI/API key
        ],
        "severity": P0,
        "description": "Hardcoded secrets or credentials",
        "file_extensions": None,
    },
    "debug_statements": {
        "patterns": [
            r"(?i)console\.(log|warn|info|debug|dir|table|trace|assert|count|group)\s*\(",
        ],
        "severity": P0,
        "description": "Console debug statements in source code",
        "file_extensions": [".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".py", ".rb", ".go", ".java", ".cs", ".php"],
    },
    "console_error": {
        "patterns": [
            r"(?i)console\.error\s*\(",
        ],
        "severity": P2,
        "description": "Console error statements (informational — may be intentional)",
        "file_extensions": [".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".py", ".rb", ".go", ".java", ".cs", ".php"],
    },
    "debugger_statements": {
        "patterns": [
            r"(?<!\w)debugger\s*;?\s*($|//|/\*)",
            r"(?<!\w)debugger\s*\n",
        ],
        "severity": P0,
        "description": "Debugger breakpoint left in source code",
        "file_extensions": [".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte"],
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
            r"@pytest\.mark\.skip",                 # Python pytest skip
        ],
        "severity": P0,
        "description": "Test .only / focus directives that skip other tests",
        "file_extensions": [".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".rb", ".go", ".py"],
    },
    "empty_catches": {
        "patterns": [
            # JS/TS/Java/C#: catch (...) { } or catch { } (one liner)
            r"catch\s*(?:\([^)]*\))?\s*\{\s*\}",
            # Python one-liner: except Exception: pass
            r"except\s+\w+\s*(?:as\s+\w+)?\s*:\s*pass",
            # Python one-liner: except: pass
            r"except\s*:\s*pass",
        ],
        "severity": P1,
        "description": "Empty catch/except blocks that swallow errors",
        "file_extensions": [".js", ".jsx", ".ts", ".tsx", ".py", ".java", ".cs", ".go", ".rb", ".vue", ".svelte"],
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
        "file_extensions": [".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".html", ".css", ".scss", ".less", ".json", ".py"],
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

# Patterns that indicate a match is documentation/commentary about the
# pattern itself, not an actual offence in production code.
SKIP_REGEX_PATTERNS: list[re.Pattern] = [
    re.compile(r"#\s*(todo|fixme|hack|xxx):", re.IGNORECASE),  # scanner's own docs
    re.compile(r"e\.g\.,"),
    re.compile(r"example:"),
    re.compile(r"documentation"),
    re.compile(r"look for ", re.IGNORECASE),
    re.compile(r"zero occurrences", re.IGNORECASE),
    re.compile(r"remove placeholder|stub function|commented.out", re.IGNORECASE),
]

# Files and directories to skip
SKIP_DIRS = {
    "node_modules", ".git", ".next", "dist", "build", "out", ".vercel", ".turbo",
    "coverage", ".nyc_output", ".cache", "storybook-static", "__pycache__",
    ".venv", "venv", "env", ".env", ".idea", ".vscode",
    ".svelte-kit", ".output", ".nuxt", ".netlify", ".astro", ".docusaurus",
    ".vite", "playwright-report", "cypress/screenshots",
}

SKIP_FILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb",
    ".env.example", ".env.template", ".gitignore", ".dockerignore",
    "CHANGELOG.md", "LICENSE", "README.md",
}

SKIP_EXTENSIONS = {
    ".lock", ".map", ".min.js", ".min.css", ".bundle.js",
    ".svg", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2",
    ".ttf", ".eot", ".mp3", ".mp4", ".wav", ".pdf", ".zip", ".tar.gz",
}

# Regex to detect commented-out code (language-aware heuristics)
_COMMENT_LINE_RE = re.compile(
    r"^\s*"                        # leading whitespace
    r"(?:"                         # comment prefix alternatives
    r"//|"                         #   C-style single-line
    r"#|"                          #   Python / shell
    r"--\s?|"                     #   SQL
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


# ---------------------------------------------------------------------------
# .gitignore parsing
# ---------------------------------------------------------------------------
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
            # Trim trailing-slash dir marker
            if line.endswith("/"):
                line = line[:-1]
            patterns.append(line)
    return patterns


def matches_gitignore_pattern(rel_path: str, patterns: list[str]) -> bool:
    """Return True if *rel_path* matches any .gitignore pattern."""
    for pat in patterns:
        # fnmatch doesn't handle **/; approximate with substring/leaf match
        if "**" in pat:
            leaf = pat.replace("**/", "").replace("/**", "")
            if fnmatch.fnmatch(rel_path, f"*{leaf}*"):
                return True
            if fnmatch.fnmatch(os.path.basename(rel_path), leaf):
                return True
        else:
            if fnmatch.fnmatch(rel_path, pat):
                return True
            if fnmatch.fnmatch(os.path.basename(rel_path), pat):
                return True
    return False


def parse_audit_ignore(root: Path) -> "list[re.Pattern]":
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
                # Skip invalid regex patterns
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
    parts = file_path.parts

    if any(part in SKIP_DIRS for part in parts):
        return True
    if file_path.name in SKIP_FILES:
        return True
    if file_path.suffix.lower() in SKIP_EXTENSIONS:
        return True
    if file_path.name.startswith("."):
        return True

    if exclude_globs:
        for g in exclude_globs:
            if fnmatch.fnmatch(file_path.name, g):
                return True
            # Also try the full relative path
            if fnmatch.fnmatch(str(file_path), g):
                return True

    if gitignore_patterns:
        if root is not None:
            try:
                rel_path = str(file_path.relative_to(root))
            except ValueError:
                rel_path = file_path.name
        else:
            rel_path = file_path.name
        if matches_gitignore_pattern(rel_path, gitignore_patterns):
            return True

    # Never scan the scanner itself
    if scanner_path and file_path.resolve() == scanner_path:
        return True

    return False


# ---------------------------------------------------------------------------
# False-positive filtering
# ---------------------------------------------------------------------------
def is_false_positive(line: str, relative_path: str, scanner_filename: str) -> bool:
    """Return True if *line* looks like a documentation / meta reference."""
    # Skip findings in documentation files
    doc_exts = {".md", ".mdx", ".rst", ".txt"}
    if any(relative_path.endswith(ext) for ext in doc_exts):
        return True

    # Skip findings in test fixture directories
    fixture_dirs = {"test/", "tests/", "__fixtures__/", "__snapshots__/"}
    if any(d in relative_path for d in fixture_dirs):
        return True

    # Lines that are documenting patterns themselves
    for pat in SKIP_REGEX_PATTERNS:
        if pat.search(line):
            return True

    # Lines inside regex definitions in this scanner
    stripped = line.strip()
    if stripped.startswith('r"') and any(kw in stripped for kw in ("TODO", "FIXME", "HACK", "XXX", "TEMP", "STUB")):
        if r"\b" in stripped or r"\s" in stripped:
            return True

    # Markdown table rows that reference patterns
    if "|" in stripped and any(kw in stripped for kw in ("TODO", "FIXME", "Lorem", "Coming soon", "console.log", "localhost")):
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
    except (IOError, OSError):
        return None


def scan_file_regex(
    file_path: Path,
    relative_path: str,
    lines: list[str],
    scanner_filename: str,
    categories: dict[str, dict],
) -> list[Finding]:
    """Scan a file using per-line regex patterns."""
    matches: list[Finding] = []
    ext = file_path.suffix.lower()

    for category, config in categories.items():
        if not config["patterns"]:
            continue  # skip structural checks here
        if config["file_extensions"] is not None and ext not in config["file_extensions"]:
            continue

        for line_num, line in enumerate(lines, start=1):
            for pattern in config["patterns"]:
                if re.search(pattern, line):
                    content = line.strip()[:120]
                    if is_false_positive(content, relative_path, scanner_filename):
                        continue
                    matches.append(Finding(
                        category=category,
                        severity=config["severity"],
                        description=config["description"],
                        pattern=pattern,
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
    code_exts = {".py", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte",
                 ".java", ".c", ".cpp", ".h", ".go", ".rb", ".rs", ".php", ".cs"}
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

    # Handle block at EOF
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


def scan_empty_catches(
    file_path: Path,
    relative_path: str,
    lines: list[str],
) -> list[Finding]:
    """Detect empty catch/except blocks that span multiple lines.
    
    Handles Python-style: except Exception as e:\n    pass
    And JS-style: catch (e) {\n    }\n    """
    findings: list[Finding] = []
    ext = file_path.suffix.lower()
    config = PATTERNS["empty_catches"]
    py_exts = {".py", ".rb"}
    js_exts = {".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".java", ".cs", ".go"}

    if ext not in (py_exts | js_exts):
        return findings

    i = 0
    while i < len(lines) - 1:
        stripped = lines[i].rstrip()
        next_stripped = lines[i + 1].strip() if i + 1 < len(lines) else ""

        # Python: except ... : followed by only 'pass' on next line
        if ext in py_exts:
            if re.match(r"\s*except\b", stripped):
                # Check if the except line itself is 'except: pass' (already caught by regex)
                # Look for except line followed by only 'pass'
                if next_stripped == "pass":
                    findings.append(Finding(
                        category="empty_catches",
                        severity=config["severity"],
                        description=config["description"],
                        pattern="multiline_empty_except",
                        file=relative_path,
                        line=i + 1,
                        content=f"{stripped.strip()} / pass",
                    ))
        
        # JS/TS/Java: catch (...) { followed by only } on next line
        if ext in js_exts:
            if re.search(r"\bcatch\b", stripped) and re.search(r"\{\s*$", stripped):
                if next_stripped == "}" or next_stripped == "};":
                    findings.append(Finding(
                        category="empty_catches",
                        severity=config["severity"],
                        description=config["description"],
                        pattern="multiline_empty_catch",
                        file=relative_path,
                        line=i + 1,
                        content=f"{stripped.strip()} {{ }}",
                    ))

        i += 1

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
) -> ScanResult:
    """Scan the entire project directory."""
    root = Path(project_root).resolve()
    if not root.exists():
        print(f"Error: Directory not found: {project_root}", file=sys.stderr)
        sys.exit(1)

    start = time.monotonic()
    scanner_path = Path(__file__).resolve()
    scanner_filename = scanner_path.name
    result = ScanResult(project_root=str(root))

    # Determine which categories are active
    active_categories = dict(PATTERNS)
    if quick_mode:
        active_categories.pop("large_files", None)
        active_categories.pop("commented_code", None)

    # Filter categories by severity threshold
    threshold_rank = SEVERITY_ORDER.get(severity_threshold, 3)
    active_categories = {
        k: v for k, v in active_categories.items()
        if SEVERITY_ORDER.get(v["severity"], 3) <= threshold_rank
    }

    # Separate regex-based vs structural categories
    regex_categories = {
        k: v for k, v in active_categories.items() if v["patterns"]
    }
    do_commented_code = "commented_code" in active_categories
    do_empty_catches = "empty_catches" in active_categories
    do_large_files = "large_files" in active_categories

    for file_path in root.rglob("*"):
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

        result.files_scanned += 1
        relative_path = str(file_path.relative_to(root))
        lines = _read_file_lines(file_path)
        if lines is None:
            continue

        # Regex line scanning
        result.findings.extend(
            scan_file_regex(file_path, relative_path, lines, scanner_filename, regex_categories)
        )

        # Structural checks
        if do_commented_code:
            result.findings.extend(
                scan_commented_code(file_path, relative_path, lines)
            )

        if do_empty_catches:
            result.findings.extend(
                scan_empty_catches(file_path, relative_path, lines)
            )

        if do_large_files:
            result.findings.extend(
                scan_large_file(file_path, relative_path, lines, large_file_threshold)
            )

    result.duration_seconds = round(time.monotonic() - start, 3)
    result.findings.sort(
        key=lambda f: (SEVERITY_ORDER.get(f.severity, 99), f.file, f.line)
    )

    # Apply .release-audit-ignore filtering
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
def format_markdown(result: ScanResult, project_root: str) -> str:
    """Format findings as a Markdown report."""
    lines: list[str] = []
    findings = result.findings
    project_name = Path(project_root).name

    lines.append("# Release Audit Report\n")
    lines.append(f"**Project:** `{project_name}`  ")
    lines.append(f"**Root:** `{result.project_root}`  ")
    lines.append(f"**Total findings:** {len(findings)}  ")
    lines.append(f"**Files scanned:** {result.files_scanned} | **Skipped:** {result.files_skipped}  ")
    lines.append(f"**Duration:** {result.duration_seconds}s\n")
    lines.append("---\n")

    if not findings:
        lines.append("\n## ✅ Result: CLEAN\n")
        lines.append("No production-blocking patterns found. Codebase is ready for release.\n")
        return "\n".join(lines)

    # --- Table of contents ---
    by_category: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        by_category[f.category].append(f)

    lines.append("## Table of Contents\n")
    for cat in sorted(by_category, key=lambda c: (
        SEVERITY_ORDER.get(by_category[c][0].severity, 99), c
    )):
        count = len(by_category[cat])
        emoji = SEVERITY_EMOJI.get(by_category[cat][0].severity, "⚪")
        anchor = cat.lower().replace("_", "-")
        lines.append(f"- [{emoji} {cat.replace('_', ' ').title()} ({count})](#{anchor})")
    lines.append("")

    # --- Findings by category ---
    for cat in sorted(by_category, key=lambda c: (
        SEVERITY_ORDER.get(by_category[c][0].severity, 99), c
    )):
        cat_findings = by_category[cat]
        display_name = cat.replace("_", " ").title()
        count = len(cat_findings)
        primary_sev = cat_findings[0].severity
        emoji = SEVERITY_EMOJI.get(primary_sev, "⚪")

        lines.append(f"\n## {emoji} {display_name} ({count} finding{'s' if count != 1 else ''})\n")

        # Per-category severity breakdown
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

    # --- Summary ---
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

    # Footer
    lines.append(f"\n---\n")
    lines.append(f"*Scanned {result.files_scanned} files ({result.files_skipped} skipped) in {result.duration_seconds}s*\n")

    return "\n".join(lines)


def format_json(result: ScanResult, project_root: str) -> str:
    """Format findings as JSON."""
    counts: dict[str, int] = defaultdict(int)
    for f in result.findings:
        counts[f.severity] += 1

    report = {
        "project": Path(project_root).name,
        "path": result.project_root,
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
    python release_audit_scanner.py ./my-project --quick
    python release_audit_scanner.py ./my-project --severity-threshold P1
    python release_audit_scanner.py ./my-project --exclude 'vendor/**,*.generated.*'
    python release_audit_scanner.py ./my-project --large-file-threshold 800
    python release_audit_scanner.py ./my-project --no-audit-ignore
        """,
    )
    parser.add_argument("project_root", help="Root directory of the project to scan")
    parser.add_argument(
        "--format", choices=["json", "markdown"], default="markdown",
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
        "--exclude", dest="exclude_globs", default="",
        help="Comma-separated glob patterns to exclude (e.g. 'vendor/**,*.generated.*')",
    )
    parser.add_argument(
        "--large-file-threshold", dest="large_file_threshold", type=int, default=500,
        help="Line count threshold for large_files warning (default: 500)",
    )
    parser.add_argument(
        "--no-audit-ignore", dest="no_audit_ignore", action="store_true",
        help="Bypass .release-audit-ignore filtering",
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
    )

    if args.format == "json":
        print(format_json(result, args.project_root))
    else:
        print(format_markdown(result, args.project_root))

    # Exit with error code if P0 (blocker) issues found
    has_blockers = any(f.severity == P0 for f in result.findings)
    sys.exit(1 if has_blockers else 0)


if __name__ == "__main__":
    main()
