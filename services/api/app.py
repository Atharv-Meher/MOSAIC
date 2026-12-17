"""FastAPI application implementing contracts/openapi.yaml and 09-api-guide.md."""

from __future__ import annotations

import hashlib
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from mosaic_core.config import Settings, get_settings
from mosaic_core.domain.errors import (
    ConflictError,
    ForbiddenError,
    MosaicError,
    NotFoundError,
    QuotaExceededError,
    UnauthorizedError,
    ValidationError,
)
from mosaic_core.domain.models import (
    ArtifactPurpose,
    ArtifactStatus,
    RequestedDomain,
    RunBudget,
    RunStatus,
    WorkflowMode,
    utc_now,
)
from mosaic_core.ingestion.storage import LocalObjectStorage, ObjectStorage
from mosaic_core.ingestion.validator import validate_upload
from mosaic_core.ir.compiler import validate_ir_against_schema
from mosaic_core.models.adapter import OLLAMA_SUPPORTED_MODELS, build_model_adapter
from mosaic_core.observability.telemetry import get_logger
from mosaic_core.orchestration.queue import enqueue_run_id
from mosaic_core.persistence.db import check_db_ready, create_db_engine, ensure_user_exists, init_db
from mosaic_core.persistence.models import (
    ArtifactRow,
    ProblemArtifactRow,
    ProblemRow,
    ResultArtifactRow,
    RunEventRow,
    RunRow,
    ToolCallRow,
    WorkspaceRow,
)
from services.worker.processor import process_run

logger = get_logger("mosaic.api", service="api")


# --- Pydantic HTTP DTOs ---
class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class CreateProblemRequest(BaseModel):
    workspace_id: UUID
    instruction: str = Field(min_length=1, max_length=10000)
    artifact_ids: list[UUID] = Field(default_factory=list, max_length=10)
    requested_domain: RequestedDomain = RequestedDomain.AUTO


class BudgetInput(BaseModel):
    max_wall_time_seconds: int = Field(default=180, ge=5, le=900)
    max_model_calls: int = Field(default=5, ge=0, le=30)
    max_tool_calls: int = Field(default=20, ge=1, le=100)
    max_retrieval_iterations: int = Field(default=3, ge=0, le=10)


class CreateRunRequest(BaseModel):
    workflow: WorkflowMode = WorkflowMode.BASELINE
    model_name: str | None = Field(default=None, max_length=120)
    budget: BudgetInput = Field(default_factory=BudgetInput)


class UpdateIRRequest(BaseModel):
    ir: dict[str, Any]


