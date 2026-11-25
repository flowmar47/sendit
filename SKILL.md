---
name: sendit
description: >-
  Audit and harden software projects to commercial release standard. Use when the
  user says "ship it", "make this production-ready", "finalize for release",
  "release audit", "release readiness", "quick scan", "commercial quality",
  "harden this", "pre-deploy check", or wants to fix TODOs, add error handling,
  polish UI/UX, run release-readiness checks, or verify a project is safe to ship.
  Works across web, desktop, mobile, backend, and CLI stacks. Auto-detects tech
  stack, runs the audit scanner for reproducible findings, and supports CI
  integration with JSON output and severity thresholds.
license: MIT
compatibility: >-
  Requires Python 3.9+ for scripts/release_audit_scanner.py. Optional stack
  tools (tsc, eslint, ruff, clippy, go vet, Lighthouse, axe) improve audit depth
  when installed. Network access helps for dependency audits and Lighthouse.
metadata:
  version: "2.1"
  author: flowmar47
---

# Sendit

## Goal

Transform an incomplete or prototype-grade codebase into a commercial-release product. Every pixel, error message, and millisecond of latency must justify a price tag.

**Success looks like:** scanner clean at P1 or better, stack-appropriate quality gates passed, manual smoke tests green, release artifacts present, and a documented sign-off.

## Operating Modes

Pick one mode at the start. Do not mix modes without telling the user.

| Mode | Trigger phrases | What runs | Approval gate? |
|------|-----------------|-----------|----------------|
| **Quick scan** | "quick scan", "fast audit", "just run the scanner" | Scanner only (`--quick`) | No |
| **Audit only** | "audit only", "report only", "don't fix yet" | Scanner + manual audit + report | No execution |
| **Full protocol** | "ship it", "make production-ready", "harden this" | All 4 phases below | Yes — wait for "proceed" |
| **Execute only** | "fix the audit findings", "execute the plan" | Phases 3–4 on known findings | Skip Phase 1 if report exists |

For mode selection edge cases and when **not** to use this skill, read `references/decision-rules.md`.

## Four-Phase Protocol (Full / Execute modes)

```
Phase 1: Full Audit     → catalog issues (scanner first, then manual)
Phase 2: Approval Gate  → wait for explicit "proceed" or deprioritization notes
Phase 3: Execution      → fix in strict priority order
Phase 4: Final Sanity   → re-scan + verify (evidence required)
```

### Phase 1: Full Audit

**1. Gather context** (skip if user already provided):

- Project description (what it does, stack, current state)
- File structure hints (e.g. "UI in `/src/components/`")
- Release target (web app, API, mobile, CLI, internal tool)

**2. Detect stack** — check project root for manifest files:

| File | Stack | Read stack guide? |
|------|-------|-------------------|
| `package.json` | Node.js / React / Vue / Next / Nuxt | `references/stack-audit-guides.md` → Node |
| `Cargo.toml` | Rust | → Rust |
| `go.mod` | Go | → Go |
| `pubspec.yaml` | Flutter/Dart | → Flutter |
| `*.xcodeproj` | iOS/macOS | → Apple |
| `requirements.txt` / `pyproject.toml` | Python | → Python |
| `Gemfile` | Ruby | → Ruby |

**3. Run the scanner** (always first — automated before manual):

```bash
python3 scripts/release_audit_scanner.py <project-root> [--format markdown|json|sarif]
```

**4. Supplement with stack tools** — see Tool Recommendations in `references/stack-audit-guides.md` for the detected stack.

**5. Manual audit categories** (weight by stack):

| Category | What to catalog |
|----------|----------------|
| Incomplete features | TODOs, placeholders, stubs, unimplemented routes |
| Runtime errors | Unhandled exceptions, missing error boundaries |
| UI gaps | Missing empty/error/loading states, broken navigation |
| Performance | No lazy load, missing debounce, memory leaks |
| Accessibility | Missing alt/aria, contrast, keyboard nav |
| Security | Client secrets, unsanitized input, token exposure |
| Build/deploy | Debug logs, hardcoded URLs, missing env configs |

**6. Present findings** using the template in `references/audit-templates.md`.

**Whitelist known issues** with `.release-audit-ignore` (see `assets/.release-audit-ignore.example`). Use `--no-audit-ignore` to bypass.

### Phase 2: Approval Gate

Wait for explicit user confirmation before Phase 3. Do not proceed on silence.

- User says **"proceed"** → start execution
- User marks items **[POSTPONE]** → move to a postponed section; document in status updates
- User says **"audit only"** → stop after report

### Phase 3: Execution

Execute in this **exact** order. Read `references/execution-protocol.md` for per-step actions, exit criteria, and status format. Read `references/quality-gates.md` when reaching each gate.

```
Step 1: Error fixes & runtime stability
Step 2: Core functionality gaps (stubs, placeholders)
Step 3: UI/UX polish (states, transitions, empty/error/loading)
Step 4: Performance (lazy load, debounce, memory cleanup)
Step 5: Accessibility (WCAG 2.1 AA)
Step 6: Security hardening
Step 7: Documentation & release artifacts
```

