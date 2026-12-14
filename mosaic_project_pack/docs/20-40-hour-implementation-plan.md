# 20 — 40-Hour Implementation Plan

## Rule

The target architecture is broad; the sprint deliverable is narrow. Build one complete product with two reliable use cases and an adaptive workflow comparison. Do not attempt all future modules in 40 hours.

## Hour-by-hour plan

| Time | Work | Exit criterion |
|---|---|---|
| 0–2 | Freeze requirements, repo, environment, CI, ADRs | API/frontend start locally; CI passes |
| 2–5 | DB schema, upload endpoint, object storage abstraction | Image/PDF/CSV metadata persisted safely |
| 5–8 | Image/PDF/CSV extraction adapters | Extraction output stored with provenance |
| 8–11 | Mathematical IR and JSON schema validation | One geometry fixture converts to valid IR |
| 11–15 | Geometry constraints + SymPy solver | Exact fixture solved and substitution check passes |
| 15–18 | CSV data validation + regression/statistics | Synthetic dataset analysis reproducible |
| 18–21 | Formula/text retrieval baseline | Retrieval returns ranked evidence with source refs |
| 21–24 | Workflow state machine and event timeline | Run can complete, fail, or request input |
| 24–27 | Verifier and adaptive heuristic | Fixed vs adaptive run comparison visible |
| 27–31 | Next.js workbench | Upload, run status, IR and result screens work |
| 31–34 | Charts, report export and trace view | End-to-end results inspectable |
| 34–37 | Docker, deployment, quotas, health checks | Public demo deployment functions |
| 37–40 | Tests, benchmark report, README, recording | Acceptance scenarios pass; known limits listed |

## Minimum scope cuts if time slips

1. Replace learned VLM extraction with a hosted VLM adapter; retain manual correction.
2. Limit geometry to points, lines, circles and a small set of relations.
3. Limit data analysis to validation, descriptive statistics and linear regression.
4. Use PostgreSQL full text plus embeddings only if time permits; defer graph DB.
5. Use heuristic adaptive routing; do not train a policy in the sprint.
6. Defer authentication complexity for a controlled demo, but isolate demo data and apply quotas.

## Daily rule

Every 4–5 hours, commit a working vertical slice. Do not spend the sprint polishing architecture diagrams while the end-to-end pipeline remains broken.

## Deliverables

- Deployed frontend and API.
- Docker Compose local environment.
- Two end-to-end workflows.
- Fixed and heuristic adaptive comparison.
- OpenAPI and JSON schemas.
- Benchmark report with measured data.
- README, architecture diagrams and 2–3 minute demo.
