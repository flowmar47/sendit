# Execution Protocol

Detailed execution steps, status update format, and final sanity check procedures.

> **⚠️ Cross-Step Dependencies:** Steps **must** be completed in order. Later steps depend on earlier ones — you cannot polish UI (Step 3) if core features are broken (Step 2), nor harden security (Step 6) on an unstable codebase (Step 1). The ordering exists for a reason. Do not reorder or skip steps.

---

## Step 1: Error Fixes & Runtime Stability

⏱ **Time estimate:** ~30-60 min for typical projects

Fix anything that crashes, throws, or behaves unpredictably.

**Actions:**
1. Fix all unhandled exceptions and promise rejections
2. Add error boundaries (global + route-level if applicable)
3. Wrap every async call in try/catch with user-facing error display
4. Fix TypeScript errors and type mismatches
5. Fix broken imports, missing dependencies, circular dependencies
6. Verify the app launches and core user flows work without console errors

**Exit criteria**: App runs, core flows complete, console is clean.

**🚫 Blocking Issue Protocol:** If you cannot complete this step, document the blocker in the status update, create a `POSTPONE` entry with clear reasoning, and escalate to the user if the blocker affects later steps. Never silently skip or work around blockers.

---

## Step 2: Core Functionality Gaps

⏱ **Time estimate:** ~1-3 hours depending on number of gaps

Complete every incomplete feature. Remove all scaffolding.

**Actions:**
1. Replace all placeholder text ("Coming soon", "Lorem ipsum", "TODO", "Not implemented")
2. Implement stub functions and placeholder components
3. Complete partially-built forms, tables, and settings panels
4. Wire up navigation for all routes — remove links to non-existent pages
5. Ensure data flows end-to-end (load → display → interact → save)

**Exit criteria**: Every linked route renders real content; zero placeholder strings.

**🚫 Blocking Issue Protocol:** If you cannot complete this step, document the blocker in the status update, create a `POSTPONE` entry with clear reasoning, and escalate to the user if the blocker affects later steps. Never silently skip or work around blockers.

---

## Step 3: UI/UX Polish

⏱ **Time estimate:** ~2-4 hours for full UI polish

Apply the design system and complete all visual states.

**Actions:**
1. Implement or refine the design system (colors as CSS variables, typography scale, spacing grid)
2. Add hover/active/focus/disabled states to every interactive element
3. Add loading states: skeleton screens for async data, spinners for actions, progress bars for uploads
4. Add empty states with helpful copy and CTA buttons
5. Add error states with human-friendly messages and recovery actions
6. Add transitions: 150-300ms for UI state changes, spring physics for modals/drawers
7. Implement dark mode if applicable
8. Add onboarding flow for first-time users (tooltips, welcome screen, or dismissible guide)
9. Polish navigation: active states, breadcrumbs, keyboard shortcuts
10. Polish modals/drawers: click-outside, Escape, focus trap, scroll lock

**Exit criteria**: Every view has designed empty, loading, and error states; motion feels intentional; no default browser chrome visible.

**🚫 Blocking Issue Protocol:** If you cannot complete this step, document the blocker in the status update, create a `POSTPONE` entry with clear reasoning, and escalate to the user if the blocker affects later steps. Never silently skip or work around blockers.

---

## Step 4: Performance Optimizations

⏱ **Time estimate:** ~1-2 hours

**Actions:**
1. Implement lazy loading for routes and below-fold components
2. Add debounce to search inputs (300ms) and resize handlers (150ms)
3. Audit and fix memory leaks: remove unused listeners, clear timers, cancel pending requests on unmount
4. Add optimistic UI updates for mutations (toggle, delete, create)
5. Add loading indicators for operations >300ms
6. Audit bundle size, split large chunks, remove unused code

**Exit criteria**: Lighthouse Performance score >80; no memory leak warnings in React DevTools/Vue DevTools.

**🚫 Blocking Issue Protocol:** If you cannot complete this step, document the blocker in the status update, create a `POSTPONE` entry with clear reasoning, and escalate to the user if the blocker affects later steps. Never silently skip or work around blockers.

---

## Step 5: Accessibility (WCAG 2.1 AA)

⏱ **Time estimate:** ~1-2 hours

**Actions:**
1. Add `alt` text to all images; `aria-label` to all icon-only buttons
2. Run contrast checks — fix any failing text/background combinations
3. Verify full keyboard navigation (Tab order, Enter/Space, Escape)
4. Replace non-semantic interactive elements (`<div onclick>`) with proper `<button>` or `<a>`
5. Add ARIA roles only where native semantics are insufficient
6. Add `aria-live` regions for dynamic content updates (toasts, notifications)
7. Implement focus trapping in modals/drawers; return focus on close
8. Ensure visible focus indicators on all interactive elements

**Exit criteria**: Passes automated a11y scan (axe, Lighthouse a11y); manual keyboard navigation works for all flows.

**🚫 Blocking Issue Protocol:** If you cannot complete this step, document the blocker in the status update, create a `POSTPONE` entry with clear reasoning, and escalate to the user if the blocker affects later steps. Never silently skip or work around blockers.

---

## Step 6: Security Hardening

⏱ **Time estimate:** ~30-60 min

**Actions:**
1. Remove any hardcoded secrets, API keys, or passwords from client code
2. Scope environment variables correctly (`.env.local` for secrets, `.env` for public)
3. Sanitize user-generated content before rendering (DOMPurify or equivalent)
4. Add file upload validation: MIME-type, magic bytes, size limits
5. If auth exists: secure token storage, automatic refresh, session expiry, secure logout

