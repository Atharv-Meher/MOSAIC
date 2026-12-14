# 26 — Development Standards

## 1. General rules

- Prefer readable, typed, testable code to clever abstractions.
- Keep domain logic independent of web framework, database and model-provider SDKs.
- Use explicit interfaces for provider, retrieval, solver and storage adapters.
- Avoid global mutable run state.
- Do not put secrets, raw user files or large payloads in logs.
- Validate all external data at boundaries.
- Use feature flags for unfinished capabilities.

## 2. Python standards

- Python 3.12+ is the target unless dependency compatibility requires otherwise.
- Use type hints and Pydantic models at service boundaries.
- Use `ruff` for lint/format and `mypy` or `pyright` for static checks.
- Use `pytest` for tests.
- Pin dependencies with a lock file.
- Avoid `eval`, unrestricted `exec` and arbitrary shell execution.

## 3. TypeScript standards

- TypeScript strict mode.
- App Router for route/page structure.
- Keep client components small; do not put model/provider secrets in client code.
- Validate API responses with generated types or runtime schemas.
- Use accessible components and explicit loading/error/empty states.

## 4. API and schema standards

- API is versioned under `/api/v1`.
- Use UUIDs and UTC timestamps.
- Structured error response: code, message, details, request ID.
- Every external/model output must pass schema validation.
- Schema breaking changes require versioning and migration notes.
- Use idempotency for job-submission endpoints.

## 5. Git workflow

- `main` must remain deployable.
- Use short-lived branches: `feat/`, `fix/`, `docs/`, `test/`.
- Commit messages use `type(scope): summary`, e.g. `feat(ir): add constraint validation`.
- A change should include tests and docs for behavior changes.
- Do not commit generated datasets, large model weights, `.env` or user uploads.

## 6. Review checklist

- Does the change have a clear requirement/issue?
- Are inputs validated and outputs typed?
- Are errors and timeouts handled?
- Are tenant boundaries preserved?
- Is the action bounded by budgets?
- Is there a test for the expected behavior and failure case?
- Are metrics/events updated?
- Are docs/diagrams/contracts still accurate?
