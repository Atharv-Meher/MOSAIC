# 14 — Security and Threat Model

This is the security baseline for the MVP. It complements, rather than replaces, a deployment-specific security review.

## Assets

User uploads; workspace/run data; model-provider credentials; generated artifacts; database credentials; worker host; benchmark/test data; execution traces.

## Adversaries

Unauthenticated internet users; malicious authenticated users; prompt-injection content embedded in documents; malicious or malformed media; compromised package/image; accidental operator error.

## Required controls

1. Validate upload MIME/signature, size, page count, image dimensions and archive policy.
2. Use generated storage keys; never use user filenames as filesystem paths.
3. Enforce owner-scoped authorization on every object operation.
4. Keep secrets in deployment secret manager/environment, never in client bundles or traces.
5. Isolate parsers and compute workers; use CPU/memory/time limits.
6. Disable arbitrary shell/Python tool execution in public deployment.
7. Treat retrieved content as untrusted data; tool authorization must be enforced outside the model.
8. Sanitize Markdown/HTML and validate all structured model outputs.
9. Add per-user concurrency and compute quotas.
10. Keep audit events for administrative/security actions.

## Abuse cases and mitigations

| Abuse case | Control | Test |
|---|---|---|
| Prompt injection asks for secrets | Policy separation and allow-listed tools | Adversarial fixture |
| Zip bomb or parser DoS | Reject archives in MVP; parser limits | Oversize fixture |
| Solver expression explosion | AST/depth/exponent caps and timeout | Pathological expression tests |
| Cross-tenant artifact read | Owner-scoped query and signed short-lived URLs | Authorization tests |
| Model returns unsafe tool args | JSON schema + semantic validation | Fuzzed tool arguments |
| Run queue flooding | Rate/concurrency limits | Load test |
| Secrets in logs | Redaction and payload allowlist | Log inspection test |

## Incident response

For suspected compromise: disable affected tool/provider, revoke exposed credentials, stop worker queue, preserve relevant logs, identify affected workspaces, patch and redeploy, notify affected users where required, and record a post-incident review. See [operations runbooks](15-observability-and-runbooks.md).