After **each step**, provide a status update per `references/audit-templates.md` → Status Update.

**Git safety:** Before each step, commit if using git (`pre-step-N: …`). On regression, revert before retrying — see Rollback in `references/execution-protocol.md`.

### Phase 4: Final Sanity Check

Run validation loops — **evidence before assertions**:

```bash
# 1. Re-scan (must pass at P1 or better for release)
python scripts/release_audit_scanner.py <project-root> --severity-threshold P1 --format markdown

# 2. Stack checks (examples — use stack guide for full list)
# Node: npx tsc --noEmit && npm test && npm run build
# Python: ruff check . && pytest
# Rust: cargo clippy && cargo test
```

Manual verification checklist — see `references/execution-protocol.md` → Final Sanity Check.

If shipping to production, also run `references/deploy-checklist.md`.

Present release sign-off using `references/audit-templates.md` → Release Sign-off.

## Quick Scan (abbreviated protocol)

When user requests a quick scan:

```bash
python scripts/release_audit_scanner.py <project-root> --quick
```

1. Present condensed report grouped by severity
2. Highlight P0/P1 only
3. Offer full audit escalation
4. **Do not** run manual audit or approval gate

CI mode: `--format json --severity-threshold P1 --fail-on P0` (exit code 1 on blockers). Also supports `--format sarif`, `--staged`, and `--diff <ref>`.

## Core Constraints (Non-Negotiable)

| Constraint | Rationale |
|------------|-----------|
| Scanner before manual audit | Reproducible baseline; manual work targets gaps |
| No test suite = **P0** | Untested code is not release-ready |
| No major deps without approval | Scope and supply-chain control |
| Do not change core business logic unless broken | Release hardening ≠ feature rework |
| Match existing code style | Consistent diffs, easier review |
| Ambiguous feature → simplest correct version + flag | Never leave half-done |
| Interactive elements need hover/active/focus/disabled | Commercial UI baseline |
| Async ops need try/catch + user-facing errors | Users must never see raw stack traces |
| Dark mode if platform supports theming | Expected in modern products |

### Anti-Rationalization

| Agent impulse | Why it fails | Required action |
|---------------|--------------|-----------------|
| "Tests would take too long" | Regressions ship silently | Flag P0; add minimal smoke tests or document blocker |
| "console.log is fine for now" | Debug noise in production | Remove or gate behind `import.meta.env.DEV` |
| "A11y can wait" | Legal/reputation risk | Complete Step 5 or mark [POSTPONE] with user approval |
| "I'll skip the approval gate" | User loses control of scope | Always wait for "proceed" in full protocol |
| "Scanner is clean, we're done" | Scanner catches patterns, not behavior | Run manual smoke tests + stack tools |
| "One big commit is faster" | Rollback becomes impossible | Commit per execution step |

## When Blocked

1. **Document** — what's blocked, why, which step it halts
2. **Present options** — fix & continue | [POSTPONE] & continue | stop & escalate
3. **Never silently skip** — every blocker appears in audit and status updates

## CI Integration

```yaml
# See assets/github-actions-release-audit.yml.example for full workflow
- name: Release Audit
  run: python3 scripts/release_audit_scanner.py . --format json --severity-threshold P1 --fail-on P0
```

Pre-commit hook:

```bash
python3 scripts/release_audit_scanner.py . --staged --format json --fail-on P0 || exit 1
```

## Reference Files (load on demand)

| File | Read when |
|------|-----------|
| `references/decision-rules.md` | Choosing mode, exclusions, scope boundaries |
| `references/audit-templates.md` | Formatting audit report, status updates, sign-off |
| `references/stack-audit-guides.md` | Stack detected; need tool commands |
| `references/quality-gates.md` | Reaching a quality gate during execution |
| `references/execution-protocol.md` | Starting Phase 3 or need step detail / rollback |
| `references/deploy-checklist.md` | User is deploying or asks "ready to deploy?" |
| `assets/.release-audit-ignore.example` | Creating `.release-audit-ignore` |
| `assets/github-actions-release-audit.yml.example` | Setting up CI |

## Available Scripts

| Script | Purpose |
|--------|---------|
| `scripts/release_audit_scanner.py` | Pattern scan: TODOs, secrets, debug stmts, placeholders, empty catches |

```bash
python3 scripts/release_audit_scanner.py <project-root> [--quick] [--format markdown|json|sarif] [--severity-threshold P0|P1|P2|P3] [--fail-on P0|P1|P2|P3|none] [--staged | --diff <ref>] [--exclude 'vendor/**'] [--max-file-bytes 2097152] [--no-audit-ignore]
```

Exit code `1` when findings meet `--fail-on` (default `P0`) — use in CI gates. Reports `detected_stacks` in Markdown and JSON output.