# --- Token helpers ---
def sign_user_token(user_id: UUID, secret: str) -> str:
    uid = str(user_id)
    sig = hmac.new(secret.encode("utf-8"), uid.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{uid}.{sig}"


def verify_user_token(token: str, secret: str) -> UUID:
    parts = token.split(".")
    if len(parts) != 2:
        raise UnauthorizedError("Invalid bearer token format")
    uid_str, sig = parts
    expected = hmac.new(secret.encode("utf-8"), uid_str.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        raise UnauthorizedError("Invalid bearer token signature")
    try:
        return UUID(uid_str)
    except ValueError as exc:
        raise UnauthorizedError("Invalid user identifier in token") from exc


class AppContainer:
    def __init__(self, settings: Settings, *, run_inprocess_worker: bool = True) -> None:
        self.settings = settings
        self.engine = create_db_engine(settings.database_url)
        self.session_factory: sessionmaker[Session] = init_db(self.engine, settings)
        self.storage: ObjectStorage = LocalObjectStorage(settings.local_storage_dir)
        self.run_inprocess_worker = run_inprocess_worker
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mosaic-worker")


def create_app(
    settings: Settings | None = None,
    *,
    run_inprocess_worker: bool | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    inprocess = cfg.run_inprocess_worker if run_inprocess_worker is None else run_inprocess_worker
    container = AppContainer(cfg, run_inprocess_worker=inprocess)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        container.executor.shutdown(wait=False)

    app = FastAPI(
        title="MOSAIC API",
        version="1.0.0",
        description="API for workspaces, artifacts, problems, asynchronous runs and verified results.",
        lifespan=lifespan,
    )
    app.state.container = container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[cfg.web_base_url, "http://localhost:3000", "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next: Any) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid4().hex
        request.state.request_id = req_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        return response

    @app.exception_handler(MosaicError)
    async def mosaic_error_handler(request: Request, exc: MosaicError) -> JSONResponse:
        req_id = getattr(request.state, "request_id", uuid4().hex)
        return JSONResponse(
            status_code=exc.http_status,
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
                "request_id": req_id,
            },
        )

    @app.exception_handler(HTTPException)
    async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
        req_id = getattr(request.state, "request_id", uuid4().hex)
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": f"HTTP_{exc.status_code}",
                "message": str(exc.detail),
                "details": {},
                "request_id": req_id,
            },
        )

    def get_db() -> Any:
        with container.session_factory() as db:
            yield db

    def get_current_user(
        authorization: str | None = Header(default=None),
        db: Session = Depends(get_db),
    ) -> UUID:
        if authorization:
            scheme, _, token = authorization.partition(" ")
            if scheme.lower() != "bearer" or not token:
                raise UnauthorizedError("Authorization header must use Bearer token")
            uid = verify_user_token(token.strip(), container.settings.api_token_secret)
            ensure_user_exists(db, uid)
            db.commit()
            return uid
        if container.settings.auth_disabled_demo_mode:
            return UUID(container.settings.demo_user_id)
        raise UnauthorizedError("Authentication required")

    def _enqueue_run(run_id: str) -> None:
        enqueue_run_id(run_id, container.settings.redis_url)
        if container.run_inprocess_worker:
            container.executor.submit(
                process_run,
                run_id=run_id,
                session_factory=container.session_factory,
                storage=container.storage,
                settings=container.settings,
            )

    # --- Health Endpoints ---
    @app.get("/health/live")
    def health_live() -> dict[str, str]:
        return {"status": "alive"}

    @app.get("/health/ready")
    def health_ready() -> Response:
        db_ok = check_db_ready(container.engine)
        if not db_ok:
            return JSONResponse(
                status_code=503,
                content={"status": "unavailable", "database": "down"},
            )
        adapter_health = build_model_adapter(container.settings).health()
        return JSONResponse(
            status_code=200,
            content={
                "status": "ready",
                "database": "ok",
                "model_provider": container.settings.model_provider,
                "model_name": adapter_health.get("model", container.settings.model_name),
                "model_status": adapter_health.get("status", "ok"),
                "available_models": list(OLLAMA_SUPPORTED_MODELS),
            },
        )

    # --- Workspaces ---
    @app.post("/api/v1/workspaces", status_code=201)
    def create_workspace(
        body: CreateWorkspaceRequest,
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        ws = WorkspaceRow(
            id=str(uuid4()),
            owner_id=str(user_id),
            name=body.name.strip(),
            deletion_pending=False,
            created_at=utc_now(),
        )
        db.add(ws)
        db.commit()
        return {"id": ws.id, "name": ws.name, "created_at": ws.created_at.isoformat()}

    @app.get("/api/v1/workspaces")
    def list_workspaces(
        limit: int = Query(default=20, ge=1, le=100),
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = db.scalars(
            select(WorkspaceRow)
            .where(WorkspaceRow.owner_id == str(user_id), WorkspaceRow.deletion_pending.is_(False))
            .order_by(WorkspaceRow.created_at.desc())
            .limit(limit)
        ).all()
        return {
            "items": [{"id": r.id, "name": r.name, "created_at": r.created_at.isoformat()} for r in rows],
            "next_cursor": None,
        }

    @app.delete("/api/v1/workspaces/{workspace_id}", status_code=204)
    def delete_workspace(
        workspace_id: UUID,
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> Response:
        ws = db.get(WorkspaceRow, str(workspace_id))
        if ws is None or ws.owner_id != str(user_id):
            raise NotFoundError("Workspace not found")
        # Doc 27 deletion workflow: mark pending, cancel active runs, delete storage objects + relational rows
        ws.deletion_pending = True
        db.flush()

        probs = db.scalars(select(ProblemRow).where(ProblemRow.workspace_id == ws.id)).all()
        prob_ids = [p.id for p in probs]
        if prob_ids:
            runs = db.scalars(select(RunRow).where(RunRow.problem_id.in_(prob_ids))).all()
            run_ids = [r.id for r in runs]
            for r in runs:
                r.cancel_requested = True
            if run_ids:
                res_arts = db.scalars(
                    select(ResultArtifactRow).where(ResultArtifactRow.run_id.in_(run_ids))
                ).all()
                for ra in res_arts:
                    container.storage.delete(ra.storage_key)

        db.delete(ws)
        db.commit()
        return Response(status_code=204)

    # --- Artifacts ---
    @app.post("/api/v1/artifacts", status_code=201)
    async def upload_artifact(
        file: UploadFile = File(...),
        purpose: ArtifactPurpose = Form(default=ArtifactPurpose.PROBLEM_INPUT),
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        raw = await file.read()
        validated = validate_upload(
            filename=file.filename or "upload",
            content_type=file.content_type,
            data=raw,
            settings=container.settings,
        )
        storage_key, sha256, size_bytes = container.storage.put_bytes(
            namespace="artifacts",
            owner_id=user_id,
            extension=validated.extension,
            data=raw,
        )
        art = ArtifactRow(
            id=str(uuid4()),
            owner_id=str(user_id),
            filename=validated.filename,
            storage_key=storage_key,
            media_type=validated.media_type,
            sha256=sha256,
            size_bytes=size_bytes,
            purpose=purpose.value,
            status=ArtifactStatus.VALIDATED.value,
            metadata_json=validated.metadata,
            created_at=utc_now(),
        )
        db.add(art)
        db.commit()
        return {
            "id": art.id,
            "filename": art.filename,
            "media_type": art.media_type,
            "size_bytes": art.size_bytes,
            "sha256": art.sha256,
            "status": art.status,
            "purpose": art.purpose,
            "metadata": art.metadata_json,
            "download_url": f"/api/v1/artifacts/{art.id}/download",
            "created_at": art.created_at.isoformat(),
        }

    @app.get("/api/v1/artifacts/{artifact_id}")
    def get_artifact(
        artifact_id: UUID,
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        art = db.get(ArtifactRow, str(artifact_id))
        if art is None or art.owner_id != str(user_id):
            raise NotFoundError("Artifact not found")
        return {
            "id": art.id,
            "filename": art.filename,
            "media_type": art.media_type,
            "size_bytes": art.size_bytes,
            "sha256": art.sha256,
            "status": art.status,
            "purpose": art.purpose,
            "metadata": art.metadata_json,
            "download_url": f"/api/v1/artifacts/{art.id}/download",
            "created_at": art.created_at.isoformat(),
        }

    @app.get("/api/v1/artifacts/{artifact_id}/download")
    def download_artifact(
        artifact_id: UUID,
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> Response:
        art = db.get(ArtifactRow, str(artifact_id))
        if art is None or art.owner_id != str(user_id):
            raise NotFoundError("Artifact not found")
        data = container.storage.get_bytes(art.storage_key)
        return StreamingResponse(
            iter([data]),
            media_type=art.media_type,
            headers={"Content-Disposition": f'attachment; filename="{art.filename}"'},
        )

    # --- Problems ---
    @app.post("/api/v1/problems", status_code=201)
    def create_problem(
        body: CreateProblemRequest,
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        ws = db.get(WorkspaceRow, str(body.workspace_id))
        if ws is None or ws.owner_id != str(user_id) or ws.deletion_pending:
            raise NotFoundError("Workspace not found")

        for aid in body.artifact_ids:
            art = db.get(ArtifactRow, str(aid))
            if art is None or art.owner_id != str(user_id):
                raise NotFoundError(f"Artifact {aid} not found")

        prob = ProblemRow(
            id=str(uuid4()),
            workspace_id=str(body.workspace_id),
            owner_id=str(user_id),
            instruction=body.instruction,
            domain=body.requested_domain.value,
            created_at=utc_now(),
        )
        db.add(prob)
        db.flush()

        for aid in body.artifact_ids:
            db.add(ProblemArtifactRow(problem_id=prob.id, artifact_id=str(aid), role="input"))
        db.commit()

        return {
            "id": prob.id,
            "workspace_id": prob.workspace_id,
            "instruction": prob.instruction,
            "requested_domain": prob.domain,
            "artifact_ids": [str(a) for a in body.artifact_ids],
            "created_at": prob.created_at.isoformat(),
        }

    @app.get("/api/v1/workspaces/{workspace_id}/problems")
    def list_workspace_problems(
        workspace_id: UUID,
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        ws = db.get(WorkspaceRow, str(workspace_id))
        if ws is None or ws.owner_id != str(user_id):
            raise NotFoundError("Workspace not found")
        probs = db.scalars(
            select(ProblemRow)
            .where(ProblemRow.workspace_id == str(workspace_id))
            .order_by(ProblemRow.created_at.desc())
        ).all()
        return {
            "items": [
                {
                    "id": p.id,
                    "workspace_id": p.workspace_id,
                    "instruction": p.instruction,
                    "requested_domain": p.domain,
                    "created_at": p.created_at.isoformat(),
                }
                for p in probs
            ]
        }

    # --- Runs ---
    @app.post("/api/v1/problems/{problem_id}/runs", status_code=202)
    def create_run(
        problem_id: UUID,
        body: CreateRunRequest | None = None,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        prob = db.get(ProblemRow, str(problem_id))
        if prob is None or prob.owner_id != str(user_id):
            raise NotFoundError("Problem not found")

        req = body or CreateRunRequest()
        fingerprint = hashlib.sha256(
            json.dumps(req.model_dump(mode="json"), sort_keys=True).encode("utf-8")
        ).hexdigest()

        if idempotency_key:
            existing = db.scalars(
                select(RunRow).where(
                    RunRow.problem_id == prob.id,
                    RunRow.idempotency_key == idempotency_key,
                )
            ).first()
            if existing is not None:
                if existing.request_fingerprint != fingerprint:
                    raise ConflictError("Idempotency-Key conflicts with a different run payload")
                return {
                    "id": existing.id,
                    "problem_id": existing.problem_id,
                    "status": existing.status,
                    "workflow": existing.workflow,
                    "created_at": existing.created_at.isoformat(),
                    "trace_id": existing.trace_id,
                }

        # Concurrent run quota check (NFR-006 / 09-api-guide.md section 6)
        active_statuses = (
            RunStatus.QUEUED.value,
            RunStatus.INGESTING.value,
            RunStatus.PERCEIVING.value,
            RunStatus.VALIDATING_IR.value,
            RunStatus.PLANNING.value,
            RunStatus.RETRIEVING.value,
            RunStatus.EXECUTING.value,
            RunStatus.VERIFYING.value,
        )
        active_count = db.scalar(
            select(func.count(RunRow.id)).where(
                RunRow.owner_id == str(user_id),
                RunRow.status.in_(active_statuses),
            )
        ) or 0
        if active_count >= container.settings.max_concurrent_runs_per_user:
            raise QuotaExceededError(
                f"Concurrent run limit ({container.settings.max_concurrent_runs_per_user}) exceeded. Retry after active runs finish."
            )

        run_id = str(uuid4())
        trace_id = uuid4().hex
        run_row = RunRow(
            id=run_id,
            problem_id=prob.id,
            owner_id=str(user_id),
            status=RunStatus.QUEUED.value,
            workflow=req.workflow.value,
            workflow_version="0.1.0",
            config_json={
                "budget": req.budget.model_dump(mode="json"),
                **({"model_name": req.model_name} if req.model_name else {}),
            },
            budget_usage_json={},
            trace_id=trace_id,
            idempotency_key=idempotency_key,
            request_fingerprint=fingerprint,
            created_at=utc_now(),
        )
        db.add(run_row)
        db.commit()

        _enqueue_run(run_id)
        return {
            "id": run_row.id,
            "problem_id": run_row.problem_id,
            "status": run_row.status,
            "workflow": run_row.workflow,
            "created_at": run_row.created_at.isoformat(),
            "trace_id": run_row.trace_id,
        }

    @app.get("/api/v1/runs")
    def list_runs(
        limit: int = Query(default=30, ge=1, le=100),
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        rows = db.scalars(
            select(RunRow)
            .where(RunRow.owner_id == str(user_id))
            .order_by(RunRow.created_at.desc())
            .limit(limit)
        ).all()
        return {
            "items": [
                {
                    "id": r.id,
                    "problem_id": r.problem_id,
                    "status": r.status,
                    "workflow": r.workflow,
                    "created_at": r.created_at.isoformat(),
                    "started_at": r.started_at.isoformat() if r.started_at else None,
                    "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                    "trace_id": r.trace_id,
                }
                for r in rows
            ]
        }

    @app.get("/api/v1/runs/{run_id}")
    def get_run(
        run_id: UUID,
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        r = db.get(RunRow, str(run_id))
        if r is None or r.owner_id != str(user_id):
            raise NotFoundError("Run not found")
        tool_calls = db.scalars(
            select(ToolCallRow).where(ToolCallRow.run_id == r.id).order_by(ToolCallRow.created_at.asc())
        ).all()
        return {
            "id": r.id,
            "problem_id": r.problem_id,
            "status": r.status,
            "workflow": r.workflow,
            "workflow_version": r.workflow_version,
            "created_at": r.created_at.isoformat(),
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            "trace_id": r.trace_id,
            "ir": r.ir_json,
            "budget_usage": r.budget_usage_json,
            "tool_calls": [
                {
                    "id": tc.id,
                    "tool_name": tc.tool_name,
                    "tool_version": tc.tool_version,
                    "status": tc.status,
                    "duration_ms": tc.duration_ms,
                    "error_code": tc.error_code,
                    "input_summary": tc.input_summary,
                    "output_summary": tc.output_summary,
                }
                for tc in tool_calls
            ],
        }

    @app.post("/api/v1/runs/{run_id}/ir", status_code=202)
    def update_run_ir(
        run_id: UUID,
        body: UpdateIRRequest,
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        """Human-in-the-loop IR correction endpoint for needs_input runs (AC-1)."""
        r = db.get(RunRow, str(run_id))
        if r is None or r.owner_id != str(user_id):
            raise NotFoundError("Run not found")
        if r.status != RunStatus.NEEDS_INPUT.value:
            raise ConflictError(f"Run must be in 'needs_input' state to submit IR edits (currently '{r.status}')")

        schema_issues = validate_ir_against_schema(body.ir)
        if schema_issues:
            raise ValidationError("Submitted IR failed schema validation", details={"issues": schema_issues})

        r.ir_json = body.ir
        r.ir_json["validation"] = {"status": "valid", "issues": []}
        r.status = RunStatus.QUEUED.value
        r.result_json = None
        db.commit()

        _enqueue_run(r.id)
        return {
            "id": r.id,
            "problem_id": r.problem_id,
            "status": r.status,
            "workflow": r.workflow,
            "created_at": r.created_at.isoformat(),
            "trace_id": r.trace_id,
        }

    @app.get("/api/v1/runs/{run_id}/events")
    def get_run_events(
        run_id: UUID,
        after_sequence: int = Query(default=0, ge=0),
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        r = db.get(RunRow, str(run_id))
        if r is None or r.owner_id != str(user_id):
            raise NotFoundError("Run not found")
        rows = db.scalars(
            select(RunEventRow)
            .where(RunEventRow.run_id == r.id, RunEventRow.sequence > after_sequence)
            .order_by(RunEventRow.sequence.asc())
        ).all()
        return {
            "items": [
                {
                    "event_id": ev.id,
                    "run_id": ev.run_id,
                    "sequence": ev.sequence,
                    "type": ev.event_type,
                    "occurred_at": ev.occurred_at.isoformat(),
                    "trace_id": ev.trace_id,
                    "parent_event_id": ev.parent_event_id,
                    "payload": ev.payload_json,
                }
                for ev in rows
            ]
        }

    @app.get("/api/v1/runs/{run_id}/result")
    def get_run_result(
        run_id: UUID,
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> Response:
        r = db.get(RunRow, str(run_id))
        if r is None or r.owner_id != str(user_id):
            raise NotFoundError("Run not found")
        if r.result_json is None:
            return JSONResponse(
                status_code=202,
                content={"run_id": r.id, "status": r.status, "message": "Run has not completed yet."},
            )
        payload = dict(r.result_json)
        # Attach download URLs for generated result artifacts
        arts = payload.get("artifacts", [])
        for a in arts:
            a["download_url"] = f"/api/v1/runs/{r.id}/artifacts/{a['id']}/download"
        return JSONResponse(status_code=200, content=payload)

    @app.get("/api/v1/runs/{run_id}/artifacts/{result_artifact_id}/download")
    def download_result_artifact(
        run_id: UUID,
        result_artifact_id: UUID,
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> Response:
        r = db.get(RunRow, str(run_id))
        if r is None or r.owner_id != str(user_id):
            raise NotFoundError("Run not found")
        ra = db.get(ResultArtifactRow, str(result_artifact_id))
        if ra is None or ra.run_id != r.id:
            raise NotFoundError("Result artifact not found")
        data = container.storage.get_bytes(ra.storage_key)
        return StreamingResponse(
            iter([data]),
            media_type=ra.media_type,
            headers={"Content-Disposition": f'attachment; filename="{ra.filename}"'},
        )

    @app.post("/api/v1/runs/{run_id}/cancel", status_code=202)
    def cancel_run(
        run_id: UUID,
        user_id: UUID = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        r = db.get(RunRow, str(run_id))
        if r is None or r.owner_id != str(user_id):
            raise NotFoundError("Run not found")
        r.cancel_requested = True
        if r.status in (RunStatus.QUEUED.value, RunStatus.NEEDS_INPUT.value):
            r.status = RunStatus.CANCELLED.value
            r.completed_at = utc_now()
        db.commit()
        return {"id": r.id, "status": r.status, "cancel_requested": r.cancel_requested}

    # --- Benchmarks (MOSAIC-Bench Track A-E & Baseline vs Adaptive comparison) ---
    @app.get("/api/v1/benchmarks/latest")
    def get_latest_benchmark(user_id: UUID = Depends(get_current_user)) -> dict[str, Any]:
        from pathlib import Path
        from mosaic_core.evaluation.runner import run_benchmark

        report_path = Path("benchmarks/reports/latest_benchmark_report.json")
        if report_path.is_file():
            return json.loads(report_path.read_text(encoding="utf-8"))
        return run_benchmark(report_path)

    @app.post("/api/v1/benchmarks/run")
    def trigger_benchmark(user_id: UUID = Depends(get_current_user)) -> dict[str, Any]:
        from pathlib import Path
        from mosaic_core.evaluation.runner import run_benchmark

        report_path = Path("benchmarks/reports/latest_benchmark_report.json")
        return run_benchmark(report_path)

    return app


app = create_app()
