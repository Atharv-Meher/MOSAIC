# 10 — Persistence and Data Model

## 1. Storage choices

- PostgreSQL: users, workspaces, problems, runs, events, tool calls, evidence metadata and evaluation records.
- pgvector: embeddings for text/formula/region records when retrieval is enabled.
- Object storage: original uploads, page images, plots, reports and model artifacts.
- Redis: queue and ephemeral cache; not the source of truth for run state.

## 2. ER diagram

```mermaid
erDiagram
  USER ||--o{ WORKSPACE : owns
  WORKSPACE ||--o{ PROBLEM : contains
  PROBLEM ||--o{ PROBLEM_ARTIFACT : references
  ARTIFACT ||--o{ PROBLEM_ARTIFACT : attached
  PROBLEM ||--o{ RUN : executed_as
  RUN ||--o{ RUN_EVENT : emits
  RUN ||--o{ TOOL_CALL : invokes
  RUN ||--o{ EVIDENCE_ITEM : uses
  RUN ||--o{ VERIFICATION_CHECK : checks
  RUN ||--o{ RESULT_ARTIFACT : produces
  ARTIFACT ||--o{ EVIDENCE_ITEM : source_of
  USER {
    uuid id PK
    string email
    datetime created_at
  }
  WORKSPACE {
    uuid id PK
    uuid owner_id FK
    string name
    datetime created_at
  }
  PROBLEM {
    uuid id PK
    uuid workspace_id FK
    text instruction
    string domain
    datetime created_at
  }
  ARTIFACT {
    uuid id PK
    uuid owner_id FK
    string storage_key
    string media_type
    string sha256
    bigint size_bytes
  }
  PROBLEM_ARTIFACT {
    uuid problem_id FK
    uuid artifact_id FK
    string role
  }
  RUN {
    uuid id PK
    uuid problem_id FK
    string status
    string workflow_version
    json config
    datetime started_at
    datetime completed_at
  }
  RUN_EVENT {
    uuid id PK
    uuid run_id FK
    int sequence
    string event_type
    json payload
    datetime occurred_at
  }
  TOOL_CALL {
    uuid id PK
    uuid run_id FK
    string tool_name
    string status
    json input_summary
    json output_summary
    int duration_ms
  }
  EVIDENCE_ITEM {
    uuid id PK
    uuid run_id FK
    uuid artifact_id FK
    string kind
    json location
    json content_metadata
  }
  VERIFICATION_CHECK {
    uuid id PK
    uuid run_id FK
    string check_type
    string status
    json details
  }
  RESULT_ARTIFACT {
    uuid id PK
    uuid run_id FK
    string kind
    string storage_key
    string sha256
  }
```

## 3. Indexing

Create indexes on owner/workspace/run relationships, run status and creation time, event `(run_id, sequence)`, artifact hash, and retrieval metadata. Use vector index only when corpus size/query volume justifies it; evaluate recall/latency before selecting index settings.

## 4. Retention

Define configurable retention for raw uploads, extracted text, event payloads and generated artifacts. Provide deletion of workspace-associated records and object-store files. Logs must not retain raw secrets or full sensitive documents by default.

## 5. Consistency

Run state is persisted in PostgreSQL. Events are append-only. Queue messages refer to run IDs and are idempotently processed. If the process crashes, a reconciler can find stale `queued`/`executing` records and recover or mark them failed according to policy.
