# Sendit

[![CI](https://github.com/flowmar47/sendit/actions/workflows/ci.yml/badge.svg)](https://github.com/flowmar47/sendit/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> Audit and harden software projects to commercial release standard.

An [Agent Skills](https://agentskills.io) skill and zero-dependency static release scanner that transforms prototype-grade codebases into production-ready products. Combines an automated scanner with a structured 4-phase execution protocol, progressive reference docs, and CI-ready Markdown, JSON, and SARIF 2.1.0 outputs.

## Features

- **Automated scanner** — Detects hardcoded secrets (AWS, Stripe, GitHub, Anthropic, Google, Slack, PEM keys, credentialed DB URIs), language-specific debug statements (JS/TS/Vue/Svelte, Python, Rust, Ruby, PHP), TODOs, placeholder text, empty catch/except/rescue blocks, test focus directives, commented-out code, hardcoded localhost/example URLs, and oversized files
- **Four operating modes** — Quick scan, audit-only, full protocol, execute-only ([decision rules](references/decision-rules.md))
- **10 quality gates** — From design system to release artifacts, with skippability guide per project type
- **Tech stack auto-detection** — Reports `detected_stacks` in scanner output and links to stack-specific tool chains in [stack audit guides](references/stack-audit-guides.md)
- **CI & Code Scanning integration** — Markdown, JSON, and SARIF 2.1.0 outputs, `--fail-on` severity gates, `--staged` / `--diff <ref>` incremental scans; [GitHub Actions example](assets/github-actions-release-audit.yml.example)
- **`.release-audit-ignore`** — Whitelist known-acceptable findings ([example](assets/.release-audit-ignore.example))
- **Deploy checklist** — Pre/post-deploy verification ([deploy-checklist.md](references/deploy-checklist.md))
- **Output templates** — Consistent audit reports and sign-off ([audit-templates.md](references/audit-templates.md))

## Installation

### Via Skills CLI (`npx skills`)

```bash
npx skills add flowmar47/sendit
```

### Host-agnostic installer (`./install.sh`)

Clone the repo and run `./install.sh` to install across Claude Code, Codex, Cursor, Gemini CLI, Antigravity, GitHub Copilot, Pi, OpenCode, and `~/.agents/skills`:

```bash
git clone https://github.com/flowmar47/sendit.git
cd sendit
./install.sh --list        # inspect supported targets and status
./install.sh               # symlink into detected host skill directories
./install.sh --copy        # copy files instead of symlinking (excludes .git/__pycache__)
./install.sh --uninstall   # remove installed symlinks/copies
```

### Standalone scanner

```bash
python3 scripts/release_audit_scanner.py <project-root>
```

## Usage

Trigger with phrases like:

- "ship it" / "make this production-ready"
- "release audit" / "quick scan"
- "harden this" / "pre-deploy check"
- "audit only" / "fix the audit findings"

### Modes

| Mode | Trigger | Behavior |
|------|---------|----------|
| Quick scan | "quick scan", "fast audit" | Scanner only, P0/P1 summary |
| Audit only | "audit only", "don't fix yet" | Full audit report, no execution |
| Full protocol | "ship it", "harden this" | Audit → approval → execute → verify |
| Execute only | "fix the findings" | Execute on existing audit |

## Structure

```
sendit/
├── SKILL.md                              # Core protocol (load on trigger)
├── install.sh                            # Host-agnostic skill installer
├── LICENSE                               # MIT license
├── CHANGELOG.md                          # Version history
├── scripts/
│   └── release_audit_scanner.py          # Zero-dependency Python audit scanner
├── tests/
│   └── test_scanner.py                   # Stdlib unittest suite
├── references/
│   ├── decision-rules.md                 # Mode selection, scope, evidence rules
│   ├── audit-templates.md                # Report, status, sign-off templates
│   ├── stack-audit-guides.md             # Per-stack tool commands
│   ├── deploy-checklist.md               # Pre/post-deploy verification
│   ├── quality-gates.md                  # 10 mandatory quality gates
│   └── execution-protocol.md             # Step-by-step execution guide
├── assets/
│   ├── .release-audit-ignore.example     # Whitelist pattern examples
│   └── github-actions-release-audit.yml.example
└── .github/
    └── workflows/
        └── ci.yml                        # Test matrix and self-scan CI
```

## Scanner CLI

```bash
# Full scan (Markdown, includes detected_stacks)
python3 scripts/release_audit_scanner.py ./my-project

# CI mode — skip slow checks and emit JSON (includes detected_stacks)
python3 scripts/release_audit_scanner.py ./my-project --quick --format json

# SARIF 2.1.0 output for GitHub Code Scanning
python3 scripts/release_audit_scanner.py ./my-project --format sarif --fail-on P0 > results.sarif

# Scan only git-staged files (pre-commit hook) or diff against a branch
python3 scripts/release_audit_scanner.py ./my-project --staged --fail-on P0
python3 scripts/release_audit_scanner.py ./my-project --diff origin/main --fail-on P1

# Filter displayed findings and configure exit gate
python3 scripts/release_audit_scanner.py ./my-project --severity-threshold P1 --fail-on P0
python3 scripts/release_audit_scanner.py ./my-project --fail-on none

# Exclude generated files (recursive ** supported) and cap file size (default 2 MiB)
python3 scripts/release_audit_scanner.py ./my-project --exclude 'vendor/**,*.generated.*' --max-file-bytes 1048576

# Ignore whitelist file
python3 scripts/release_audit_scanner.py ./my-project --no-audit-ignore
```

By default (`--fail-on P0`), the scanner exits with code `1` when P0 blockers are found. Use `--fail-on P1` (or `P2`, `P3`, `none`) to customize the CI gate.

## Tests

Run the zero-dependency standard-library test suite:

```bash
python3 -m unittest discover -s tests -v
```

## Progressive disclosure

`SKILL.md` stays focused on the core workflow. Detailed content loads on demand:

- Choosing a mode → `references/decision-rules.md`
- Formatting output → `references/audit-templates.md`
- Stack-specific tools → `references/stack-audit-guides.md`
- Execution details → `references/execution-protocol.md`
- Quality criteria → `references/quality-gates.md`
- Deploying → `references/deploy-checklist.md`

## License

[MIT](LICENSE)
