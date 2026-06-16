# Audit Output Templates

Use these templates for consistent, reviewable output. Copy and fill in — do not improvise structure each run.

## Full Audit Report

```markdown
# Release Audit — [Project Name]

**Date:** [YYYY-MM-DD]
**Stack:** [detected stack]
**Mode:** [quick scan | audit only | full protocol]
**Scanner:** [N findings — P0: X, P1: Y, P2: Z, P3: W]

## Executive Summary

[2–3 sentences: ship readiness verdict and top blockers]

**Verdict:** 🔴 BLOCKED | 🟡 CAUTION | ✅ READY (with notes)

---

## Findings by Category

### [Category Name]

| # | Sev | File:Line | Issue | Proposed fix |
|---|-----|-----------|-------|--------------|
| 1 | P0 | `src/app.tsx:42` | Unhandled promise in login | Wrap in try/catch; show toast on failure |

[Repeat per category: Incomplete, Runtime, UI, Performance, A11y, Security, Build]

---

## Scanner Summary

[Paste scanner summary section or link to full output]

---

## Manual Findings (not caught by scanner)

| # | Sev | Location | Issue | Proposed fix |
|---|-----|-----------|-------|--------------|

---

## Recommended Execution Order

1. [P0 items first, grouped by step 1–7]
2. ...

---

## Postponed (if any)

| # | Original Sev | Item | Rationale |
|---|--------------|------|-----------|

---

## Next Step

[Awaiting "proceed" | Ready for execution | Quick scan complete — escalate?]
```

## Quick Scan Report

```markdown
# Quick Scan — [Project Name]

**Scanner:** P0: X | P1: Y | P2: Z | P3: W | **Status:** [BLOCKED/CAUTION/CLEAN]

## P0 Blockers (fix immediately)

- `file:line` — [one-line description]

## P1 High (fix before release)

- `file:line` — [one-line description]

## Notes

[1–2 sentences. Offer full audit if user wants comprehensive review.]
```

## Status Update (after each execution step)

```markdown
### Step N: [Step Name] — Complete | Blocked | Partial

**Completed:**
- [Specific change with file path]

**Decisions made:**
- [Decision]: [Rationale]

**Postponed:**
- [P2] [Item] — [reason]

**Issues encountered:**
- [Description] — [resolution or escalation needed]

**Evidence:**
- [Command run + result, e.g. "tsc --noEmit: 0 errors"]
```

## Release Sign-off

```markdown
# Release Sign-off

| Field | Value |
|-------|-------|
| Project | |
| Version | |
| Date | |
| Auditor | |

## Verification

- [ ] Scanner passes at P1 threshold (`--severity-threshold P1`)
- [ ] Stack tools pass (tsc/lint/tests/build — list commands run)
- [ ] Manual smoke tests pass (see execution-protocol.md checklist)
- [ ] No open P0/P1 without documented [POSTPONE]
- [ ] Security step complete (Step 6)
- [ ] Accessibility step complete or skipped with documented reason (Step 5)
- [ ] Fresh-clone test: new dev can run in <15 min (Step 7)
- [ ] CHANGELOG.md updated
- [ ] LICENSE present
- [ ] Deploy checklist reviewed (if shipping)

## Known Risks

[List any [POSTPONE] items and accepted tradeoffs]

## Sign-off

**Ready to ship:** Yes | No — [reason]

**Notes:**
```

## CI JSON Interpretation

When scanner returns JSON:

```json
{
  "summary": { "P0_blocker": 0, "P1_high": 2, ... },
  "findings": [ ... ]
}
```

Report to user:

- `P0_blocker > 0` → **BLOCKED** — list top 5 P0 file:line
- `P0_blocker == 0 && P1_high > 0` → **CAUTION** — ship only if P1s are accepted
- All zero at threshold → **CLEAN** at that threshold
