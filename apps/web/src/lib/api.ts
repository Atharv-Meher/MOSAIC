import type {
  Artifact,
  Problem,
  RequestedDomain,
  ResultEnvelope,
  Run,
  RunBudget,
  RunEvent,
  WorkflowType,
  Workspace,
} from "@mosaic/contracts";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

export class ApiError extends Error {
  code: string;
  status: number;
  details?: Record<string, unknown>;
  requestId?: string;

  constructor(
    message: string,
    status: number,
    code = "API_ERROR",
    details?: Record<string, unknown>,
    requestId?: string
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
  });

  if (!res.ok && res.status !== 202) {
    let errPayload: Record<string, unknown> = {};
    try {
      errPayload = await res.json();
    } catch {
      errPayload = { message: res.statusText };
    }
    throw new ApiError(
      String(errPayload.message || "Request failed"),
      res.status,
      String(errPayload.code || `HTTP_${res.status}`),
      errPayload.details as Record<string, unknown> | undefined,
      errPayload.request_id as string | undefined
    );
  }
  if (res.status === 204) {
    return {} as T;
  }
  return (await res.json()) as T;
}

export function getApiBaseUrl(): string {
  return API_BASE;
}

export async function checkHealth(): Promise<{
  status: string;
  model_provider?: string;
  model_name?: string;
  model_status?: string;
  available_models?: string[];
}> {
  return requestJson("/health/ready");
}

export async function listWorkspaces(): Promise<{ items: Workspace[] }> {
  return requestJson("/api/v1/workspaces");
}

export async function createWorkspace(name: string): Promise<Workspace> {
  return requestJson("/api/v1/workspaces", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

export async function deleteWorkspace(workspaceId: string): Promise<void> {
  await requestJson(`/api/v1/workspaces/${workspaceId}`, { method: "DELETE" });
}

export async function uploadArtifact(
  file: File,
  purpose: "problem_input" | "reference" | "dataset" | "other" = "problem_input"
): Promise<Artifact> {
  const form = new FormData();
  form.append("file", file);
  form.append("purpose", purpose);
  return requestJson("/api/v1/artifacts", { method: "POST", body: form });
}

export async function createProblem(params: {
  workspace_id: string;
  instruction: string;
  artifact_ids: string[];
  requested_domain: RequestedDomain;
}): Promise<Problem> {
  return requestJson("/api/v1/problems", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export async function createRun(
  problemId: string,
  params: { workflow: WorkflowType; budget: RunBudget; modelName?: string; idempotencyKey?: string }
): Promise<Run> {
  return requestJson(`/api/v1/problems/${problemId}/runs`, {
    method: "POST",
    headers: params.idempotencyKey ? { "Idempotency-Key": params.idempotencyKey } : undefined,
    body: JSON.stringify({
      workflow: params.workflow,
      budget: params.budget,
      ...(params.modelName ? { model_name: params.modelName } : {}),
    }),
  });
}

export async function listRuns(): Promise<{ items: Run[] }> {
  return requestJson("/api/v1/runs");
}

export async function getRun(runId: string): Promise<Run & { tool_calls?: Array<Record<string, unknown>> }> {
  return requestJson(`/api/v1/runs/${runId}`);
}

export async function submitIrCorrection(runId: string, ir: Record<string, unknown>): Promise<Run> {
  return requestJson(`/api/v1/runs/${runId}/ir`, {
    method: "POST",
    body: JSON.stringify({ ir }),
  });
}

export async function getRunEvents(runId: string, afterSequence = 0): Promise<{ items: RunEvent[] }> {
  return requestJson(`/api/v1/runs/${runId}/events?after_sequence=${afterSequence}`);
}

export async function getRunResult(
  runId: string
): Promise<{ pending: boolean; data: ResultEnvelope | { status: string; message: string } }> {
  const res = await fetch(`${API_BASE}/api/v1/runs/${runId}/result`);
  const data = await res.json();
  if (res.status === 202) {
    return { pending: true, data };
  }
  if (!res.ok) {
    throw new ApiError(String(data.message || "Failed to fetch result"), res.status, String(data.code || "ERR"));
  }
  return { pending: false, data: data as ResultEnvelope };
}

export async function cancelRun(runId: string): Promise<{ id: string; status: string }> {
  return requestJson(`/api/v1/runs/${runId}/cancel`, { method: "POST" });
}

export async function getLatestBenchmark(): Promise<Record<string, unknown>> {
  return requestJson("/api/v1/benchmarks/latest");
}

export async function triggerBenchmark(): Promise<Record<string, unknown>> {
  return requestJson("/api/v1/benchmarks/run", { method: "POST" });
}
