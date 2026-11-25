# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.1.0] - 2026-11-25

### Added
- `--format sarif` emitting SARIF 2.1.0 reports for GitHub Code Scanning and IDEs
- `--fail-on {P0,P1,P2,P3,none}` flag (default `P0`) for configurable CI exit gates
- `--staged` and `--diff <ref>` flags to scan only git-changed files
- `--max-file-bytes` flag (default `2097152`) and null-byte binary file skipping
- `detect_stacks()` reported in JSON (`detected_stacks`) and Markdown headers
- Expanded `hardcoded_secrets` detectors: GitHub tokens (`gh[pousr]_`, `github_pat_`), Anthropic (`sk-ant-`), Google API keys (`AIza...`), Slack tokens (`xox...`), PEM private keys, and credentialed database URIs
- Language-specific `debug_statements` for Python (`breakpoint()`, `pdb.set_trace()`), Rust (`dbg!()`, `todo!()`, `unimplemented!()`), Ruby (`binding.pry`, `byebug`), and PHP (`var_dump()`, `dd()`)
- Host-agnostic `install.sh` (`--list`, `--copy`, `--uninstall`)
- `LICENSE` (MIT), `CHANGELOG.md`, `tests/test_scanner.py`, and `.github/workflows/ci.yml`

### Changed
- Pre-compiled regex patterns in `COMPILED_PATTERNS` once at module load
- Scoped `console.*` and `console.error` checks to JS/TS/Vue/Svelte extensions (`.js`, `.jsx`, `.ts`, `.tsx`, `.mjs`, `.cjs`, `.vue`, `.svelte`)
- Updated `SKILL.md` (`version: "2.1"`, `author: flowmar47`), `README.md`, and `assets/github-actions-release-audit.yml.example`

### Fixed
- Removed `# TODO:` false-negative filter from `SKIP_REGEX_PATTERNS` so Python, Shell, and Ruby `# TODO:` comments are detected
- Split multi-part suffixes (`SKIP_SUFFIXES`) from `SKIP_EXTENSIONS` so `.min.js`, `.min.css`, `.bundle.js`, `.tar.gz`, and `.d.ts` are properly skipped
- Fixed multi-segment `SKIP_DIRS` handling (e.g., `cypress/screenshots`) and relative-path matching
- Fixed dotfile and `.github/` workflow scanning while skipping `.git/`, `.DS_Store`, `.env.example`, and `.gitignore`
- Fixed `--exclude` matching against POSIX relative paths with recursive `**` globbing at any depth
- Fixed `scan_empty_catches` for blank/comment-only multi-line blocks, single-line deduplication, and `is_false_positive()` checks
- Fixed `format_markdown` Table of Contents anchors to match GitHub heading slugs
- Fixed `"Core Web Vals"` typo to `"Core Web Vitals"` in `references/quality-gates.md`

### Removed
- Removed stale binary archive `project-release-readiness.skill`

## [2.0.0] - 2026-06-15

### Added
- Progressive disclosure reference architecture under `references/`
- `.release-audit-ignore` support and `assets/.release-audit-ignore.example`
- GitHub Actions workflow example (`assets/github-actions-release-audit.yml.example`)
- Operating modes: quick scan, audit-only, full protocol, execute-only

## [1.0.0] - 2026-05-19

### Added
- Initial Sendit Agent Skill and Python release audit scanner
