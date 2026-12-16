"""Workflow orchestrator executing baseline and adaptive reasoning pipelines."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable
from uuid import UUID

from mosaic_core import __version__ as CORE_VERSION
from mosaic_core.config import Settings
from mosaic_core.domain.errors import BudgetExhaustedError, MosaicError
from mosaic_core.domain.models import (
    Artifact,
    EvidenceItem,
    Problem,
    ResultArtifactRecord,
    ResultEnvelope,
    ResultStatus,
    Run,
    RunEvent,
    RunStatus,
    ToolCallRecord,
    VerificationCheck,
    VerificationStatus,
    WorkflowMode,
    utc_now,
)
from mosaic_core.ingestion.extractors import extract_artifact_evidence
from mosaic_core.ingestion.storage import ObjectStorage
from mosaic_core.ir.compiler import compile_mathematical_ir, validate_ir_against_schema
from mosaic_core.math.registry import select_solver
from mosaic_core.models.adapter import ModelAdapter
from mosaic_core.observability.telemetry import redact_secrets
from mosaic_core.orchestration.budget import BudgetTracker, assert_transition
from mosaic_core.perception.pipeline import perceive_inputs
from mosaic_core.retrieval.engine import retrieve_evidence
from mosaic_core.tools.registry import get_tool_spec
from mosaic_core.verification.verifier import verify_solution


@dataclass
class AdaptiveDecision:
    action: str
    expected_quality_gain: float
    cost: float
    latency_est: float
    risk: float
    utility: float
    selected: bool


def score_adaptive_actions(
    *,
    domain: str,
    has_evidence: bool,
    has_csv: bool,
    has_equations: bool,
    lam: float = 0.2,
    mu: float = 0.1,
    nu: float = 0.15,
) -> list[AdaptiveDecision]:
    """Heuristic utility controller (06-agent-runtime.md section 5):
    utility(action) = expected_quality_gain - lambda*cost - mu*latency - nu*risk
    """
    candidates = [
        ("retrieve_evidence", 0.72 if has_evidence else 0.05, 0.10, 0.15, 0.05),
        ("solve_symbolic", 0.90 if domain in ("algebra", "calculus", "linear_algebra") and has_equations else 0.15, 0.10, 0.20, 0.05),
        ("solve_constraints", 0.90 if domain == "geometry" else 0.10, 0.20, 0.25, 0.10),
        ("fit_regression", 0.92 if domain == "statistics" and has_csv else 0.10, 0.25, 0.45, 0.10),
    ]
    decisions: list[AdaptiveDecision] = []
    best_u = -1e9
    best_action = ""
    for action, q, c, lat, r in candidates:
        u = round(q - lam * c - mu * lat - nu * r, 4)
        if u > best_u:
            best_u = u
            best_action = action
        decisions.append(
            AdaptiveDecision(
                action=action,
                expected_quality_gain=q,
                cost=c,
                latency_est=lat,
                risk=r,
                utility=u,
                selected=False,
            )
        )
    for d in decisions:
        if d.action == best_action:
            d.selected = True
    decisions.sort(key=lambda x: x.utility, reverse=True)
    return decisions


@dataclass
class ExecutionContext:
    run: Run
    problem: Problem
    artifacts: list[tuple[Artifact, bytes]]
    storage: ObjectStorage
    model_adapter: ModelAdapter
    settings: Settings
    ir_override: dict[str, Any] | None = None
    on_event: Callable[[RunEvent], None] | None = None
    on_status: Callable[[RunStatus], None] | None = None
    check_cancelled: Callable[[], bool] | None = None


@dataclass
class ExecutionOutput:
    final_status: RunStatus
    ir: dict[str, Any] | None
    evidence_items: list[EvidenceItem]
    tool_calls: list[ToolCallRecord]
    events: list[RunEvent]
    result: ResultEnvelope
    result_artifacts: list[ResultArtifactRecord]


class WorkflowOrchestrator:
    """Executes one complete MOSAIC reasoning run through the documented state machine."""

    def execute(self, ctx: ExecutionContext) -> ExecutionOutput:
        run = ctx.run
        budget = BudgetTracker(run.budget)
        events: list[RunEvent] = []
        tool_calls: list[ToolCallRecord] = []
        evidence_items: list[EvidenceItem] = []
        result_artifacts: list[ResultArtifactRecord] = []
        seq = 0

        def emit(event_type: str, payload: dict[str, Any]) -> RunEvent:
            nonlocal seq
            seq += 1
            ev = RunEvent(
                run_id=run.id,
                sequence=seq,
                type=event_type,
                trace_id=run.trace_id,
                payload=redact_secrets(payload),
            )
            events.append(ev)
            if ctx.on_event:
                ctx.on_event(ev)
            return ev

        def transition(target: RunStatus) -> None:
            run.status = assert_transition(run.status, target)
            if ctx.on_status:
                ctx.on_status(run.status)

        def abort_if_cancelled() -> bool:
            if ctx.check_cancelled and ctx.check_cancelled():
                run.cancel_requested = True
                transition(RunStatus.CANCELLED)
                emit("run.cancelled", {"reason": "Cancellation requested by user"})
                return True
            return False

        def record_tool(
            tool_name: str,
            input_summary: dict[str, Any],
            fn: Callable[[], dict[str, Any]],
        ) -> dict[str, Any]:
            spec = get_tool_spec(tool_name)
            budget.consume_tool_call()
            emit("tool.started", {"tool_name": tool_name, "version": spec.tool_version if spec else "0.1.0"})
            t0 = time.perf_counter()
            try:
                out = fn()
                dur = max(1, int((time.perf_counter() - t0) * 1000))
                tc = ToolCallRecord(
                    run_id=run.id,
                    tool_name=tool_name,
                    tool_version=spec.tool_version if spec else "0.1.0",
                    status="succeeded",
                    input_summary=redact_secrets(input_summary),
                    output_summary=redact_secrets({k: v for k, v in out.items() if not str(k).startswith("_")}),
                    duration_ms=dur,
                    deterministic=spec.deterministic if spec else True,
                )
                tool_calls.append(tc)
                emit("tool.completed", {"tool_name": tool_name, "status": "succeeded", "duration_ms": dur})
                return out
            except Exception as exc:
                dur = max(1, int((time.perf_counter() - t0) * 1000))
                tc = ToolCallRecord(
                    run_id=run.id,
                    tool_name=tool_name,
                    tool_version=spec.tool_version if spec else "0.1.0",
                    status="failed",
                    input_summary=redact_secrets(input_summary),
                    output_summary={"error": str(exc)},
                    error_code=getattr(exc, "code", type(exc).__name__),
                    duration_ms=dur,
                    deterministic=spec.deterministic if spec else True,
                )
                tool_calls.append(tc)
                emit("tool.completed", {"tool_name": tool_name, "status": "failed", "duration_ms": dur, "error": str(exc)})
                raise

        run.started_at = utc_now()
        emit(
            "run.started",
            {
                "problem_id": str(ctx.problem.id),
                "workflow": run.workflow.value,
                "workflow_version": run.workflow_version,
                "artifact_count": len(ctx.artifacts),
            },
        )

        ir: dict[str, Any] | None = ctx.ir_override
        solver_output: dict[str, Any] = {}
        checks: list[VerificationCheck] = []
        retrieved_evidence_dicts: list[dict[str, Any]] = []
        limitations: list[str] = []

        try:
            # 1. INGESTING
            transition(RunStatus.INGESTING)
            if abort_if_cancelled():
                return self._build_cancelled(run, ctx.problem, ir, evidence_items, tool_calls, events, result_artifacts, budget)

            def _do_extract() -> dict[str, Any]:
                extracted: list[EvidenceItem] = []
                for art, raw_bytes in ctx.artifacts:
                    extracted.extend(extract_artifact_evidence(art, raw_bytes))
                evidence_items.extend(extracted)
                return {"evidence_count": len(extracted)}

            record_tool(
                "extract_evidence",
                {"artifact_ids": [str(a.id) for a, _ in ctx.artifacts]},
                _do_extract,
            )
            emit("artifact.validated", {"artifact_count": len(ctx.artifacts), "evidence_extracted": len(evidence_items)})

            # 2. PERCEIVING
            transition(RunStatus.PERCEIVING)
            if abort_if_cancelled():
                return self._build_cancelled(run, ctx.problem, ir, evidence_items, tool_calls, events, result_artifacts, budget)

            allow_model = budget.budget.max_model_calls > 0
            perception = perceive_inputs(
                instruction=ctx.problem.instruction,
                artifacts=ctx.artifacts,
                existing_evidence=evidence_items,
                model_adapter=ctx.model_adapter,
                allow_model_call=allow_model,
            )
            if perception.model_calls_used > 0:
                budget.consume_model_call(perception.model_calls_used)
            evidence_items.extend(perception.new_evidence)
            emit(
                "perception.completed",
                {
                    "entities": len(perception.extracted_entities),
                    "relations": len(perception.extracted_relations),
                    "expressions": len(perception.extracted_expressions),
                    "new_evidence": len(perception.new_evidence),
                },
            )

            # 3. VALIDATING_IR
            transition(RunStatus.VALIDATING_IR)
            if ir is None:
                ir = record_tool(
                    "compile_mathematical_ir",
                    {"problem_id": str(ctx.problem.id)},
                    lambda: compile_mathematical_ir(
                        problem_id=ctx.problem.id,
                        instruction=ctx.problem.instruction,
                        requested_domain=ctx.problem.requested_domain,
                        artifacts=[a for a, _ in ctx.artifacts],
                        evidence_items=evidence_items,
                        perception=perception,
                    ),
                )
            else:
                schema_issues = validate_ir_against_schema(ir)
                if schema_issues:
                    ir["validation"] = {"status": "invalid", "issues": schema_issues}
                else:
                    ir["validation"] = {"status": "valid", "issues": []}

            emit("ir.created", {"domain": ir.get("domain"), "validation": ir.get("validation")})

            val_status = ir.get("validation", {}).get("status")
            if ir.get("domain") == "unknown":
                transition(RunStatus.UNSUPPORTED)
                limitations.append("Problem domain could not be mapped to a supported MVP mathematical or statistical solver.")
                return self._finalize(
                    run=run,
                    problem=ctx.problem,
                    final_status=RunStatus.UNSUPPORTED,
                    result_status=ResultStatus.UNSUPPORTED,
                    summary="Unsupported problem domain for MVP solvers.",
                    ir=ir,
                    evidence_items=evidence_items,
                    retrieved_evidence=retrieved_evidence_dicts,
                    solver_output={},
                    checks=[],
                    limitations=limitations,
                    tool_calls=tool_calls,
                    events=events,
                    result_artifacts=result_artifacts,
                    budget=budget,
                    storage=ctx.storage,
                    model_adapter=ctx.model_adapter,
                    emit=emit,
                )

            if val_status in ("needs_review", "invalid"):
                transition(RunStatus.NEEDS_INPUT)
                emit("run.needs_input", {"validation": ir.get("validation")})
                limitations.append("User review or additional constraints are needed before solving.")
                return self._finalize(
                    run=run,
                    problem=ctx.problem,
                    final_status=RunStatus.NEEDS_INPUT,
                    result_status=ResultStatus.INCONCLUSIVE,
                    summary="Ambiguous or incomplete Mathematical IR; user clarification requested.",
                    ir=ir,
                    evidence_items=evidence_items,
                    retrieved_evidence=retrieved_evidence_dicts,
                    solver_output={},
                    checks=[],
                    limitations=limitations,
                    tool_calls=tool_calls,
                    events=events,
                    result_artifacts=result_artifacts,
                    budget=budget,
                    storage=ctx.storage,
                    model_adapter=ctx.model_adapter,
                    emit=emit,
                )

            # 4. PLANNING
            transition(RunStatus.PLANNING)
            has_csv = any(a.media_type == "text/csv" for a, _ in ctx.artifacts)
            has_equations = bool(ir.get("expressions") or ir.get("constraints"))
            decisions = score_adaptive_actions(
                domain=ir["domain"],
                has_evidence=len(evidence_items) > 0,
                has_csv=has_csv,
                has_equations=has_equations,
            )

            # In baseline mode, always run retrieval step if evidence exists and fixed domain solver.
            # In adaptive mode, skip unnecessary retrieval if utility is low and no external PDF corpus exists.
            has_pdf = any(a.media_type == "application/pdf" for a, _ in ctx.artifacts)
            should_retrieve = (
                run.workflow == WorkflowMode.BASELINE and len(evidence_items) > 0
            ) or (
                run.workflow == WorkflowMode.ADAPTIVE and (has_pdf or not has_equations)
            )

            emit(
                "planning.completed",
                {
                    "workflow": run.workflow.value,
                    "should_retrieve": should_retrieve,
                    "adaptive_scores": [d.__dict__ for d in decisions] if run.workflow == WorkflowMode.ADAPTIVE else [],
                },
            )

            def _run_retrieval(top_k: int) -> None:
                nonlocal retrieved_evidence_dicts
                budget.consume_retrieval_iteration()
                bundle_box: list[Any] = []

                def _exec_retrieve() -> dict[str, Any]:
                    b = retrieve_evidence(
                        query=ctx.problem.instruction,
                        problem_ir=ir,
                        corpus=evidence_items,
                        model_adapter=ctx.model_adapter,
                        top_k=top_k,
                    )
                    bundle_box.append(b)
                    return {
                        "candidate_count": len(b.candidates),
                        "sufficient": b.sufficient,
                        "quarantined_count": b.quarantined_count,
                    }

                record_tool(
                    "retrieve_evidence",
                    {"query": ctx.problem.instruction[:200], "corpus_size": len(evidence_items), "top_k": top_k},
                    _exec_retrieve,
                )
                full_bundle = bundle_box[0]
                retrieved_evidence_dicts = [c.__dict__ for c in full_bundle.candidates]
                if full_bundle.quarantined_count > 0:
                    msg = f"Quarantined {full_bundle.quarantined_count} evidence segment(s) containing prompt-injection instructions."
                    if msg not in limitations:
                        limitations.append(msg)
                emit(
                    "retrieval.completed",
                    {
                        "candidate_count": len(full_bundle.candidates),
                        "sufficient": full_bundle.sufficient,
                        "quarantined_count": full_bundle.quarantined_count,
                        "methods": full_bundle.methods_used,
                    },
                )

            def _solve_with_timeout(target_solver: Any, target_ir: dict[str, Any]) -> dict[str, Any]:
                remaining = max(0.5, budget.budget.max_wall_time_seconds - budget.elapsed_seconds())
                with ThreadPoolExecutor(max_workers=1) as pool:
                    fut = pool.submit(target_solver.solve, target_ir, budget=run.budget.model_dump())
                    try:
                        return fut.result(timeout=remaining)
                    except FuturesTimeoutError as exc:
                        raise BudgetExhaustedError(
                            f"Solver wall-clock timeout exceeded ({budget.budget.max_wall_time_seconds}s)"
                        ) from exc

            # 5. RETRIEVING (initial pass)
            if should_retrieve and budget.budget.max_retrieval_iterations > 0:
                transition(RunStatus.RETRIEVING)
                _run_retrieval(top_k=5)

            # 6-7. EXECUTING -> VERIFYING with bounded REPLANNING loop
            while True:
                transition(RunStatus.EXECUTING)
                if abort_if_cancelled():
                    return self._build_cancelled(run, ctx.problem, ir, evidence_items, tool_calls, events, result_artifacts, budget)

                solver_ir = dict(ir)
                solver_ir["_instruction"] = ctx.problem.instruction
                for art, raw_bytes in ctx.artifacts:
                    if art.media_type == "text/csv":
                        solver_ir["_csv_bytes"] = raw_bytes
                        break

                solver = select_solver(solver_ir)
                if solver is None:
                    transition(RunStatus.UNSUPPORTED)
                    limitations.append(f"No solver registered for domain '{ir.get('domain')}'.")
                    return self._finalize(
                        run=run,
                        problem=ctx.problem,
                        final_status=RunStatus.UNSUPPORTED,
                        result_status=ResultStatus.UNSUPPORTED,
                        summary=f"Unsupported mathematical domain '{ir.get('domain')}'.",
                        ir=ir,
                        evidence_items=evidence_items,
                        retrieved_evidence=retrieved_evidence_dicts,
                        solver_output={},
                        checks=[],
                        limitations=limitations,
                        tool_calls=tool_calls,
                        events=events,
                        result_artifacts=result_artifacts,
                        budget=budget,
                        storage=ctx.storage,
                        model_adapter=ctx.model_adapter,
                        emit=emit,
                    )

                solver_issues = solver.validate_input(solver_ir)
                if solver_issues:
                    # If PDF-only scientific problem with equations extracted, try symbolic algebra on extracted equations
                    if ir.get("domain") == "scientific" and ir.get("expressions"):
                        solver_ir["domain"] = "algebra"
                        solver = select_solver(solver_ir)
                    else:
                        transition(RunStatus.UNSUPPORTED)
                        limitations.extend([iss["message"] for iss in solver_issues])
                        return self._finalize(
                            run=run,
                            problem=ctx.problem,
                            final_status=RunStatus.UNSUPPORTED,
                            result_status=ResultStatus.UNSUPPORTED,
                            summary="Input missing required structured mathematical elements for solver.",
                            ir=ir,
                            evidence_items=evidence_items,
                            retrieved_evidence=retrieved_evidence_dicts,
                            solver_output={},
                            checks=[],
                            limitations=limitations,
                            tool_calls=tool_calls,
                            events=events,
                            result_artifacts=result_artifacts,
                            budget=budget,
                            storage=ctx.storage,
                            model_adapter=ctx.model_adapter,
                            emit=emit,
                        )

                tool_name = (
                    "solve_constraints"
                    if solver.name == "geometry_constraint_solver"
                    else ("fit_regression" if solver.name == "sklearn_scipy_statistics_solver" else "solve_symbolic")
                )
                solver_output = record_tool(
                    tool_name,
                    {"domain": solver_ir["domain"], "solver": solver.name},
                    lambda: _solve_with_timeout(solver, solver_ir),
                )

                # Store plot / CSV artifacts produced by StatisticsSolver (keep latest attempt)
                result_artifacts.clear()
                produced_arts = solver_output.pop("_artifacts", {})
                if produced_arts.get("plot_png"):
                    key, sha, size = ctx.storage.put_bytes(
                        namespace="results",
                        owner_id=run.owner_id,
                        extension="png",
                        data=produced_arts["plot_png"],
                    )
                    result_artifacts.append(
                        ResultArtifactRecord(
                            run_id=run.id,
                            kind="plot",
                            filename="diagnostic_plot.png",
                            media_type="image/png",
                            storage_key=key,
                            sha256=sha,
                            size_bytes=size,
                        )
                    )
                if produced_arts.get("table_csv"):
                    key, sha, size = ctx.storage.put_bytes(
                        namespace="results",
                        owner_id=run.owner_id,
                        extension="csv",
                        data=produced_arts["table_csv"],
                    )
                    result_artifacts.append(
                        ResultArtifactRecord(
                            run_id=run.id,
                            kind="table_csv",
                            filename="test_predictions.csv",
                            media_type="text/csv",
                            storage_key=key,
                            sha256=sha,
                            size_bytes=size,
                        )
                    )

                # 7. VERIFYING
                transition(RunStatus.VERIFYING)
                checks = verify_solution(problem_ir=solver_ir, solver_output=solver_output)
                record_tool(
                    "verify_solution",
                    {"check_count": len(checks)},
                    lambda: {"checks": [c.model_dump(mode="json") for c in checks]},
                )
                emit(
                    "verification.completed",
                    {
                        "checks": [
                            {"type": c.check_type, "status": c.status.value, "method": c.method}
                            for c in checks
                        ]
                    },
                )

                has_failed = any(c.status == VerificationStatus.FAILED for c in checks)
                has_passed = any(c.status == VerificationStatus.PASSED for c in checks)
                has_inconclusive = any(c.status == VerificationStatus.INCONCLUSIVE for c in checks)

                can_replan = (
                    (has_failed or (not has_passed and has_inconclusive))
                    and solver_output.get("status") != "no_solution"
                    and len(evidence_items) > 0
                    and budget.usage.retries < budget.budget.max_retries
                    and budget.usage.retrieval_iterations < budget.budget.max_retrieval_iterations
                )
                if can_replan:
                    budget.consume_retry()
                    emit(
                        "run.replanning",
                        {"retry": budget.usage.retries, "reason": "verification_failed_or_inconclusive"},
                    )
                    transition(RunStatus.RETRIEVING)
                    _run_retrieval(top_k=8)
                    continue
                break

            if solver_output.get("status") == "no_solution":
                final_run_status = RunStatus.INCONCLUSIVE
                result_status = ResultStatus.INCONCLUSIVE
                summary = "No solution exists satisfying the extracted constraint system."
                limitations.append("Constraint/equation system appears inconsistent or over-constrained.")
            elif has_failed:
                final_run_status = RunStatus.INCONCLUSIVE
                result_status = ResultStatus.INCONCLUSIVE
                summary = "Solver produced a candidate output, but one or more independent verification checks failed."
                limitations.append("Verification check failure prevents reporting result as verified.")
            elif has_passed and not has_inconclusive:
                final_run_status = RunStatus.SUCCEEDED
                result_status = ResultStatus.SUCCEEDED
                summary = f"Solved via {solver_output.get('method', 'deterministic solver')} and verified by independent checks."
            elif has_passed and has_inconclusive:
                final_run_status = RunStatus.SUCCEEDED
                result_status = ResultStatus.PARTIALLY_VERIFIED
                summary = "Solved; some independent checks passed while others were inconclusive."
                limitations.append("One or more verification checks returned inconclusive.")
            else:
                final_run_status = RunStatus.INCONCLUSIVE
                result_status = ResultStatus.INCONCLUSIVE
                summary = "Computation completed, but independent checks could not confirm correctness."
                limitations.append("No verification check reached 'passed'.")

            if ctx.settings.model_provider == "mock":
                limitations.append("Perception ran with deterministic CPU-first mock/heuristic adapter (no external VLM API key).")

            transition(final_run_status)
            return self._finalize(
                run=run,
                problem=ctx.problem,
                final_status=final_run_status,
                result_status=result_status,
                summary=summary,
                ir=ir,
                evidence_items=evidence_items,
                retrieved_evidence=retrieved_evidence_dicts,
                solver_output=solver_output,
                checks=checks,
                limitations=limitations,
                tool_calls=tool_calls,
                events=events,
                result_artifacts=result_artifacts,
                budget=budget,
                storage=ctx.storage,
                model_adapter=ctx.model_adapter,
                emit=emit,
            )

        except BudgetExhaustedError as exc:
            if run.status not in (RunStatus.FAILED, RunStatus.CANCELLED):
                run.status = RunStatus.FAILED
            emit("run.failed", {"error_code": exc.code, "message": exc.message})
            return self._build_failed(run, ctx.problem, ir, evidence_items, tool_calls, events, result_artifacts, budget, exc.message)
        except MosaicError as exc:
            if run.status not in (RunStatus.FAILED, RunStatus.CANCELLED):
                run.status = RunStatus.FAILED
            emit("run.failed", {"error_code": exc.code, "message": exc.message})
            return self._build_failed(run, ctx.problem, ir, evidence_items, tool_calls, events, result_artifacts, budget, exc.message)
        except Exception as exc:
            if run.status not in (RunStatus.FAILED, RunStatus.CANCELLED):
                run.status = RunStatus.FAILED
            emit("run.failed", {"error_code": "INTERNAL_ERROR", "message": str(exc)})
            return self._build_failed(run, ctx.problem, ir, evidence_items, tool_calls, events, result_artifacts, budget, str(exc))

    def _finalize(
        self,
        *,
        run: Run,
        problem: Problem,
        final_status: RunStatus,
        result_status: ResultStatus,
        summary: str,
        ir: dict[str, Any] | None,
        evidence_items: list[EvidenceItem],
        retrieved_evidence: list[dict[str, Any]],
        solver_output: dict[str, Any],
        checks: list[VerificationCheck],
        limitations: list[str],
        tool_calls: list[ToolCallRecord],
        events: list[RunEvent],
        result_artifacts: list[ResultArtifactRecord],
        budget: BudgetTracker,
        storage: ObjectStorage,
        model_adapter: ModelAdapter,
        emit: Callable[[str, dict[str, Any]], RunEvent],
    ) -> ExecutionOutput:
        run.completed_at = utc_now()
        run.budget_usage = budget.usage

        outputs = solver_output.get("solutions", []) if solver_output else []
        if solver_output.get("derivation"):
            outputs = [*outputs, {"derivation": solver_output["derivation"], "method": solver_output.get("method")}]

        combined_evidence = retrieved_evidence or [
            {
                "evidence_id": str(ev.evidence_id),
                "artifact_id": str(ev.artifact_id),
                "kind": ev.kind.value,
                "origin": ev.origin.value,
                "location": ev.location.model_dump(exclude_none=True) if ev.location else None,
                "content": ev.content,
                "extractor": ev.extractor,
            }
            for ev in evidence_items
        ]

        reproducibility = {
            "reproducibility_level": "level_3_numerically_reproducible"
            if model_adapter.capabilities().get("deterministic")
            else "level_1_traceable",
            "core_version": CORE_VERSION,
            "workflow": run.workflow.value,
            "workflow_version": run.workflow_version,
            "model_provider": model_adapter.health().get("provider"),
            "model_id": model_adapter.health().get("model"),
            "seed": solver_output.get("seed", 42),
            "solver": solver_output.get("solver"),
            "solver_version": solver_output.get("solver_version"),
        }

        metrics = {
            "wall_time_seconds": budget.elapsed_seconds(),
            "tool_calls": budget.usage.tool_calls,
            "model_calls": budget.usage.model_calls,
            "retrieval_iterations": budget.usage.retrieval_iterations,
            "checks_passed": sum(1 for c in checks if c.status == VerificationStatus.PASSED),
            "checks_failed": sum(1 for c in checks if c.status == VerificationStatus.FAILED),
            "checks_inconclusive": sum(1 for c in checks if c.status == VerificationStatus.INCONCLUSIVE),
        }

        # Write downloadable Markdown & JSON reports
        report_md = self._render_markdown_report(
            run=run,
            problem=problem,
            summary=summary,
            outputs=outputs,
            checks=checks,
            limitations=limitations,
            reproducibility=reproducibility,
        ).encode("utf-8")
        r_key, r_sha, r_size = storage.put_bytes(
            namespace="results", owner_id=run.owner_id, extension="md", data=report_md
        )
        result_artifacts.append(
            ResultArtifactRecord(
                run_id=run.id,
                kind="report_markdown",
                filename=f"mosaic_report_{run.id}.md",
                media_type="text/markdown",
                storage_key=r_key,
                sha256=r_sha,
                size_bytes=r_size,
            )
        )

        result = ResultEnvelope(
            run_id=run.id,
            status=result_status,
            summary=summary,
            outputs=outputs,
            evidence=combined_evidence,
            verification=checks,
            limitations=limitations,
            metrics=metrics,
            trace_id=run.trace_id,
            ir=ir,
            artifacts=[
                {
                    "id": str(ra.id),
                    "kind": ra.kind,
                    "filename": ra.filename,
                    "media_type": ra.media_type,
                    "sha256": ra.sha256,
                    "size_bytes": ra.size_bytes,
                }
                for ra in result_artifacts
            ],
            reproducibility=reproducibility,
        )

        emit("run.completed", {"status": final_status.value, "result_status": result_status.value, **metrics})
        return ExecutionOutput(
            final_status=final_status,
            ir=ir,
            evidence_items=evidence_items,
            tool_calls=tool_calls,
            events=events,
            result=result,
            result_artifacts=result_artifacts,
        )

    def _build_cancelled(
        self,
        run: Run,
        problem: Problem,
        ir: dict[str, Any] | None,
        evidence_items: list[EvidenceItem],
        tool_calls: list[ToolCallRecord],
        events: list[RunEvent],
        result_artifacts: list[ResultArtifactRecord],
        budget: BudgetTracker,
    ) -> ExecutionOutput:
        run.completed_at = utc_now()
        run.budget_usage = budget.usage
        result = ResultEnvelope(
            run_id=run.id,
            status=ResultStatus.FAILED,
            summary="Run was cancelled before completion.",
            outputs=[],
            evidence=[],
            verification=[],
            limitations=["Run cancelled by user request."],
            metrics={"wall_time_seconds": budget.elapsed_seconds(), "tool_calls": budget.usage.tool_calls},
            trace_id=run.trace_id,
            ir=ir,
        )
        return ExecutionOutput(
            final_status=RunStatus.CANCELLED,
            ir=ir,
            evidence_items=evidence_items,
            tool_calls=tool_calls,
            events=events,
            result=result,
            result_artifacts=result_artifacts,
        )

    def _build_failed(
        self,
        run: Run,
        problem: Problem,
        ir: dict[str, Any] | None,
        evidence_items: list[EvidenceItem],
        tool_calls: list[ToolCallRecord],
        events: list[RunEvent],
        result_artifacts: list[ResultArtifactRecord],
        budget: BudgetTracker,
        error_message: str,
    ) -> ExecutionOutput:
        run.completed_at = utc_now()
        run.budget_usage = budget.usage
        result = ResultEnvelope(
            run_id=run.id,
            status=ResultStatus.FAILED,
            summary=f"Run failed: {error_message}",
            outputs=[],
            evidence=[],
            verification=[],
            limitations=[f"Execution failed ({error_message}); no partial output reported as verified."],
            metrics={"wall_time_seconds": budget.elapsed_seconds(), "tool_calls": budget.usage.tool_calls},
            trace_id=run.trace_id,
            ir=ir,
        )
        return ExecutionOutput(
            final_status=RunStatus.FAILED,
            ir=ir,
            evidence_items=evidence_items,
            tool_calls=tool_calls,
            events=events,
            result=result,
            result_artifacts=result_artifacts,
        )

    def _render_markdown_report(
        self,
        *,
        run: Run,
        problem: Problem,
        summary: str,
        outputs: list[dict[str, Any]],
        checks: list[VerificationCheck],
        limitations: list[str],
        reproducibility: dict[str, Any],
    ) -> str:
        lines = [
            f"# MOSAIC Verification Report — Run `{run.id}`",
            "",
            f"- **Trace ID:** `{run.trace_id}`",
            f"- **Workflow:** `{run.workflow.value}` (`{run.workflow_version}`)",
            f"- **Instruction:** {problem.instruction}",
            f"- **Summary:** {summary}",
            "",
            "## Outputs",
            "```json",
            json.dumps(outputs, indent=2, default=str),
            "```",
            "",
            "## Independent Verification Checks",
        ]
        if not checks:
            lines.append("- None executed.")
        for c in checks:
            lines.append(f"- **{c.check_type}** (`{c.status.value}`, method `{c.method}`): {c.explanation}")
        lines.extend(["", "## Limitations"])
        for lim in limitations or ["None recorded."]:
            lines.append(f"- {lim}")
        lines.extend(
            [
                "",
                "## Reproducibility Metadata",
                "```json",
                json.dumps(reproducibility, indent=2, default=str),
                "```",
            ]
        )
        return "\n".join(lines) + "\n"
