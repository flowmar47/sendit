---
name: sendit
description: Sendit — audit and harden software projects to commercial release standard. Triggers on phrases like "ship it", "make this production-ready", "finalize for release", "release audit", "quick scan", "commercial quality", "harden this", or when the user wants to fix TODOs, add error handling, polish UI/UX, or run a release-readiness check. Auto-detects tech stack, runs the audit scanner for fast reproducible findings, and supports CI integration. Works across all tech stacks (web, desktop, mobile, backend, CLI).
---

# Sendit

Transform an incomplete or prototype-grade codebase into a commercial-release product. Every pixel, error message, and millisecond of latency must justify a price tag.

## Execution Overview

The process follows a strict 4-phase protocol:

1. **Full Audit** — Scan codebase, catalog all issues, present findings
2. **Approval Gate** — Wait for user "proceed" (or deprioritization notes)
3. **Execution** — Fix in strict order: Errors → Gaps → UI → Performance → A11y → Security → Docs
4. **Final Sanity Check** — Verify zero regressions, scan for forbidden patterns

## Context Gathering

If the user has not provided it, ask for:

1. **Project description** (1-2 sentences: what it does, tech stack, current state)
2. **File structure hints** ("Main UI is in `/src/components/`, backend in `/src-tauri/src/`")
3. **Tech stack specifics** ("Tailwind for styling, Zustand for state, React Query for server state")

## Project Type Detection

Before the full audit, auto-detect the tech stack to focus the audit on relevant areas. Check for these files in the project root:

| Detection file | Tech stack | Focus areas | Skip/deprioritize |
|---|---|---|---|
| `package.json` | Node.js (React/Vue/Next/Nuxt) | Bundle size, TS errors, a11y, lint, env vars | Native binary checks |
| `Cargo.toml` | Rust | Unsafe blocks, clippy, test coverage, docs | JS/CSS audits |
| `go.mod` | Go | Race conditions, vet, test coverage, mod tidy | Package.json audits |
| `pubspec.yaml` | Flutter/Dart | Widget tests, lint, platform channels, iOS/Android manifests | Web-specific audits |
| `*.xcodeproj` | iOS/macOS | Provisioning, Info.plist, entitlements, App Store guidelines | Web/CSS audits |
| `requirements.txt` / `pyproject.toml` | Python | Type hints, lint (ruff), test coverage, security (pip-audit) | JS/TS audits |
| `Gemfile` | Ruby | Bundler audit, rubocop, test coverage | Web-specific audits |

Use the detected stack to weight audit categories and select appropriate tools from the Tool Recommendations section.

## Phase 1: Full Audit

Run the audit scanner first:

```bash
python scripts/release_audit_scanner.py <project-root> [--format json|markdown]
```

Then manually audit for these categories (adjust focus based on the detected stack from Project Type Detection):

| Category | What to catalog |
|----------|----------------|
| Incomplete features | TODO comments, placeholder text ("Coming soon", "Lorem ipsum"), stub functions, unimplemented routes/views |
| Runtime errors | Unhandled exceptions, missing error boundaries, uncaught promise rejections |
| UI gaps | Missing states (empty, error, loading), incomplete forms, broken navigation, missing active states |
| Performance issues | No lazy loading, missing debounce, memory leaks (unsubscribed listeners, uncleared timers) |
| Accessibility gaps | Missing alt/aria-labels, poor contrast, no keyboard navigation, no focus management |
| Security issues | Client-side secrets, missing input sanitization, insecure file handling, auth token exposure |
| Build/deployment | Console.logs in source, hardcoded URLs, unused dependencies, missing env configs |

### Audit Output Format

Present a numbered audit list grouped by category. For each item include:
- File path and line number (if applicable)
- Severity: [P0] Blocker / [P1] High / [P2] Medium / [P3] Polish
- One-line description of the issue
- Proposed fix (one sentence)

### Whitelisting Known Issues

Create a `.release-audit-ignore` file in the project root to whitelist findings that are intentional or documented elsewhere:

```
# Allow TODOs with Jira ticket numbers
TODO.*PROJ-\d+
# Allow example.com in test files only
src/tests/.*example\.com
```

Each line is a regex pattern. If a finding's content or file path matches any pattern, it is excluded from the report. Use `--no-audit-ignore` to bypass the file.

**Estimated time**: 10–30 min depending on project size.

## Quick Scan Option

If the user requests a quick scan ("just run the scanner", "quick check", "fast audit"), skip the full 4-phase protocol:

1. Run the audit scanner: `python scripts/release_audit_scanner.py <project-root> --quick`
2. Present a condensed report with findings grouped by severity
3. Highlight only P0/P1 items for immediate attention
4. Note that a full audit can be run later for comprehensive results

