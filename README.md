# sendit

> Audit and harden software projects to commercial release standard.

A Pi/[Agent Skills](https://agentskills.io) skill that transforms prototype-grade codebases into production-ready products. Combines an automated scanner with a structured 4-phase execution protocol.

## Features

- **Automated scanner** — Detects TODOs, debug statements, secrets, placeholder text, empty catches, test focus directives, commented-out code, and oversized files
- **10 quality gates** — From design system to release artifacts, with skippability guide per project type
- **Tech stack auto-detection** — Adapts audit focus based on detected stack (Node.js, Rust, Go, Python, etc.)
- **CI integration** — JSON output, severity thresholds, and exit codes for CI pipelines
- **.release-audit-ignore** — Whitelist known-acceptable findings with regex patterns

## Installation

Clone into your Pi skills directory:
```bash
git clone https://github.com/ohms/sendit.git ~/.pi/agent/skills/sendit
```

Or use as a standalone scanner:
```bash
python scripts/release_audit_scanner.py <project-root>
```

## Usage

Trigger with phrases like:
- "ship it"
- "make this production-ready"
- "release audit"
- "quick scan"
- "harden this"

## Structure

```
sendit/
├── SKILL.md                    # Skill instructions & 4-phase protocol
├── scripts/
│   └── release_audit_scanner.py  # Python audit scanner
└── references/
    ├── quality-gates.md          # 10 mandatory quality gates
    └── execution-protocol.md     # Step-by-step execution guide
```

## Scanner CLI

```bash
# Full scan
python scripts/release_audit_scanner.py ./my-project

# CI mode — skip slow checks
python scripts/release_audit_scanner.py ./my-project --quick --format json

# Only show blockers
python scripts/release_audit_scanner.py ./my-project --severity-threshold P0

# Exclude generated files
python scripts/release_audit_scanner.py ./my-project --exclude 'vendor/**,*.generated.*'
```

## License

MIT
