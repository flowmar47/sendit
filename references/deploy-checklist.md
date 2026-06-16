# Deploy Checklist

Use when the user is shipping to production, staging, or asks "ready to deploy?". Complements Phase 4 — does not replace the release audit.

## Pre-Deploy

- [ ] All tests passing in CI (link or command output)
- [ ] Code reviewed and approved (if team process applies)
- [ ] No known P0 bugs; P1 items documented or fixed
- [ ] Scanner clean at agreed threshold (`--severity-threshold P1` recommended)
- [ ] Database migrations tested on staging copy (if applicable)
- [ ] Feature flags configured for incomplete features (if applicable)
- [ ] Environment variables documented and set in target environment
- [ ] Secrets in vault/CI — not in repo or client bundle
- [ ] Rollback plan documented (see below)
- [ ] On-call or owner notified (if applicable)

## Deploy

- [ ] Deploy to staging first; run smoke tests
- [ ] Verify staging: login, primary CRUD flow, critical API endpoints
- [ ] Deploy to production (canary/blue-green if available)
- [ ] Monitor error rate and latency for 15 minutes post-deploy
- [ ] Verify key user flows in production

## Post-Deploy

- [ ] Error tracking shows no spike (Sentry/Datadog/etc.)
- [ ] Core metrics nominal (latency, success rate)
- [ ] CHANGELOG / release notes published
- [ ] Stakeholders notified
- [ ] Related tickets/issues closed or updated

## Rollback Triggers

Define **before** deploy — not during an incident:

| Trigger | Threshold | Action |
|---------|-----------|--------|
| Error rate | > [X]% above baseline | Roll back immediately |
| P50 latency | > [X]ms above baseline | Investigate; roll back if user-facing |
| Critical flow failure | Login, checkout, core API | Roll back immediately |
| Data corruption signal | Any | Stop deploy; roll back; incident process |

**Rollback command:** [fill per project — e.g. `git revert`, platform rollback, previous image tag]

## Stack-Specific Additions

Tell the user to customize once; reuse on every deploy.

| Stack | Extra pre-deploy checks |
|-------|-------------------------|
| **With DB migrations** | Migration dry-run on staging; backup verified; rollback migration tested |
| **Breaking API change** | Consumers notified; version bump; deprecation period documented |
| **Feature flags** | Flag default off in prod; kill switch tested |
| **Mobile app store** | Build number bumped; release notes; screenshots current |
| **Desktop (Tauri/Electron)** | Code signing valid; auto-update channel tested |

## Deploy Checklist Output Template

```markdown
## Deploy Checklist: [Service/Release]
**Date:** [date] | **Target:** staging | production

### Pre-Deploy
- [ ] ...

### Deploy
- [ ] ...

### Post-Deploy
- [ ] ...

### Rollback Triggers
- Error rate > ___%
- [Critical flow]: ___

**Deploy decision:** GO | NO-GO — [reason]
```
