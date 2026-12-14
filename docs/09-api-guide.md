# 09 — API Guide

The API is versioned under `/api/v1`. The machine-readable contract is `contracts/openapi.yaml`.

## 1. Authentication

MVP may use a simple authenticated session or a demo-mode rate-limited public workspace. Production must use secure server-side sessions or signed tokens, short-lived access credentials, CSRF protection where cookie auth is used, and per-user authorization on every workspace/run/artifact access.

## 2. Main endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/workspaces` | Create workspace |
| GET | `/api/v1/workspaces` | List current user's workspaces |
| POST | `/api/v1/artifacts` | Upload artifact |
| POST | `/api/v1/problems` | Create problem from instruction and artifact IDs |
| POST | `/api/v1/problems/{problem_id}/runs` | Start run |
| GET | `/api/v1/runs/{run_id}` | Get status and summary |
| GET | `/api/v1/runs/{run_id}/events` | Poll event timeline |
| GET | `/api/v1/runs/{run_id}/result` | Get verified result envelope |
| GET | `/api/v1/artifacts/{artifact_id}` | Get authorized artifact metadata/download URL |
| POST | `/api/v1/runs/{run_id}/cancel` | Request cancellation |
| GET | `/health/live` | Process liveness |
| GET | `/health/ready` | Dependency readiness |

## 3. API conventions

- JSON request/response except upload.
- UUID identifiers.
- UTC timestamps in RFC 3339 format.
- Pagination uses cursor or limit/offset consistently.
- Errors follow `{code, message, details, request_id}`.
- POST run endpoint supports an idempotency key.
- Long jobs return `202 Accepted` with run ID.
- Event polling supports `after_sequence`.
- No API endpoint accepts arbitrary shell commands or arbitrary Python code.

## 4. Run status values

`queued`, `ingesting`, `perceiving`, `validating_ir`, `planning`, `retrieving`, `executing`, `verifying`, `needs_input`, `succeeded`, `unsupported`, `failed`, `cancelled`.

## 5. Result envelope

A result contains `status`, `summary`, `outputs`, `evidence`, `verification`, `limitations`, `metrics` and `trace_id`. `status=succeeded` does not mean every claim is mathematically proven; each verification check must be reported separately.

## 6. Rate limits

Apply limits by user/session, IP for unauthenticated endpoints, file size, number of files, run concurrency, run duration, model calls and total compute budget. Return `429` with retry guidance when quotas are exceeded.
