# Quality Gates Reference

The 10 mandatory quality gates. Apply all that are relevant to the project type. Skip a gate only if the project genuinely does not involve that domain (e.g., skip "Auth/Security" for a static landing page, but document the skip decision).

> **Related:** Skip decisions → `decision-rules.md` | Stack-specific commands → `stack-audit-guides.md` | Sign-off → `audit-templates.md`

---

## Skippability Guide

Not every gate applies to every project. Use this guide to determine which gates may be skipped, and document any skip decisions in your release notes.

| Gate | Skip For | Rationale |
|------|----------|-----------|
| Gate 1: Design System | CLI tools, APIs, backend services | No visual UI to style |
| Gate 2: UI Completeness | CLI tools, APIs, backend services, static content sites | No interactive UI |
| Gate 3: Error Resilience | Static sites with no interactivity | No async operations or user inputs (still apply input sanitization if forms exist) |
| Gate 4: Performance | N/A — always applicable | Even APIs have latency targets; adjust metrics to context |
| Gate 5: A11y | CLI tools, APIs, backend services, internal-only admin tools (low-traffic) | No end-user-facing UI |
| Gate 6: Security | Static sites with no auth, no forms, no user data | No attack surface beyond CDN; still run dependency audit if using build tools |
| Gate 7: Production Build | — | Never skip; every project needs a clean build |
| Gate 8: Microcopy | CLI tools (adjust: focus on help text and error messages), APIs | No graphical UI for microcopy |
| Gate 9: Analytics | Internal-only tools, prototypes/MVPs not yet tracking | No user base to observe; add before public launch |
| Gate 10: Release Artifacts | — | Never skip; every project needs documentation |

> **Rule of thumb**: If you skip a gate, add a one-line comment to CHANGELOG.md or your release PR noting which gate and why.

---

## Gate 1: Design System & Visual Polish

- [ ] **Cohesive design system**: Define or align with a refined color palette (primary, secondary, semantic colors for success/warning/error/info), typography scale using a modern sans-serif, and consistent spacing on a 4px/8px grid
- [ ] **Interactive element states**: Every button, link, input, and clickable element has defined hover, active, focus-ring, and disabled states
- [ ] **Subtle motion**: 150-300ms CSS transitions for state changes; spring physics for modals/drawers (e.g., `cubic-bezier(0.32, 0.72, 0, 1)` or Framer Motion springs); skeleton loaders for all async data fetching
- [ ] **Designed states**: Empty states, error states, and loading states have intentional visual design — never default browser text or unstyled spinners
- [ ] **Aesthetic benchmark**: Reference Linear.app and Stripe.com — minimal, confident, sophisticated. No visual noise, generous whitespace, precise alignment
- [ ] **Dark mode**: Mandatory if platform supports theming. Use CSS variables or a theming system; respect `prefers-color-scheme`

### Verification Commands

```bash
# CSS variable consistency — no hardcoded colors shadowing design tokens
npx stylelint '**/*.css' --custom-syntax postcss-css
# Quick grep for hardcoded hex colors outside CSS variables
grep -rEn '#[0-9a-fA-F]{3,8}' src/ --include='*.css' --include='*.tsx' --include='*.vue' || echo "No hardcoded colors found"

# Lighthouse performance (includes visual metrics)
npx lighthouse http://localhost:3000 --output=json --output-path=./lighthouse-report.json --chrome-flags="--headless"
# Or via CI
npx @lhci/cli autorun

# Dark mode — verify CSS variables switch with prefers-color-scheme
npx playwright test --grep "dark mode"
```

---

## Gate 2: UI Completeness

