"""Canonical domain entities, enums, and state transitions.

Pure Python + Pydantic only; zero dependencies on FastAPI, SQLAlchemy, or model SDKs.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DomainType(str, Enum):
    GEOMETRY = "geometry"
    ALGEBRA = "algebra"
    CALCULUS = "calculus"
    LINEAR_ALGEBRA = "linear_algebra"
    STATISTICS = "statistics"
    OPTIMIZATION = "optimization"
    SCIENTIFIC = "scientific"
    UNKNOWN = "unknown"


class RequestedDomain(str, Enum):
    GEOMETRY = "geometry"
    ALGEBRA = "algebra"
    CALCULUS = "calculus"
    LINEAR_ALGEBRA = "linear_algebra"
    STATISTICS = "statistics"
    OPTIMIZATION = "optimization"
    SCIENTIFIC = "scientific"
    AUTO = "auto"


class ArtifactPurpose(str, Enum):
    PROBLEM_INPUT = "problem_input"
    REFERENCE = "reference"
    DATASET = "dataset"
    OTHER = "other"


class ArtifactStatus(str, Enum):
    VALIDATED = "validated"
    REJECTED = "rejected"
    PROCESSING = "processing"


class RunStatus(str, Enum):
    QUEUED = "queued"
    INGESTING = "ingesting"
    PERCEIVING = "perceiving"
    VALIDATING_IR = "validating_ir"
    PLANNING = "planning"
    RETRIEVING = "retrieving"
    EXECUTING = "executing"
    VERIFYING = "verifying"
    NEEDS_INPUT = "needs_input"
    SUCCEEDED = "succeeded"
    UNSUPPORTED = "unsupported"
    INCONCLUSIVE = "inconclusive"
    FAILED = "failed"
    CANCELLED = "cancelled"


TERMINAL_RUN_STATUSES: frozenset[RunStatus] = frozenset(
    {
        RunStatus.SUCCEEDED,
        RunStatus.UNSUPPORTED,
        RunStatus.INCONCLUSIVE,
        RunStatus.FAILED,
        RunStatus.CANCELLED,
    }
)


ALLOWED_TRANSITIONS: dict[RunStatus, frozenset[RunStatus]] = {
    RunStatus.QUEUED: frozenset({RunStatus.INGESTING, RunStatus.CANCELLED, RunStatus.FAILED}),
    RunStatus.INGESTING: frozenset({RunStatus.PERCEIVING, RunStatus.FAILED, RunStatus.CANCELLED}),
    RunStatus.PERCEIVING: frozenset({RunStatus.VALIDATING_IR, RunStatus.FAILED, RunStatus.CANCELLED}),
    RunStatus.VALIDATING_IR: frozenset(
        {RunStatus.PLANNING, RunStatus.NEEDS_INPUT, RunStatus.UNSUPPORTED, RunStatus.FAILED, RunStatus.CANCELLED}
    ),
    RunStatus.NEEDS_INPUT: frozenset({RunStatus.VALIDATING_IR, RunStatus.CANCELLED, RunStatus.FAILED}),
    RunStatus.PLANNING: frozenset({RunStatus.RETRIEVING, RunStatus.EXECUTING, RunStatus.UNSUPPORTED, RunStatus.FAILED, RunStatus.CANCELLED}),
    RunStatus.RETRIEVING: frozenset({RunStatus.EXECUTING, RunStatus.NEEDS_INPUT, RunStatus.UNSUPPORTED, RunStatus.FAILED, RunStatus.CANCELLED}),
    RunStatus.EXECUTING: frozenset({RunStatus.VERIFYING, RunStatus.UNSUPPORTED, RunStatus.FAILED, RunStatus.CANCELLED}),
    RunStatus.VERIFYING: frozenset(
        {
            RunStatus.RETRIEVING,  # bounded replanning
            RunStatus.PLANNING,
            RunStatus.SUCCEEDED,
            RunStatus.INCONCLUSIVE,
            RunStatus.UNSUPPORTED,
            RunStatus.NEEDS_INPUT,
            RunStatus.FAILED,
            RunStatus.CANCELLED,
        }
    ),
    RunStatus.SUCCEEDED: frozenset(),
    RunStatus.UNSUPPORTED: frozenset(),
    RunStatus.INCONCLUSIVE: frozenset(),
    RunStatus.FAILED: frozenset(),
    RunStatus.CANCELLED: frozenset(),
}


class WorkflowMode(str, Enum):
    BASELINE = "baseline"
    ADAPTIVE = "adaptive"


class EvidenceKind(str, Enum):
    TEXT = "text"
    EQUATION = "equation"
    TABLE_CELL = "table_cell"
    IMAGE_REGION = "image_region"
    VIDEO_FRAME = "video_frame"
    SIGNAL_WINDOW = "signal_window"
    RETRIEVED_REFERENCE = "retrieved_reference"


class EvidenceOrigin(str, Enum):
    SUPPLIED = "supplied"
    EXTRACTED = "extracted"
    RETRIEVED = "retrieved"
    INFERRED = "inferred"
    COMPUTED = "computed"


class VerificationStatus(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"
    NOT_APPLICABLE = "not_applicable"


class ResultStatus(str, Enum):
    SUCCEEDED = "succeeded"
    PARTIALLY_VERIFIED = "partially_verified"
    INCONCLUSIVE = "inconclusive"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"


class Workspace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID = Field(default_factory=uuid4)
    owner_id: UUID
    name: str = Field(min_length=1, max_length=120)
    created_at: datetime = Field(default_factory=utc_now)


class Artifact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID = Field(default_factory=uuid4)
    owner_id: UUID
    filename: str
    storage_key: str
    media_type: str
    size_bytes: int = Field(ge=0)
    sha256: str
    purpose: ArtifactPurpose = ArtifactPurpose.PROBLEM_INPUT
    status: ArtifactStatus = ArtifactStatus.VALIDATED
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class Problem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID = Field(default_factory=uuid4)
    workspace_id: UUID
    owner_id: UUID
    instruction: str = Field(min_length=1, max_length=10000)
    requested_domain: RequestedDomain = RequestedDomain.AUTO
    artifact_ids: list[UUID] = Field(default_factory=list, max_length=10)
    created_at: datetime = Field(default_factory=utc_now)


class RunBudget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_wall_time_seconds: int = Field(default=180, ge=5, le=900)
    max_model_calls: int = Field(default=5, ge=0, le=30)
    max_tool_calls: int = Field(default=20, ge=1, le=100)
    max_retrieval_iterations: int = Field(default=3, ge=0, le=10)
    max_retries: int = Field(default=2, ge=0, le=5)


class BudgetUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    wall_time_seconds: float = 0.0
    model_calls: int = 0
    tool_calls: int = 0
    retrieval_iterations: int = 0
    retries: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class Run(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID = Field(default_factory=uuid4)
    problem_id: UUID
    owner_id: UUID
    status: RunStatus = RunStatus.QUEUED
    workflow: WorkflowMode = WorkflowMode.BASELINE
    workflow_version: str = "0.1.0"
    budget: RunBudget = Field(default_factory=RunBudget)
    budget_usage: BudgetUsage = Field(default_factory=BudgetUsage)
    trace_id: str = Field(default_factory=lambda: uuid4().hex)
    idempotency_key: str | None = None
    request_fingerprint: str | None = None
    cancel_requested: bool = False
    created_at: datetime = Field(default_factory=utc_now)
    started_at: datetime | None = None
    completed_at: datetime | None = None


class EvidenceLocation(BaseModel):
    model_config = ConfigDict(extra="allow")
    page: int | None = Field(default=None, ge=1)
    frame: int | None = Field(default=None, ge=0)
    timestamp_ms: int | None = Field(default=None, ge=0)
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)
    row: int | None = None
    column: int | None = None


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence_id: UUID = Field(default_factory=uuid4)
    artifact_id: UUID
    kind: EvidenceKind
    origin: EvidenceOrigin
    location: EvidenceLocation | None = None
    content: str | dict[str, Any] | None = None
    content_ref: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    extractor: str
    extractor_version: str | None = None
    source_uri: str | None = None
    sha256: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class RunEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: UUID = Field(default_factory=uuid4)
    run_id: UUID
    sequence: int = Field(ge=1)
    type: str = Field(pattern=r"^[a-z][a-z0-9_.-]+$")
    occurred_at: datetime = Field(default_factory=utc_now)
    trace_id: str
    parent_event_id: UUID | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class ToolCallRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID = Field(default_factory=uuid4)
    run_id: UUID
    tool_name: str
    tool_version: str
    status: Literal["started", "succeeded", "failed"]
    input_summary: dict[str, Any] = Field(default_factory=dict)
    output_summary: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    duration_ms: int = 0
    deterministic: bool = True
    created_at: datetime = Field(default_factory=utc_now)


class VerificationCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    check_id: UUID = Field(default_factory=uuid4)
    check_type: str
    status: VerificationStatus
    method: str
    tolerance: float | None = None
    observed_value: Any = None
    expected_value: Any = None
    explanation: str


class ResultArtifactRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID = Field(default_factory=uuid4)
    run_id: UUID
    kind: Literal["plot", "report_json", "report_markdown", "table_csv", "ir_json"]
    filename: str
    media_type: str
    storage_key: str
    sha256: str
    size_bytes: int


class ResultEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: UUID
    status: ResultStatus
    summary: str
    outputs: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    verification: list[VerificationCheck] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    trace_id: str
    ir: dict[str, Any] | None = None
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    reproducibility: dict[str, Any] = Field(default_factory=dict)
