# Decision Rules

Mode selection, scope boundaries, and when **not** to use Sendit.

## When to Use Sendit

- User wants release readiness, production hardening, or a ship/no-ship verdict
- Codebase has prototype signals: TODOs, placeholders, missing error states, no tests
- Pre-release audit before deploy, demo, or customer handoff
- CI needs automated release-pattern scanning

## When NOT to Use Sendit

| Situation | Use instead |
|-----------|-------------|
| Greenfield feature from scratch | Product/planning skills; implement feature first |
| Single bug fix or typo | Direct fix — no full audit |
| Architecture redesign | Planning/architecture review before Sendit |
| Security incident response | Dedicated security incident workflow |
| "Just run tests" or "fix lint" | Run the specific tool; skip full protocol |
| Documentation-only repo | Skip UI/performance gates; limit to Gate 7 + scanner |

## Mode Selection

### Quick scan

**Choose when:** User wants speed, CI snapshot, or "how bad is it?"

**Skip:** Manual audit, approval gate, execution, deploy checklist

**Escalate to full protocol when:** P0 count > 0 or user says "fix everything"

### Audit only

**Choose when:** User wants a report without code changes ("audit only", "don't touch code yet")

**Run:** Phase 1 completely; stop before Phase 2 approval for execution

**Deliver:** Audit report + recommended execution order; offer to proceed later

### Full protocol

**Choose when:** User wants the project actually hardened ("ship it", "make production-ready")

**Run:** All 4 phases; approval gate mandatory before Phase 3

### Execute only

**Choose when:** Audit report already exists (this session or pasted by user)

**Skip:** Phase 1 if findings are current (< 24h or no code changed since audit)

**Re-run scanner if:** Significant commits since last audit

## Scope Boundaries

### In scope

- Fix release blockers (errors, stubs, debug code, secrets)
- Add missing UI states, a11y, security hygiene
- Release artifacts: README, CHANGELOG, LICENSE, meta tags
- Lightweight observability (error tracking hook, health check UI)

### Out of scope (unless user explicitly asks)

- New features beyond completing stubs
- Major dependency upgrades or framework migrations
- Full test suite from zero (flag P0; add smoke tests only if user approves scope)
- Infrastructure provisioning (K8s, Terraform) — use deploy checklist for verification only
- Pricing, billing, or business model changes

## Gate Skip Decisions

See skippability table in `quality-gates.md`. Rules:

1. **Document every skip** in audit report or CHANGELOG
2. **Never skip** Gate 7 (Production Build) or Gate 10 (Release Artifacts)
3. **CLI/API projects** — skip Gates 1, 2, 5; still run Gate 3 (errors) and Gate 6 (deps/secrets)
4. **Static marketing site** — skip Gate 9 (analytics); still run Gate 6 dependency audit if using a bundler

## Severity Handling

| Severity | Default action | Can postpone? |
|----------|----------------|---------------|
| P0 Blocker | Must fix before release | Only with explicit user approval + documented risk |
| P1 High | Fix before release | User can [POSTPONE] with rationale |
| P2 Medium | Fix if time permits | Yes |
| P3 Polish | Post-release backlog | Yes |

## Deprioritization Rules

When user marks [POSTPONE]:

1. Item must have a one-line rationale
2. Postponed items must not break core user flows
3. Re-check postponed items in Phase 4 — confirm they are cleanly scoped
4. P0 items **cannot** be postponed without explicit "ship with known blocker" acknowledgment

## Evidence Requirements

Do not claim a phase is complete without:

| Phase / step | Required evidence |
|--------------|-------------------|
| Phase 1 audit | Scanner output (paste or summarize counts by severity) |
| Step 1 errors | App runs; core flow works; no console errors |
| Step 5 a11y | axe or Lighthouse a11y scan result, or manual keyboard checklist |
| Step 6 security | `npm audit` / `pip-audit` / equivalent run; no secrets in grep |
| Phase 4 | Re-scan at P1+ passes; tests pass if suite exists |
| Deploy | `deploy-checklist.md` items checked |
