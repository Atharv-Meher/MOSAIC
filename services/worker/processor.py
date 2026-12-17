"""MOSAIC isolated worker job processor and stale-run reconciler (03-architecture.md, 10-data-model.md)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from mosaic_core.config import Settings
from mosaic_core.domain.models import (
    Artifact,
    ArtifactPurpose,
    ArtifactStatus,
    Problem,
    RequestedDomain,
    Run,
    RunBudget,
    RunEvent,
    RunStatus,
    WorkflowMode,
    utc_now,
)
from mosaic_core.ingestion.storage import ObjectStorage
from mosaic_core.models.adapter import build_model_adapter
from mosaic_core.observability.telemetry import get_logger
from mosaic_core.orchestration.controller import ExecutionContext, WorkflowOrchestrator
from mosaic_core.persistence.models import (
    ArtifactRow,
    EvidenceItemRow,
    ProblemArtifactRow,
    ProblemRow,
    ResultArtifactRow,
    RunEventRow,
    RunRow,
    ToolCallRow,
    VerificationCheckRow,
)

logger = get_logger("mosaic.worker", service="worker")

NON_TERMINAL_ACTIVE = (
    RunStatus.QUEUED.value,
    RunStatus.INGESTING.value,
    RunStatus.PERCEIVING.value,
    RunStatus.VALIDATING_IR.value,
    RunStatus.PLANNING.value,
    RunStatus.RETRIEVING.value,
    RunStatus.EXECUTING.value,
    RunStatus.VERIFYING.value,
)


def process_run(
    *,
    run_id: str,
    session_factory: sessionmaker[Session],
    storage: ObjectStorage,
    settings: Settings,
) -> RunStatus:
    """Idempotently execute a queued run and persist events, checks, and artifacts."""
    with session_factory() as db:
        run_row = db.get(RunRow, run_id)
        if run_row is None:
            raise ValueError(f"Run {run_id} not found")
        if run_row.status != RunStatus.QUEUED.value:
            return RunStatus(run_row.status)
        if run_row.cancel_requested:
            db.execute(
                update(RunRow)
                .where(RunRow.id == run_id, RunRow.status == RunStatus.QUEUED.value)
                .values(status=RunStatus.CANCELLED.value, completed_at=utc_now())
            )
            db.commit()
            return RunStatus.CANCELLED

        # Atomically claim the queued run so multiple workers cannot race
        claim = db.execute(
            update(RunRow)
            .where(RunRow.id == run_id, RunRow.status == RunStatus.QUEUED.value)
            .values(status=RunStatus.INGESTING.value, started_at=utc_now())
        )
        db.commit()
        if claim.rowcount == 0:
            db.refresh(run_row)
            return RunStatus(run_row.status)
        db.refresh(run_row)

        problem_row = db.get(ProblemRow, run_row.problem_id)
        if problem_row is None:
            run_row.status = RunStatus.FAILED.value
            run_row.completed_at = utc_now()
            db.commit()
            return RunStatus.FAILED

        pa_rows = db.scalars(
            select(ProblemArtifactRow).where(ProblemArtifactRow.problem_id == problem_row.id)
        ).all()
        artifact_ids = [pa.artifact_id for pa in pa_rows]
        artifact_rows = (
            db.scalars(select(ArtifactRow).where(ArtifactRow.id.in_(artifact_ids))).all()
            if artifact_ids
            else []
        )

        loaded_artifacts: list[tuple[Artifact, bytes]] = []
        for arow in artifact_rows:
            art = Artifact(
                id=UUID(arow.id),
                owner_id=UUID(arow.owner_id),
                filename=arow.filename,
                storage_key=arow.storage_key,
                media_type=arow.media_type,
                size_bytes=arow.size_bytes,
                sha256=arow.sha256,
                purpose=ArtifactPurpose(arow.purpose),
                status=ArtifactStatus(arow.status),
                metadata=arow.metadata_json,
                created_at=arow.created_at,
            )
            raw = storage.get_bytes(arow.storage_key)
            loaded_artifacts.append((art, raw))

        problem = Problem(
            id=UUID(problem_row.id),
            workspace_id=UUID(problem_row.workspace_id),
            owner_id=UUID(problem_row.owner_id),
            instruction=problem_row.instruction,
            requested_domain=RequestedDomain(problem_row.domain),
            artifact_ids=[UUID(aid) for aid in artifact_ids],
            created_at=problem_row.created_at,
        )
        budget_cfg = run_row.config_json.get("budget", {})
        run_model_name = run_row.config_json.get("model_name")
        run = Run(
            id=UUID(run_row.id),
            problem_id=UUID(run_row.problem_id),
            owner_id=UUID(run_row.owner_id),
            status=RunStatus.QUEUED,
            workflow=WorkflowMode(run_row.workflow),
            workflow_version=run_row.workflow_version,
            budget=RunBudget(**budget_cfg),
            trace_id=run_row.trace_id,
            idempotency_key=run_row.idempotency_key,
            cancel_requested=run_row.cancel_requested,
            created_at=run_row.created_at,
        )
        ir_override = (
            run_row.ir_json
            if (run_row.ir_json and run_row.ir_json.get("validation", {}).get("status") == "valid")
            else None
        )
        # Clear prior run events/checks only when resuming from needs_input? Keep sequence monotonic!
        existing_max_seq = (
            db.scalars(
                select(RunEventRow.sequence)
                .where(RunEventRow.run_id == run_id)
                .order_by(RunEventRow.sequence.desc())
            ).first()
            or 0
        )

    def _on_status(new_status: RunStatus) -> None:
        with session_factory() as sdb:
            r = sdb.get(RunRow, run_id)
            if r is not None:
                r.status = new_status.value
                if r.started_at is None:
                    r.started_at = utc_now()
                sdb.commit()

    def _on_event(ev: RunEvent) -> None:
        with session_factory() as edb:
            edb.add(
                RunEventRow(
                    id=str(ev.event_id),
                    run_id=str(ev.run_id),
                    sequence=existing_max_seq + ev.sequence,
                    event_type=ev.type,
                    trace_id=ev.trace_id,
                    parent_event_id=str(ev.parent_event_id) if ev.parent_event_id else None,
                    payload_json=ev.payload,
                    occurred_at=ev.occurred_at,
                )
            )
            edb.commit()

    def _check_cancelled() -> bool:
        with session_factory() as cdb:
            r = cdb.get(RunRow, run_id)
            return bool(r and r.cancel_requested)

    orchestrator = WorkflowOrchestrator()
    output = orchestrator.execute(
        ExecutionContext(
            run=run,
            problem=problem,
            artifacts=loaded_artifacts,
            storage=storage,
            model_adapter=build_model_adapter(settings, model_name_override=run_model_name),
            settings=settings,
            ir_override=ir_override,
            on_event=_on_event,
            on_status=_on_status,
            check_cancelled=_check_cancelled,
        )
    )

    with session_factory() as fdb:
        r = fdb.get(RunRow, run_id)
        if r is not None:
            r.status = output.final_status.value
            r.ir_json = output.ir
            r.result_json = output.result.model_dump(mode="json")
            r.budget_usage_json = run.budget_usage.model_dump(mode="json")
            r.started_at = run.started_at
            r.completed_at = run.completed_at

        for tc in output.tool_calls:
            fdb.add(
                ToolCallRow(
                    id=str(tc.id),
                    run_id=run_id,
                    tool_name=tc.tool_name,
                    tool_version=tc.tool_version,
                    status=tc.status,
                    input_summary=tc.input_summary,
                    output_summary=tc.output_summary,
                    error_code=tc.error_code,
                    duration_ms=tc.duration_ms,
                    created_at=tc.created_at,
                )
            )

        for ev_item in output.evidence_items:
            fdb.add(
                EvidenceItemRow(
                    id=str(ev_item.evidence_id),
                    run_id=run_id,
                    artifact_id=str(ev_item.artifact_id),
                    kind=ev_item.kind.value,
                    origin=ev_item.origin.value,
                    location_json=ev_item.location.model_dump(exclude_none=True) if ev_item.location else None,
                    content_metadata={"content": ev_item.content, "confidence": ev_item.confidence},
                    extractor=ev_item.extractor,
                    created_at=ev_item.created_at,
                )
            )

        for chk in output.result.verification:
            fdb.add(
                VerificationCheckRow(
                    id=str(chk.check_id),
                    run_id=run_id,
                    check_type=chk.check_type,
                    status=chk.status.value,
                    method=chk.method,
                    details_json=chk.model_dump(mode="json"),
                )
            )

        for ra in output.result_artifacts:
            fdb.add(
                ResultArtifactRow(
                    id=str(ra.id),
                    run_id=run_id,
                    kind=ra.kind,
                    filename=ra.filename,
                    media_type=ra.media_type,
                    storage_key=ra.storage_key,
                    sha256=ra.sha256,
                    size_bytes=ra.size_bytes,
                )
            )
        fdb.commit()

    logger.info(
        f"Processed run {run_id} -> {output.final_status.value}",
        extra={"run_id": run_id, "trace_id": run.trace_id, "event_type": "run.finished"},
    )
    return output.final_status


def reconcile_stale_runs(
    *,
    session_factory: sessionmaker[Session],
    stale_after_seconds: int = 300,
) -> list[str]:
    """Recover or mark failed runs left non-terminal after a worker crash (AC-4, doc 10)."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=stale_after_seconds)
    reconciled: list[str] = []

    with session_factory() as db:
        stale_rows = db.scalars(
            select(RunRow).where(
                RunRow.status.in_(NON_TERMINAL_ACTIVE),
                RunRow.created_at < cutoff,
            )
        ).all()

        for row in stale_rows:
            prev = row.status
            row.status = RunStatus.FAILED.value
            row.completed_at = utc_now()
            row.result_json = {
                "run_id": row.id,
                "status": "failed",
                "summary": f"Worker interrupted while run was in '{prev}' state; marked failed by reconciler.",
                "outputs": [],
                "evidence": [],
                "verification": [],
                "limitations": ["Worker crash/timeout detected; no partial output reported as verified."],
                "metrics": {},
                "trace_id": row.trace_id,
            }
            max_seq = (
                db.scalars(
                    select(RunEventRow.sequence)
                    .where(RunEventRow.run_id == row.id)
                    .order_by(RunEventRow.sequence.desc())
                ).first()
                or 0
            )
            db.add(
                RunEventRow(
                    id=str(UUID(int=int(datetime.now(timezone.utc).timestamp() * 1e6) & ((1 << 128) - 1))),
                    run_id=row.id,
                    sequence=max_seq + 1,
                    event_type="run.failed",
                    trace_id=row.trace_id,
                    payload_json={"reason": "worker_interrupted_reconciled", "previous_status": prev},
                    occurred_at=utc_now(),
                )
            )
            reconciled.append(row.id)
        db.commit()

    return reconciled