Do not perform manual audit steps or the approval gate for a quick scan. Allow the user to escalate to the full protocol if desired.

For JSON output suitable for CI: `--format json --severity-threshold P0`

## Tool Recommendations

Use these tools during the audit and execution phases according to the detected tech stack:

| Category | Tools |
|----------|-------|
| **Type/Lint errors** | `tsc --noEmit`, `eslint`, `ruff check`, `rubocop`, `clippy`, `go vet` |
| **Performance** | Lighthouse CI, `bundle-analyzer`, `webpack-bundle-analyzer` |
| **Accessibility** | axe-core, pa11y, `@axe-core/cli`, Accessibility Insights |
| **Security** | `npm audit`, `snyk`, `pip-audit`, `bundle audit`, `cargo audit` |
| **Build verification** | Production build check (`npm run build`, `cargo build --release`, `go build`), dead code detection |
| **Test coverage** | `jest --coverage`, `pytest --cov`, `go test -cover`, `cargo tarpaulin` |

Prioritize automated tool output over manual inspection. Run the scanner first, then supplement with these tools where available.

## Phase 2: Approval Gate

Wait for explicit user confirmation. Do not proceed to execution without it.

If user wants items deprioritized, mark them [POSTPONE] and move them to a separate section at the end of the audit.

## Phase 3: Execution

**Estimated time**: Variable — 30 min to several hours per step depending on scope.

Execute in this exact priority order. Do not skip ahead.

For the full detailed criteria of each quality gate, read `references/quality-gates.md` when reaching that gate.

### Execution Order

```
Step 1: Error fixes and runtime stability
Step 2: Core functionality gaps (complete every stub, remove placeholders)
Step 3: UI/UX polish (states, transitions, empty/error/loading screens)
Step 4: Performance optimizations (lazy loading, debounce, memory cleanup)
Step 5: Accessibility (WCAG 2.1 AA compliance)
Step 6: Security hardening
Step 7: Documentation and release artifacts
```

For the full execution protocol including status update format and detailed per-step instructions, read `references/execution-protocol.md`.

After each step, provide a brief status update:
- What was completed
- Any decisions made (with rationale)
- Any items bumped to [POSTPONE]

## Phase 4: Final Sanity Check

**Estimated time**: 5–10 min.

Run the audit scanner again:

```bash
python scripts/release_audit_scanner.py <project-root> --severity-threshold P1 --format markdown
```

Verify:

- Zero `TODO`, `FIXME`, `console.log`, `console.warn`, `debugger`, `localhost`, `example.com` (intentional `console.error` diagnostics are allowed as P2)
- Zero TypeScript errors (`tsc --noEmit` or equivalent)
- Zero lint warnings
- All tests pass (if test suite exists)
- No new dependencies introduced without approval

If any forbidden patterns remain, list them explicitly and ask user whether to fix or whitelist.

## Core Constraints (Non-Negotiable)

- Always run the scanner before manual audit — automated findings first, manual deepening second
- Prefer automated checks over manual ones; use Tool Recommendations before hand-auditing
- If the project has no test suite, flag this as **P0** rather than skipping it — no tests = not release-ready
- No new major dependencies without explicit user approval
- Do not change core business logic unless it's broken
- Maintain existing code style and formatting
- If a feature is ambiguous, implement the simplest correct version and flag it — never leave half-done
- Every interactive element must have hover, active, focus, and disabled states
- All async operations need try/catch with user-facing error handling
- Dark mode support mandatory if platform supports theming
- Reference aesthetic quality: Linear.app, Stripe.com — minimal, confident, sophisticated

## What To Do When Blocked

If a phase reveals a deeper issue that blocks progress:

1. **Document the blocker clearly** — state what's blocked, why, and which phase/step it halts
2. **Present options** — the user may:
   - **Fix and continue** — resolve the blocker immediately and resume the phase
   - **Postpone and continue** — mark the blocker [POSTPONE], skip affected steps, and proceed with the rest
   - **Stop and escalate** — pause the entire process if the blocker is fundamental
3. **Never silently skip blockers** — every blocker must appear in the audit report and status updates

## CI Integration

The audit scanner can be integrated into CI pipelines for continuous release-readiness checks:

```yaml
# GitHub Actions example
- name: Release Audit
  run: python scripts/release_audit_scanner.py . --format json --severity-threshold P1
```

Pre-commit hook example:

```bash
#!/bin/bash
# .git/hooks/pre-commit or via husky/lint-staged
python scripts/release_audit_scanner.py . --format json --severity-threshold P0
if [ $? -ne 0 ]; then
  echo "Release audit failed. Fix P0 issues before committing."
  exit 1
fi
```