- [ ] **Route/view audit**: Every route and view is complete. Zero placeholder text ("Coming soon", "Lorem ipsum", "TODO", "Not implemented")
- [ ] **Navigation**: Fully functional with correct active states, breadcrumbs where depth > 2, keyboard shortcuts documented
- [ ] **Forms**: Real-time validation, inline error messages below fields, submit button loading states with disabled-while-submitting, success confirmation (toast or inline)
- [ ] **Tables/lists**: Sorting, filtering, pagination or infinite scroll, bulk actions where applicable, empty state with CTA
- [ ] **Modals/drawers**: Click-outside-to-close, Escape to close, focus trapping inside, `aria-hidden` on background, prevent background scroll (`overflow: hidden` on body)
- [ ] **Onboarding**: First-time user flow exists (even minimal: 2-3 tooltips, a welcome screen, or a dismissible banner)

### Verification Commands

```bash
# Placeholder text detection
grep -rn 'Coming soon\|Lorem ipsum\|TODO\|Not implemented\|FIXME\|HACK' src/ --include='*.tsx' --include='*.jsx' --include='*.vue' --include='*.html' || echo "No placeholders found"

# Visual regression testing with Playwright
npx playwright test --update-snapshots  # first run: generate baselines
npx playwright test --grep "visual"     # subsequent runs: compare

# Alternative: SpectaLab (if configured)
# npx spectacle test

# Manual route audit checklist:
# 1. List all routes from router config
# 2. Visit each route in browser
# 3. Confirm no blank/placeholder pages
# 4. Verify all navigation links resolve
```

---

## Gate 3: Error Resilience

- [ ] **Async error boundaries**: Every async operation wrapped in try/catch; errors surface to the user, not the console
- [ ] **Global error boundary**: A branded error page (not a white screen) catches unhandled React/Vue/Angular errors
- [ ] **Network resilience**: Failed network requests retry with exponential backoff (1s, 2s, 4s, max 3-4 retries); graceful degradation UI when backend is unreachable
- [ ] **File operations**: Upload/download has progress indicators, cancellation support (AbortController), file size validation before upload, MIME-type/format validation
- [ ] **Input sanitization**: Every user input validated client-side before reaching backend; XSS prevention on any rendered user-generated content

### Verification Commands

```bash
# React: verify error boundary components exist
grep -rn 'ErrorBoundary\|componentDidCatch' src/ --include='*.tsx' || echo "WARNING: No React ErrorBoundary found"
# Note: Vue uses app.config.errorHandler / onErrorCaptured; Angular uses ErrorHandler

# Vue: verify error handler
# grep -rn 'app.config.errorHandler\|onErrorCaptured' src/ --include='*.vue'

# Lint for unhandled promises (ESLint rule)
npx eslint 'src/**/*.{ts,tsx,js,jsx}' --rule 'no-async-promise-executor: error' --rule 'promise/catch-or-return: error' || true
# Requires: eslint-plugin-promise

# Test error boundaries explicitly
npx jest --testPathPattern='error-boundary|ErrorBoundary' --passWithNoTests

# Integration test: force network failure and verify graceful UI
npx playwright test --grep "network error|offline|error page"
```

---

## Gate 4: Performance & Reliability

### Target Metrics

| Metric | Target | Why |
|--------|--------|-----|
| LCP (Largest Contentful Paint) | < 2.5s | Good Core Web Vitals threshold |
| INP (Interaction to Next Paint) | < 200ms | Responsiveness of all interactions |
| CLS (Cumulative Layout Shift) | < 0.1 | Visual stability |
| TTI (Time to Interactive) | < 3.5s | Usable without jank |
| FCP (First Contentful Paint) | < 1.8s | Perceived load speed |

> **Note:** INP replaced FID as a Core Web Vital in March 2024. See https://web.dev/articles/inp

- [ ] **Optimistic UI**: Updates that feel instant (likes, toggles, deletions) rendered immediately, rolled back on error
- [ ] **Debounced inputs**: Search inputs at 300ms, resize handlers at 150ms, scroll handlers if needed
- [ ] **Lazy loading**: Routes and heavy components below the fold loaded on demand (React.lazy, Vue async components, dynamic imports)
- [ ] **Loading thresholds**: Any operation >300ms shows a loading state (spinner, skeleton, progress bar)
- [ ] **Memory leak audit**: Event listeners unsubscribed on unmount, pending requests cancelled (AbortController), `setTimeout`/`setInterval` cleared, blob URLs revoked, subscriptions disposed

