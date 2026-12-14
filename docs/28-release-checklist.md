# 28 — Release and Public Demo Checklist

## Product and UX

- [ ] README clearly explains what is implemented and what is deferred.
- [ ] First-time user can run an example without configuration guesswork.
- [ ] Supported file types, size/page limits and data handling are disclosed.
- [ ] Loading, error, cancellation, unsupported and inconclusive states are visible.
- [ ] Results show evidence, method, assumptions, checks and limitations.

## Engineering

- [ ] API schemas validate and OpenAPI is current.
- [ ] Database migrations run from an empty database.
- [ ] Docker image builds reproducibly.
- [ ] Worker is separate from API and has resource limits.
- [ ] Health/readiness endpoints work.
- [ ] Queue retry and idempotency behavior is tested.
- [ ] Secrets are configured outside source control.

## Quality and security

- [ ] Unit, integration, contract and E2E tests pass.
- [ ] Cross-user access tests pass (if authentication enabled).
- [ ] Malformed/oversized upload tests pass.
- [ ] Prompt-injection fixtures cannot override tool policy.
- [ ] No arbitrary code/shell execution is exposed.
- [ ] Logs redact secrets and avoid raw user content.
- [ ] Rate, file, model and compute limits are active.

## Research integrity

- [ ] Benchmark cases and source licenses are documented.
- [ ] Baseline and proposed method use identical cases/budgets.
- [ ] Seeds, model versions and commits are recorded.
- [ ] Results include uncertainty/limitations and failure cases.
- [ ] No unmeasured performance or novelty claim appears in README.

## Demo

- [ ] Visual mathematics flow works end-to-end.
- [ ] Dataset analysis flow works end-to-end.
- [ ] Baseline versus adaptive comparison works.
- [ ] Demo data is non-sensitive and safe to expose.
- [ ] Public endpoint has quotas and an operational owner.
- [ ] 2–3 minute demo recording and architecture walkthrough are ready.
