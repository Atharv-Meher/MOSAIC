# 15 — Observability and Operations Runbooks

## 1. Signals

- **Logs:** structured JSON with timestamp, level, service, request_id, trace_id, run_id, event type and error code.
- **Metrics:** request rate, errors, latency, queue depth, worker duration, tool calls, provider latency, tokens/cost where available, verification outcomes and budget exhaustion.
- **Traces:** API → queue → worker → perception → retrieval → model/tool → solver → verifier.

Use OpenTelemetry for distributed traces/metrics and a model/agent trace tool such as Langfuse for prompt, model, token and tool-call analysis. MLflow tracks training and evaluation runs; do not use it as a substitute for service telemetry.

## 2. Core dashboards

1. API health: request rate, error rate, P50/P95 latency.
2. Jobs: queued/running/failed, queue wait, duration, retries.
3. Model providers: latency, status, tokens/cost and fallback rate.
4. Reasoning quality: task success, verification pass/fail/inconclusive, abstention and failure class.
5. Resource usage: CPU, memory, worker saturation and storage.

## 3. Alerts

- API readiness failing for 3 consecutive checks.
- Worker queue age above configured threshold.
- Failure rate above baseline.
- Provider error rate or latency exceeds threshold.
- Budget limiter not decrementing correctly.
- Storage nearing configured capacity.
- Repeated authorization failures or unusual upload volume.

## 4. Runbook: jobs stuck in queued

1. Check Redis connectivity and queue depth.
2. Check worker health and concurrency.
3. Inspect oldest job and associated run state.
4. Check database connectivity and stale locks.
5. Restart worker only after confirming idempotent recovery behavior.
6. Reconcile stale jobs and record outcome.

## 5. Runbook: model provider outage

1. Confirm provider status and recent error pattern.
2. Stop retry storms; apply bounded exponential backoff with jitter.
3. Switch to configured fallback only if it supports the required capability/schema.
4. Mark unsupported tasks rather than silently degrading quality.
5. Record provider/model version in each affected run.

## 6. Runbook: incorrect verified output

1. Capture run ID, input artifact hashes, IR, tool trace and verifier details.
2. Reproduce with the recorded commit/config/seed.
3. Determine whether perception, IR, solver or checker is wrong.
4. Add a regression fixture.
5. Fix the responsible module and re-run benchmark slices.
6. If user-facing, correct or invalidate the prior result and document the incident.

## 7. Data minimization

Do not log raw documents, full images, secrets or unrestricted prompt contents by default. Store references and redacted summaries; provide controlled debug sampling for consented test cases.