### Verification Commands

```bash
# Lighthouse CI — full performance audit
npx lighthouse http://localhost:3000 \
  --only-categories=performance \
  --output=json --output-path=./lh-perf.json \
  --chrome-flags="--headless"
# Parse key metrics:
node -e "const r=require('./lh-perf.json'); console.log({
  LCP: r.audits['largest-contentful-paint'].displayValue,
  INP: r.audits['interaction-to-next-paint'].displayValue,
  CLS: r.audits['cumulative-layout-shift'].displayValue,
  TTI: r.audits['interactive'].displayValue
})"

# Lighthouse CI (automated threshold enforcement)
npx @lhci/cli autorun --config=lighthouserc.js

# Bundle analyzer — visualize what's in your bundle
npx react-scripts build 2>/dev/null  # or: npx vite build
npx source-map-explorer build/static/js/main.*.js --html --output=bundle-report.html
# Alternative for Next.js:
npx @next/bundle-analyzer

# React DevTools Profiler — manual checklist:
# 1. Open React DevTools → Profiler tab
# 2. Record interaction with key flows (page load, list scroll, form submit)
# 3. Verify no unnecessary re-renders (highlight updates with "Paint flashing")
# 4. Check that commit times are < 16ms for smooth 60fps

# Memory leak spot-check
npx playwright test --grep "memory" --project=chromium
```

---

## Gate 5: Accessibility (WCAG 2.1 AA)

- [ ] **Text alternatives**: All images have `alt` text; all icon-only buttons have `aria-label`; decorative images use `alt=""` or `aria-hidden="true"`
- [ ] **Color contrast**: Normal text 4.5:1 against background; large text 3:1. Use a contrast checker.
- [ ] **Keyboard navigation**: Full Tab order logical and visible; Enter/Space activate buttons/links; Escape cancels/closes modals and dropdowns
- [ ] **Screen reader support**: Semantic HTML (`<nav>`, `<main>`, `<header>`, `<button>` not `<div onclick>`); ARIA roles only where native semantics are insufficient; `aria-live` regions for dynamic content updates
- [ ] **Focus management**: Focus returns to trigger element after modal close; focus trapped inside modals/drawers; visible focus indicators on all interactive elements

### Verification Commands

```bash
# axe-core CLI — automated WCAG violations
npx @axe-core/cli http://localhost:3000 --exit

# pa11y — accessibility audits with configurable standards
npx pa11y http://localhost:3000 --standard WCAG2AA --reporter cli
# Or for multiple pages:
npx pa11y-ci --config .pa11yci.json

# Lighthouse a11y audit
npx lighthouse http://localhost:3000 \
  --only-categories=accessibility \
  --output=json --output-path=./lh-a11y.json \
  --chrome-flags="--headless"

# E2E a11y assertions (Playwright + axe)
npx playwright test --grep "accessibility"

# Manual keyboard walkthrough checklist:
# 1. Tab through entire page — every interactive element reachable
# 2. Activate all buttons/links with Enter and Space
# 3. Escape closes all modals/drawers/dropdowns
# 4. Verify skip-to-content link exists and works
# 5. Test with screen reader (VoiceOver/NVDA) at least once
```

---

## Gate 6: Security Hardening

- [ ] **No client secrets**: API keys, tokens, passwords never in client-side code; environment variables properly scoped per environment
- [ ] **XSS prevention**: User-generated content sanitized before DOM insertion; no `dangerouslySetInnerHTML` or equivalent without sanitization library
- [ ] **Secure file handling**: Validate MIME-types (not just extensions); scan file headers; enforce size limits before processing; virus scan if applicable
- [ ] **Authentication (if exists)**: Secure token storage (httpOnly cookies preferred over localStorage); automatic token refresh; session expiry with re-auth flow; logout clears all session data

### Verification Commands

