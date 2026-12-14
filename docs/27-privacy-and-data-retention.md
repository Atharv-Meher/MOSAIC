# 27 — Privacy and Data Retention Policy (Implementation Template)

> This is a technical policy template, not legal advice. Before a public release, adapt it to the actual hosting providers, jurisdictions, data flows and applicable law.

## 1. Data categories

- Account/session data.
- User instructions and workspace metadata.
- Uploaded documents, images and datasets.
- Extracted text, equations, tables and embeddings.
- Model/tool requests and responses.
- Execution traces, metrics and generated reports.

## 2. Processing transparency

Before upload, explain:

- Which file types are accepted.
- Whether external model providers may receive content or extracted excerpts.
- Which providers are used and for what purpose.
- How long original files, intermediate extracts and reports are retained.
- How the user can delete a workspace and associated artifacts.
- Whether any data is used for model training (default: no).

## 3. Data minimization

- Send only the minimum necessary excerpt/region to an external provider.
- Prefer local deterministic solvers for symbolic/numerical tasks.
- Do not log complete user documents or images by default.
- Store embeddings only when retrieval functionality is enabled and disclosed.
- Do not collect sensitive personal data unless essential to the use case.

## 4. Proposed demo retention defaults

These are starting configuration values and must be confirmed before launch:

| Data | Proposed retention |
|---|---|
| Raw uploaded files | 7 days after last activity |
| Extracted intermediate content | Same as source artifact or shorter |
| Run events and redacted traces | 30 days |
| Generated reports | 30 days or until workspace deletion |
| Aggregated non-identifying service metrics | 90 days |
| Secrets | Never stored in application data tables or logs |

## 5. Deletion workflow

A workspace deletion request should:

1. Mark workspace as deletion-pending.
2. Prevent new runs.
3. Cancel or stop active workers where safe.
4. Delete relational records in dependency order.
5. Delete source and result objects.
6. Invalidate cached embeddings/results.
7. Record a minimal deletion audit event without retaining deleted content.
8. Confirm completion to the user.

## 6. External providers

Maintain a provider register containing provider name, region, data types sent, retention/usage terms, DPA status where applicable and fallback behavior. Do not claim zero retention or no training unless the provider contract and settings support it.
