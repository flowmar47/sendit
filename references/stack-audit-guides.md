# Stack Audit Guides

Run these tools **after** the scanner, in order. Skip tools not installed — note what's missing in the audit report.

## Node.js (package.json)

**Detection:** `package.json` present

**Focus:** Bundle size, TS errors, a11y, lint, env vars

**Skip/deprioritize:** Native binary checks, Cargo/Go tooling

```bash
# Type safety
npx tsc --noEmit

# Lint (zero warnings for release)
npx eslint 'src/**/*.{ts,tsx,js,jsx}' --max-warnings=0

# Tests
npm test

# Production build
npm run build

# Dependencies
npm audit --audit-level=high
npx depcheck

# Performance (if web app + dev server running)
npx lighthouse http://localhost:3000 --only-categories=performance,accessibility --chrome-flags="--headless"

# Accessibility
npx @axe-core/cli http://localhost:3000 --exit
```

**P0 if missing:** No test script in `package.json` and no test files found.

---

## Rust (Cargo.toml)

**Detection:** `Cargo.toml` present

```bash
cargo clippy -- -D warnings
cargo test
cargo build --release
cargo audit          # requires cargo-audit
```

**Focus:** Unsafe blocks, clippy warnings, test coverage, docs for public API

---

## Go (go.mod)

**Detection:** `go.mod` present

```bash
go vet ./...
go test ./...
go build ./...
govulncheck ./...    # if installed
```

**Focus:** Race conditions (`go test -race`), module tidiness, error handling

---

## Python (requirements.txt / pyproject.toml)

**Detection:** `requirements.txt` or `pyproject.toml`

```bash
ruff check .
mypy .               # if configured
pytest
pip-audit            # or: pip-audit -r requirements.txt
```

**Focus:** Type hints, security (pip-audit), test coverage

---

## Flutter (pubspec.yaml)

**Detection:** `pubspec.yaml`

```bash
flutter analyze
flutter test
flutter build apk --debug   # or ios/web target as appropriate
```

**Focus:** Widget tests, platform manifests, lint

---

## Ruby (Gemfile)

**Detection:** `Gemfile`

```bash
bundle audit check --update
bundle exec rubocop
bundle exec rspec    # or minitest
```

---

## Apple (*.xcodeproj)

**Detection:** `*.xcodeproj` or `Package.swift` for SPM

**Focus:** Provisioning, Info.plist, entitlements, App Store guidelines, accessibility inspector

**Manual checks:**
- Archive build succeeds
- No debug entitlements in release scheme
- Privacy manifest (PrivacyInfo.xcprivacy) if required

---

## Tool Recommendations Summary

| Category | Node | Rust | Go | Python | Ruby |
|----------|------|------|-----|--------|------|
| Type/Lint | tsc, eslint | clippy | go vet | ruff, mypy | rubocop |
| Security | npm audit, snyk | cargo audit | govulncheck | pip-audit | bundle audit |
| Tests | jest/vitest | cargo test | go test | pytest | rspec |
| Build | npm run build | cargo build --release | go build | wheel/sdist | — |
| Perf | Lighthouse, bundle-analyzer | — | — | — | — |
| A11y | axe, pa11y | — | — | — | — |

**Rule:** Prioritize automated tool output over manual inspection. Document any tool that could not run.