```bash
# Node.js: npm dependency audit
npm audit --audit-level=high
# Resolve or document findings; --production flag for production deps only
npm audit --production --audit-level=moderate

# Python: pip dependency audit
pip-audit --strict
# Or: pip-audit -r requirements.txt --strict

# Snyk — dependency + container + IaC scanning
npx snyk test --severity-threshold=high
npx snyk code test  # SAST — static analysis for security issues

# Grep for accidentally committed secrets
grep -rn 'sk_live\|sk_test\|AKIA\|-----BEGIN PRIVATE KEY\|password\|secret_key' src/ --include='*.ts' --include='*.js' --include='*.env' || echo "No hardcoded secrets found"

# Check for dangerouslySetInnerHTML (React)
grep -rn 'dangerouslySetInnerHTML' src/ --include='*.tsx' --include='*.jsx' || echo "No raw HTML injection found"

# ESLint security plugin
npx eslint 'src/**/*.{ts,tsx,js,jsx}' \
  --plugin security \
  --rule 'security/detect-object-injection: warn' \
  --rule 'security/detect-non-literal-regexp: warn' \
  --rule 'security/detect-non-literal-fs-filename: warn'
# Requires: eslint-plugin-security
```

---

## Gate 7: Production Build Integrity

### Bundle Size Budget

| Asset Type | Budget (gzipped) | Action If Exceeded |
|------------|------------------|---------------------|
| JS (initial load) | < 200 KB | Split chunks, lazy-load routes |
| CSS (initial load) | < 50 KB | Purge unused selectors, enable CSS modules |
| Images (per asset) | < 100 KB | Compress, use WebP/AVIF, lazy-load |
| Total initial page | < 350 KB | Audit large dependencies |

- [ ] **Zero errors**: Zero console errors in production build; zero TypeScript errors (`tsc --noEmit`); zero lint warnings
- [ ] **Dependency audit**: Run `npm audit` or equivalent; resolve or document all high/critical vulnerabilities; remove unused dependencies (`depcheck`)
- [ ] **Bundle optimization**: Tree-shaking verified; code splitting implemented; no duplicate dependencies; bundle size within reasonable limits
- [ ] **Environment configuration**: Separate dev/staging/prod configs; no hardcoded API URLs; feature flags for unfinished features

### Verification Commands

```bash
# TypeScript strict check
npx tsc --noEmit --strict

# ESLint — zero warnings in production build
npx eslint 'src/**/*.{ts,tsx,js,jsx}' --max-warnings=0

# Production build completes without errors
npm run build 2>&1 | tee build-output.log
echo "Build exit code: $?"

# Bundle size audit with size-limit
npx size-limit --why
# Or with bundlesize:
npx bundlesize

# Detect unused dependencies
npx depcheck

# Verify no source maps in production (security)
ls -la dist/assets/*.map 2>/dev/null && echo "WARNING: Source maps found in build output" || echo "OK: No source maps"

# Verify environment configs are separate
grep -rn 'localhost\|127.0.0.1\|hardcoded-api' dist/ 2>/dev/null && echo "WARNING: Hardcoded URLs in build" || echo "OK: No hardcoded URLs"
```

---

## Gate 8: UX Microcopy & Trust Signals

- [ ] **Human-friendly errors**: Replace technical error messages ("HTTP 500", "undefined is not a function") with helpful copy ("Something went wrong. We've logged this and you can try again in a moment.")
- [ ] **Trust signals**: Security badges where money is involved; clear refund/usage policy links; transparent pricing display
- [ ] **Destructive confirmations**: Confirmation dialogs for delete, cancel subscription, irreversible settings — with clear action labels ("Delete project" not "OK")
- [ ] **Auto-save**: Draft forms auto-save where applicable with a subtle "Saved" micro-confirmation (not intrusive)

### Verification Commands

