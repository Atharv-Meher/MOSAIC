# 16 — Deployment and Environment Strategy

## 1. Environments

- `local`: Docker Compose for API, worker, database and queue; frontend can run locally.
- `preview`: branch-based frontend/API deployment with isolated test data.
- `production-demo`: public constrained demo with rate limits, short retention and no unrestricted code execution.

## 2. Deployment diagram

```mermaid
flowchart TB
  Browser[User Browser] --> CDN[Frontend Hosting / CDN]
  CDN --> FE[Next.js Application]
  FE --> API[FastAPI API Container]
  API --> PG[(Managed PostgreSQL + pgvector)]
  API --> REDIS[(Managed Redis)]
  API --> OBJ[(Object Storage)]
  REDIS --> WORKER[Persistent Isolated Worker]
  WORKER --> PG
  WORKER --> OBJ
  API --> MODEL[External Model Provider]
  WORKER --> OBS[OpenTelemetry Collector]
  API --> OBS
  OBS --> DASH[Observability Backend]
```

## 3. Required runtime services

MVP: frontend, API, worker, PostgreSQL and Redis. Object storage can be local S3-compatible storage for development and managed S3-compatible storage in public deployment. The worker should be persistent and support long-running jobs; do not assume a short-lived serverless request can process a large PDF or model job.

## 4. Configuration

Use environment-specific variables. See `config/.env.example`. Never commit actual credentials. Validate required settings at process startup and fail fast if missing.

## 5. Deployment sequence

1. Build and scan container images.
2. Apply backward-compatible database migrations.
3. Deploy API and worker versions that support the current schema.
4. Run health checks and smoke tests.
5. Deploy frontend.
6. Run end-to-end demo fixture.
7. Monitor error, latency and queue metrics.
8. Roll back image/version if critical smoke tests fail.

## 6. Backup and recovery

- Enable automated database backups and test restoration.
- Version or replicate object artifacts according to retention needs.
- Keep schema migrations reversible where practical.
- Store model/evaluation artifacts with version metadata.
- Document recovery point and recovery time objectives before claiming production readiness.

## 7. Cost controls

- Public demo rate limits.
- Per-run token and compute budgets.
- File/page/pixel limits.
- Worker concurrency limits.
- Auto-expiration of temporary artifacts.
- No always-on GPU unless workload data justifies it.