**Exit criteria**: No secrets in committed code; inputs sanitized; auth flow secure.

**🚫 Blocking Issue Protocol:** If you cannot complete this step, document the blocker in the status update, create a `POSTPONE` entry with clear reasoning, and escalate to the user if the blocker affects later steps. Never silently skip or work around blockers.

---

## Step 7: Documentation & Release Artifacts

⏱ **Time estimate:** ~1-2 hours

**Actions:**
1. Write README with install steps, feature list, screenshot/gif
2. Write CHANGELOG.md with version number and dated entries
3. Add LICENSE file
4. Add Privacy Policy and Terms of Service (pages or links) if collecting user data
5. Generate favicon, OG image, app icons in required sizes
6. Add meta tags: title, description, OG tags, Twitter card, theme-color
7. Add lightweight error tracking and one key user action log
8. Add health check / offline detection UI

**README Template Checklist:**

- [ ] **Project name** and one-line description
- [ ] **Screenshot / GIF** section (show the app in action)
- [ ] **Quick start** — install + run in 3 commands or fewer
- [ ] **Architecture overview** (brief: main directories, tech stack, data flow)
- [ ] **Configuration reference** (env vars, config files, options)
- [ ] **Contributing guide** (how to set up dev environment, run tests, submit PRs)
- [ ] **License** (SPDX identifier + full LICENSE file)
- [ ] **Deployment guide** (how to deploy to staging/production, required environment variables, build steps)

**New-developer verification:** Step 7 is not complete until a fresh clone can be installed and running by a new person in under 15 minutes. Test this yourself on a clean checkout.

**Exit criteria**: All artifacts present; repo could be handed to a new developer or released publicly; fresh clone boots in <15 min.

**🚫 Blocking Issue Protocol:** If you cannot complete this step, document the blocker in the status update, create a `POSTPONE` entry with clear reasoning, and escalate to the user if the blocker affects later steps. Never silently skip or work around blockers.

---

## Status Update Format

After each execution step, provide a brief status update:

```
### Step N: [Step Name] — Complete

**Completed:**
- Item 1
- Item 2

**Decisions made:**
- [Decision]: [Rationale]

**Postponed:**
- [P3] Item description — reason for postponement

**Issues encountered:**
- [Description] — how resolved (or flag for discussion)
```

---

## Final Sanity Check

Re-scan the project after all fixes:

```bash
# Re-scan focusing on high-severity issues only
python scripts/release_audit_scanner.py <project-root> --severity-threshold P1 --format markdown
# For a final strict check (only blockers):
python scripts/release_audit_scanner.py <project-root> --severity-threshold P0 --format markdown
```

> **💡 Reminder:** Always re-run the scanner after making fixes from the initial audit. Fixes can introduce new regressions.

Manual verification checklist:

- [ ] Zero `TODO` or `FIXME` in codebase (excluding deliberately postponed items marked [POSTPONE])
- [ ] Zero `console.log` or `debugger` statements in production code
- [ ] Zero hardcoded `localhost` or `example.com` URLs
- [ ] Zero TypeScript errors (`tsc --noEmit`)
- [ ] Zero lint warnings (`eslint .`, or equivalent)
- [ ] All tests pass (`npm test`, or equivalent)
- [ ] No new major dependencies introduced without approval
- [ ] Production build succeeds without errors

### Manual Smoke Test Checklist

Verify these core user flows by hand:

- [ ] App launches without errors
- [ ] User can sign up / sign in (or equivalent entry flow)
- [ ] Primary CRUD flow (create, read, update, delete) works
- [ ] Navigation between all routes works (no dead links)
- [ ] Form validation shows errors for invalid input
- [ ] Error states display user-friendly messages
- [ ] Loading states appear for async operations
- [ ] Empty states render correctly (e.g., empty list view)
- [ ] Responsive layout works on mobile viewport
- [ ] Logout / session end works cleanly

If any forbidden patterns remain, list them with file paths and ask user: fix or whitelist?

### Release Sign-off Template

```
Release Sign-off
=================
Project: _______________________
Version: _______________________
Date:    _______________________

[ ] All audit scanner checks pass
[ ] All manual smoke tests pass
[ ] No known P0/P1 bugs remaining
[ ] Security review complete (Step 6)
[ ] Accessibility review complete (Step 5)
[ ] Fresh-clone test: new dev can run in <15 min
[ ] CHANGELOG.md updated
[ ] LICENSE file present

Sign-off: _______________________  Date: __________
Notes:
```

---

## Rollback Guidance

If a step introduces regressions or breaks existing functionality:

1. **If using git, before starting each step**, create a commit:
   ```
   git add -A && git commit -m "pre-step-N: [description of current state]"
   ```
   For example: `pre-step-3: all core features working, UI unpolished`

2. **If regressions are found** during or after a step:
   - Stop work immediately
   - Revert to the pre-step commit: `git revert <commit-hash>` or `git reset --hard <commit-hash>`
   - Document what went wrong in the status update before retrying
   - Do not attempt hotfixes on top of a broken step — revert first, then re-attempt

3. **After successful completion** of a step, create a confirmatory commit (if using git):
   ```
   git add -A && git commit -m "step-N: [summary of changes]"
   ```

4. **If a revert loses work** you want to preserve, use `git cherry-pick` to selectively re-apply clean commits.

---

## Deprioritization Handling

If user marks items [POSTPONE] during the approval gate:

1. Move them to a `[POSTPONE]` section at the end of the audit list
2. Reference them in status updates ("2 items postponed from Step 3: breadcrumbs, keyboard shortcuts")
3. Re-check during final sanity check that postponed items are cleanly scoped and won't break the release