```bash
# Grep for technical error leaks in UI-facing strings
grep -rn 'HTTP [45]\d\d\|undefined is not\|TypeError\|ReferenceError\|ECONNREFUSED' src/ --include='*.tsx' --include='*.vue' --include='*.jsx' || echo "No raw technical errors in UI copy"

# Manual review checklist — no automated tool can fully verify microcopy:
#  1. Read every error message users can see — is it empathetic and actionable?
#  2. Check all confirmation dialogs — do they say exactly what will happen?
#  3. Verify trust signals exist on payment/pricing pages
#  4. Confirm auto-save confirmation is visible but not intrusive
#  5. Review emails/notifications for tone consistency
#  6. Check that all button labels are verb phrases ("Delete project" not "OK")
```

---

## Gate 9: Analytics & Observability (Lightweight)

- [ ] **Error tracking**: Basic error tracking integrated (Sentry, LogRocket, or a lightweight `window.onerror` + `unhandledrejection` reporter)
- [ ] **User action logging**: One key conversion event tracked (signup, purchase, core feature usage) — anonymized, no PII
- [ ] **Health check**: App detects if backend/services are down and shows a maintenance mode UI or offline indicator

### Verification Commands

```bash
# Verify error tracking SDK is installed and initialized
grep -rn 'Sentry\|LogRocket\|Datadog\|window.onerror\|unhandledrejection' src/ --include='*.ts' --include='*.tsx' --include='*.js' || echo "WARNING: No error tracking found"

# Verify key events are tracked (integration test)
npx playwright test --grep "analytics|tracking|event"

# Integration verification checklist:
#  1. Force an error → confirm it appears in Sentry/LogRocket dashboard
#  2. Complete a conversion flow → confirm event fires in analytics dashboard
#  3. Stop the backend → confirm health-check UI renders within 30s
#  4. Check browser DevTools Network tab — analytics events firing on key actions
#  5. Verify no PII in event payloads (inspect network requests)
```

---

## Gate 10: Release Artifacts

- [ ] **README**: Install instructions, feature list, screenshot/gif demo, tech stack, contribution guide if open-source
- [ ] **CHANGELOG.md**: Version number (semver), dated entries with categories (Added, Changed, Fixed, Removed)
- [ ] **LICENSE**: Proprietary or appropriate open-source license file
- [ ] **Legal pages**: Privacy policy and Terms of Service pages (or external links) if collecting any user data
- [ ] **Assets**: App icon/logo in all platform-required sizes/formats; favicon; OG image; proper `<meta>` tags for web apps (title, description, OG tags, Twitter card)

### Verification Commands

```bash
# File existence checks
for f in README.md CHANGELOG.md LICENSE; do
  [ -f "$f" ] && echo "✅ $f exists" || echo "❌ $f MISSING"
done

# Verify README has required sections
for section in "Install" "Feature" "Tech" "Contribute"; do
  grep -qi "$section" README.md && echo "✅ README has $section section" || echo "❌ README missing $section section"
done

# Verify CHANGELOG follows semver pattern
grep -qE '^## \[?[0-9]+\.[0-9]+\.[0-9]+\]?' CHANGELOG.md && echo "✅ CHANGELOG has semver version" || echo "❌ CHANGELOG missing semver version"

# Verify favicon and OG image exist (web apps)
[ -n "$(find . -name 'favicon.ico' -maxdepth 3)" ] && echo "✅ favicon found" || echo "⚠️ favicon.ico not found"
[ -n "$(find . -name 'og-image.*' -maxdepth 3)" ] && echo "✅ OG image found" || echo "⚠️ og-image not found"

# Check meta tags in HTML entry point
grep -rEn 'og:title\|og:description\|twitter:card' --include='*.html' --include='*.tsx' --include='*.jsx' | head -5 || echo "⚠️  Missing social meta tags"

# Verify legal pages if collecting user data
if grep -rq 'localStorage\|cookie\|sessionStorage\|tracking\|analytics' src/ --include='*.ts' --include='*.tsx'; then
  find . -name 'privacy*' -type f | head -1 || echo "⚠️  User data detected — ensure privacy policy exists"
fi
```
