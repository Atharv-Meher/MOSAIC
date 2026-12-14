/**
 * Generated & synchronized TypeScript contracts for MOSAIC 2.0
 * Source of truth: contracts/openapi.yaml, contracts/mathematical-ir.schema.json,
 * contracts/evidence-item.schema.json, contracts/run-event.schema.json
 */

export type DomainType =
  | "geometry"
  | "algebra"
  | "calculus"
  | "linear_algebra"
  | "statistics"
  | "optimization"
  | "scientific"
  | "unknown";

export type RequestedDomain = Exclude<DomainType, "unknown"> | "auto";

export type ProvenanceOrigin = "explicit" | "perceived" | "inferred" | "computed";

export interface Provenance {
  origin: ProvenanceOrigin;
  evidence_id?: string;
  confidence?: number;
  note?: string;
}

export interface IRVariable {
  id: string;
  symbol: string;
  kind:
    | "scalar"
    | "integer"
    | "real"
    | "vector"
    | "matrix"
    | "point"
    | "angle"
    | "function"
    | "unknown";
  unit?: string | null;
  domain?: string | null;
  value?: number | string | null;
  provenance: Provenance;
}

export interface IRExpression {
  id: string;
  latex: string;
  normalized?: string | null;
  ast?: Record<string, unknown> | null;
  expression_type:
    | "equation"
    | "inequality"
    | "function"
    | "objective"
    | "derivative"
    | "integral"
    | "matrix"
    | "other";
  provenance: Provenance;
}

export interface IREntity {
  id: string;
  type:
    | "point"
    | "line"
    | "segment"
    | "circle"
    | "polygon"
    | "axis"
    | "curve"
    | "table"
    | "column"
    | "chart_series"
    | "other";
  label: string;
  attributes?: Record<string, unknown>;
  geometry?: Record<string, unknown> | null;
  provenance: Provenance;
}

export interface IRRelation {
  id: string;
  type:
    | "equals"
    | "parallel"
    | "perpendicular"
    | "collinear"
    | "incident"
    | "tangent"
    | "intersects"
    | "contains"
    | "greater_than"
    | "less_than"
    | "depends_on"
    | "other";
  subjects: string[];
  object?: string | number | null;
  provenance: Provenance;
}

export interface IRConstraint {
  id: string;
  expression: string;
  sense: "eq" | "le" | "ge" | "lt" | "gt";
  tolerance?: number | null;
  provenance: Provenance;
}

export interface IRAssumption {
  statement: string;
  provenance: Provenance;
  confirmed_by_user?: boolean;
}

export interface IRValidationIssue {
  code: string;
  message: string;
  path?: string;
}

export interface MathematicalIR {
  schema_version: "1.0";
  problem_id: string;
  domain: DomainType;
  variables: IRVariable[];
  expressions: IRExpression[];
  entities: IREntity[];
  relations: IRRelation[];
  constraints: IRConstraint[];
  assumptions: IRAssumption[];
  unknowns: string[];
  evidence_refs: string[];
  validation: {
    status: "valid" | "invalid" | "needs_review";
    issues: IRValidationIssue[];
  };
}

export interface EvidenceLocation {
  page?: number;
  frame?: number;
  timestamp_ms?: number;
  bbox?: [number, number, number, number];
  row?: number;
  column?: number;
  [key: string]: unknown;
}

export interface EvidenceItem {
  evidence_id: string;
  artifact_id: string;
  kind:
    | "text"
    | "equation"
    | "table_cell"
    | "image_region"
    | "video_frame"
    | "signal_window"
    | "retrieved_reference";
  origin: "supplied" | "extracted" | "retrieved" | "inferred" | "computed";
  location?: EvidenceLocation;
  content?: string | Record<string, unknown> | null;
  content_ref?: string | null;
  confidence?: number | null;
  extractor: string;
  extractor_version?: string | null;
  source_uri?: string | null;
  sha256?: string | null;
  created_at: string;
}

export type RunStatus =
  | "queued"
  | "ingesting"
  | "perceiving"
  | "validating_ir"
  | "planning"
  | "retrieving"
  | "executing"
  | "verifying"
  | "needs_input"
  | "succeeded"
  | "unsupported"
  | "inconclusive"
  | "failed"
  | "cancelled";

export type WorkflowType = "baseline" | "adaptive";

export interface RunBudget {
  max_wall_time_seconds: number;
  max_model_calls: number;
  max_tool_calls: number;
  max_retrieval_iterations: number;
}

export interface Workspace {
  id: string;
  name: string;
  created_at: string;
}

export interface Artifact {
  id: string;
  filename: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  status: "validated" | "rejected" | "processing";
  purpose?: string;
  download_url?: string;
  created_at?: string;
}

export interface Problem {
  id: string;
  workspace_id: string;
  instruction: string;
  requested_domain?: RequestedDomain;
  artifact_ids?: string[];
  created_at: string;
}

export interface Run {
  id: string;
  problem_id: string;
  status: RunStatus;
  workflow: WorkflowType;
  created_at: string;
  trace_id?: string;
  started_at?: string | null;
  completed_at?: string | null;
  ir?: MathematicalIR | null;
  budget_usage?: Record<string, unknown>;
}

export interface RunEvent {
  event_id: string;
  run_id: string;
  sequence: number;
  type: string;
  occurred_at: string;
  trace_id?: string;
  parent_event_id?: string | null;
  payload: Record<string, unknown>;
}

export type VerificationStatus =
  | "passed"
  | "failed"
  | "inconclusive"
  | "not_applicable";

export interface VerificationCheck {
  check_id?: string;
  check_type: string;
  status: VerificationStatus;
  method: string;
  tolerance?: number | null;
  observed_value?: unknown;
  expected_value?: unknown;
  explanation: string;
}

export interface ResultEnvelope {
  run_id: string;
  status: "succeeded" | "partially_verified" | "inconclusive" | "unsupported" | "failed";
  summary: string;
  outputs: Array<Record<string, unknown>>;
  evidence: Array<Record<string, unknown>>;
  verification: VerificationCheck[];
  limitations: string[];
  metrics: Record<string, unknown>;
  trace_id?: string;
  ir?: MathematicalIR | null;
  artifacts?: Array<Record<string, unknown>>;
  reproducibility?: Record<string, unknown>;
}
