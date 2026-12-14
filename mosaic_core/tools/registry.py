"""Typed Tool Registry (06-agent-runtime.md section 3)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ToolSpec:
    tool_name: str
    tool_version: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    required_permissions: tuple[str, ...]
    cost_class: str  # low, medium, high
    estimated_latency_ms: int
    timeout_seconds: int
    idempotent: bool
    deterministic: bool
    verifiable: bool


TOOL_REGISTRY: dict[str, ToolSpec] = {
    "extract_evidence": ToolSpec(
        tool_name="extract_evidence",
        tool_version="0.1.0",
        description="Extract structured text, equations, tables, and visual regions from validated artifacts.",
        input_schema={"type": "object", "required": ["artifact_ids"]},
        output_schema={"type": "object", "required": ["evidence_count"]},
        required_permissions=("artifact:read",),
        cost_class="low",
        estimated_latency_ms=40,
        timeout_seconds=30,
        idempotent=True,
        deterministic=True,
        verifiable=False,
    ),
    "compile_mathematical_ir": ToolSpec(
        tool_name="compile_mathematical_ir",
        tool_version="1.0.0",
        description="Compile perception observations and instructions into schema-validated Mathematical IR.",
        input_schema={"type": "object", "required": ["problem_id", "instruction"]},
        output_schema={"type": "object", "required": ["schema_version", "validation"]},
        required_permissions=("problem:read",),
        cost_class="low",
        estimated_latency_ms=15,
        timeout_seconds=10,
        idempotent=True,
        deterministic=True,
        verifiable=True,
    ),
    "retrieve_evidence": ToolSpec(
        tool_name="retrieve_evidence",
        tool_version="0.1.0",
        description="Run RetrievalOS sparse+dense+formula RRF retrieval over workspace evidence.",
        input_schema={"type": "object", "required": ["query"]},
        output_schema={"type": "object", "required": ["candidates", "sufficient"]},
        required_permissions=("evidence:read",),
        cost_class="low",
        estimated_latency_ms=25,
        timeout_seconds=15,
        idempotent=True,
        deterministic=True,
        verifiable=False,
    ),
    "solve_symbolic": ToolSpec(
        tool_name="solve_symbolic",
        tool_version="0.1.0",
        description="Execute allow-listed SymPy algebraic/calculus operations.",
        input_schema={"type": "object", "required": ["ir"]},
        output_schema={"type": "object", "required": ["status", "solutions"]},
        required_permissions=("compute:sandbox",),
        cost_class="low",
        estimated_latency_ms=30,
        timeout_seconds=30,
        idempotent=True,
        deterministic=True,
        verifiable=True,
    ),
    "solve_constraints": ToolSpec(
        tool_name="solve_constraints",
        tool_version="0.1.0",
        description="Solve 2D Euclidean geometric constraints symbolically or with bounded least-squares.",
        input_schema={"type": "object", "required": ["ir"]},
        output_schema={"type": "object", "required": ["status", "solutions"]},
        required_permissions=("compute:sandbox",),
        cost_class="medium",
        estimated_latency_ms=45,
        timeout_seconds=30,
        idempotent=True,
        deterministic=True,
        verifiable=True,
    ),
    "fit_regression": ToolSpec(
        tool_name="fit_regression",
        tool_version="0.1.0",
        description="Run CSV schema validation, descriptive statistics, 80/20 split, OLS regression, and plots.",
        input_schema={"type": "object", "required": ["ir", "csv_artifact_id"]},
        output_schema={"type": "object", "required": ["status", "solutions"]},
        required_permissions=("compute:sandbox",),
        cost_class="medium",
        estimated_latency_ms=120,
        timeout_seconds=60,
        idempotent=True,
        deterministic=True,
        verifiable=True,
    ),
    "verify_solution": ToolSpec(
        tool_name="verify_solution",
        tool_version="0.1.0",
        description="Run independent substitution, residual, symbolic, numerical, and statistical checks.",
        input_schema={"type": "object", "required": ["ir", "solver_output"]},
        output_schema={"type": "object", "required": ["checks"]},
        required_permissions=("compute:sandbox",),
        cost_class="low",
        estimated_latency_ms=25,
        timeout_seconds=20,
        idempotent=True,
        deterministic=True,
        verifiable=True,
    ),
}


def get_tool_spec(tool_name: str) -> ToolSpec | None:
    return TOOL_REGISTRY.get(tool_name)
