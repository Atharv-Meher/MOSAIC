"""Mathematical IR compiler and JSON Schema validator (contracts/mathematical-ir.schema.json)."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import UUID

import jsonschema

from mosaic_core.domain.models import (
    Artifact,
    DomainType,
    EvidenceItem,
    EvidenceKind,
    RequestedDomain,
)
from mosaic_core.perception.pipeline import PerceptionResult

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "contracts" / "mathematical-ir.schema.json"


@lru_cache
def load_mathematical_ir_schema() -> dict[str, Any]:
    with SCHEMA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def validate_ir_against_schema(ir_dict: dict[str, Any]) -> list[dict[str, str]]:
    """Validate an IR dictionary against contracts/mathematical-ir.schema.json."""
    schema = load_mathematical_ir_schema()
    validator = jsonschema.Draft202012Validator(schema)
    issues: list[dict[str, str]] = []
    for err in sorted(validator.iter_errors(ir_dict), key=lambda e: str(e.path)):
        path = ".".join(str(p) for p in err.path) or "$"
        issues.append({"code": "SCHEMA_VALIDATION_ERROR", "message": err.message, "path": path})
    return issues


def infer_domain(
    *,
    instruction: str,
    requested_domain: RequestedDomain,
    artifacts: list[Artifact],
    perception: PerceptionResult,
) -> DomainType:
    if requested_domain != RequestedDomain.AUTO:
        return DomainType(requested_domain.value)

    lowered = instruction.lower()
    has_csv = any(a.media_type == "text/csv" for a in artifacts)
    if has_csv or any(k in lowered for k in ("regression", "correlation", "mean", "std", "dataset", "csv", "fit model")):
        return DomainType.STATISTICS
    if any(k in lowered for k in ("derivative", "differentiate", "integral", "integrate", "d/dx")):
        return DomainType.CALCULUS
    if any(k in lowered for k in ("matrix", "determinant", "eigenvalue", "linear system")):
        return DomainType.LINEAR_ALGEBRA
    if any(k in lowered for k in ("minimize", "maximize", "optimize", "subject to")):
        return DomainType.OPTIMIZATION
    if (
        any(k in lowered for k in ("triangle", "circle", "angle", "perpendicular", "parallel", "collinear", "geometry"))
        or any(e.get("type") in ("point", "circle", "polygon") for e in perception.extracted_entities)
    ):
        return DomainType.GEOMETRY
    if perception.extracted_expressions or any(k in lowered for k in ("solve", "equation", "simplify", "factor", "roots")):
        return DomainType.ALGEBRA
    if any(a.media_type == "application/pdf" for a in artifacts):
        return DomainType.SCIENTIFIC
    return DomainType.UNKNOWN


def _build_geometry_constraints(
    entities: list[dict[str, Any]],
    relations: list[dict[str, Any]],
    instruction: str,
) -> list[dict[str, Any]]:
    constraints: list[dict[str, Any]] = []
    idx = 1

    # Equal-length relations: length_AB == length_AC
    for rel in relations:
        if rel.get("type") == "equals" and len(rel.get("subjects", [])) == 2:
            s1, s2 = rel["subjects"][0], rel["subjects"][1]
            if s1.startswith("length_") and s2.startswith("length_") and len(s1) == 9 and len(s2) == 9:
                a, b = s1[-2], s1[-1]
                c, d = s2[-2], s2[-1]
                expr = f"(x_{a}-x_{b})^2+(y_{a}-y_{b})^2-(x_{c}-x_{d})^2-(y_{c}-y_{d})^2"
                constraints.append(
                    {
                        "id": f"c-{idx}",
                        "expression": expr,
                        "sense": "eq",
                        "tolerance": 1e-8,
                        "provenance": {"origin": "explicit", "note": rel.get("note", "Equal segment length")},
                    }
                )
                idx += 1
        elif rel.get("type") == "perpendicular" and len(rel.get("subjects", [])) == 2:
            s1, s2 = rel["subjects"][0], rel["subjects"][1]
            if len(s1) == 2 and len(s2) == 2:
                a, b = s1[0], s1[1]
                c, d = s2[0], s2[1]
                expr = f"(x_{b}-x_{a})*(x_{d}-x_{c})+(y_{b}-y_{a})*(y_{d}-y_{c})"
                constraints.append(
                    {
                        "id": f"c-{idx}",
                        "expression": expr,
                        "sense": "eq",
                        "tolerance": 1e-8,
                        "provenance": {"origin": "explicit", "note": rel.get("note", "Perpendicular segments")},
                    }
                )
                idx += 1
        elif rel.get("type") == "parallel" and len(rel.get("subjects", [])) == 2:
            s1, s2 = rel["subjects"][0], rel["subjects"][1]
            if len(s1) == 2 and len(s2) == 2:
                a, b = s1[0], s1[1]
                c, d = s2[0], s2[1]
                expr = f"(x_{b}-x_{a})*(y_{d}-y_{c})-(y_{b}-y_{a})*(x_{d}-x_{c})"
                constraints.append(
                    {
                        "id": f"c-{idx}",
                        "expression": expr,
                        "sense": "eq",
                        "tolerance": 1e-8,
                        "provenance": {"origin": "explicit", "note": rel.get("note", "Parallel segments")},
                    }
                )
                idx += 1

    # Segment length equal to number in instruction: e.g. AB = 5
    for seg, val in re.findall(r"\b([A-Z]{2})\s*=\s*(\d+(?:\.\d+)?)\b", instruction):
        a, b = seg[0], seg[1]
        expr = f"(x_{a}-x_{b})^2+(y_{a}-y_{b})^2-({val})^2"
        constraints.append(
            {
                "id": f"c-{idx}",
                "expression": expr,
                "sense": "eq",
                "tolerance": 1e-8,
                "provenance": {"origin": "explicit", "note": f"Segment {seg} length = {val}"},
            }
        )
        idx += 1

    return constraints


def compile_mathematical_ir(
    *,
    problem_id: UUID,
    instruction: str,
    requested_domain: RequestedDomain,
    artifacts: list[Artifact],
    evidence_items: list[EvidenceItem],
    perception: PerceptionResult,
) -> dict[str, Any]:
    domain = infer_domain(
        instruction=instruction,
        requested_domain=requested_domain,
        artifacts=artifacts,
        perception=perception,
    )

    variables: list[dict[str, Any]] = []
    seen_var_ids: set[str] = set()
    for v in perception.extracted_variables:
        vid = v["id"]
        if vid in seen_var_ids:
            continue
        seen_var_ids.add(vid)
        variables.append(
            {
                "id": vid,
                "symbol": v["symbol"],
                "kind": v.get("kind", "real"),
                "unit": v.get("unit"),
                "domain": "real",
                "value": v.get("value"),
                "provenance": {"origin": "explicit" if v.get("value") is not None else "inferred", "confidence": 0.96},
            }
        )

    # Extract symbolic variables from expressions if algebra/calculus
    expressions: list[dict[str, Any]] = []
    for idx, exp in enumerate(perception.extracted_expressions, start=1):
        prov: dict[str, Any] = {"origin": "perceived" if exp.get("evidence_id") else "explicit"}
        if exp.get("evidence_id"):
            prov["evidence_id"] = exp["evidence_id"]
        if exp.get("confidence") is not None:
            prov["confidence"] = float(exp["confidence"])
        expressions.append(
            {
                "id": f"expr-{idx}",
                "latex": exp["latex"],
                "normalized": exp.get("normalized"),
                "ast": None,
                "expression_type": exp.get("expression_type", "equation"),
                "provenance": prov,
            }
        )
        # Discover single-letter variable symbols (e.g. x, y, z, t)
        for sym in re.findall(r"\b([a-zA-Z])\b", exp.get("normalized") or exp["latex"]):
            if sym not in seen_var_ids and sym not in ("e", "i"):
                seen_var_ids.add(sym)
                variables.append(
                    {
                        "id": sym,
                        "symbol": sym,
                        "kind": "real",
                        "unit": None,
                        "domain": "real",
                        "value": None,
                        "provenance": {"origin": "inferred", "confidence": 0.95},
                    }
                )

    # Add CSV column entities if any
    entities: list[dict[str, Any]] = []
    for e in perception.extracted_entities:
        prov = {"origin": "perceived" if e.get("evidence_id") else "explicit"}
        if e.get("evidence_id"):
            prov["evidence_id"] = e["evidence_id"]
        if e.get("confidence") is not None:
            prov["confidence"] = float(e["confidence"])
        entities.append(
            {
                "id": e["id"],
                "type": e["type"],
                "label": e["label"],
                "attributes": e.get("attributes", {}),
                "geometry": e.get("geometry"),
                "provenance": prov,
            }
        )

    for ev in evidence_items:
        if ev.kind == EvidenceKind.TABLE_CELL and isinstance(ev.content, dict):
            for col in ev.content.get("columns", []):
                col_name = str(col["name"])
                entities.append(
                    {
                        "id": f"col_{col_name}",
                        "type": "column",
                        "label": col_name,
                        "attributes": col,
                        "geometry": None,
                        "provenance": {"origin": "perceived", "evidence_id": str(ev.evidence_id), "confidence": 1.0},
                    }
                )

    relations: list[dict[str, Any]] = []
    for idx, rel in enumerate(perception.extracted_relations, start=1):
        relations.append(
            {
                "id": f"rel-{idx}",
                "type": rel["type"],
                "subjects": rel["subjects"],
                "object": rel.get("object"),
                "provenance": {
                    "origin": "explicit",
                    "confidence": float(rel.get("confidence", 0.95)),
                    "note": rel.get("note", ""),
                },
            }
        )

    constraints = _build_geometry_constraints(entities, relations, instruction)

    # Determine unknowns
    unknowns: list[str] = []
    for m in re.findall(r"angle[_\s]*([A-Z]{3})", instruction, re.IGNORECASE):
        unknowns.append(f"angle_{m.upper()}")
    for m in re.findall(r"(?:length|distance)[_\s]*([A-Z]{2})", instruction, re.IGNORECASE):
        unknowns.append(f"length_{m.upper()}")
    for m in re.findall(r"\bsolve\s+for\s+([A-Za-z0-9_,\s]+?)(?::|$|\.)", instruction, re.IGNORECASE):
        for var_tok in re.split(r"(?:,|\band\b|\s+)", m):
            v = var_tok.strip()
            if v and v.lower() not in ("and", "or"):
                unknowns.append(v)
    if not unknowns:
        if domain == DomainType.ALGEBRA and variables:
            unknowns = [v["symbol"] for v in variables if v["value"] is None][:3]
        elif domain == DomainType.STATISTICS:
            unknowns = ["model_parameters", "summary_statistics"]
        elif domain == DomainType.CALCULUS:
            unknowns = ["calculus_result"]

    assumptions: list[dict[str, Any]] = []
    if domain == DomainType.GEOMETRY:
        assumptions.append(
            {
                "statement": "2D Euclidean plane geometry with Cartesian coordinates.",
                "provenance": {"origin": "inferred", "confidence": 0.95},
                "confirmed_by_user": False,
            }
        )

    evidence_refs = [str(ev.evidence_id) for ev in evidence_items]

    issues: list[dict[str, str]] = []
    status = "valid"
    if domain == DomainType.UNKNOWN:
        status = "needs_review"
        issues.append(
            {
                "code": "UNKNOWN_DOMAIN",
                "message": "Could not classify problem into a supported MVP mathematical or statistical domain.",
            }
        )
    elif domain == DomainType.GEOMETRY and not constraints and not any(
        e.get("geometry", {}).get("coordinate_frame") == "cartesian_2d" for e in entities
    ):
        # If image-only geometry with no explicit relations or coordinates, flag needs_review
        if not expressions:
            status = "needs_review"
            issues.append(
                {
                    "code": "MISSING_RELATIONS",
                    "message": "Geometry diagram requires explicit coordinates or geometric relations to solve uniquely.",
                }
            )

    ir_dict: dict[str, Any] = {
        "schema_version": "1.0",
        "problem_id": str(problem_id),
        "domain": domain.value,
        "variables": variables,
        "expressions": expressions,
        "entities": entities,
        "relations": relations,
        "constraints": constraints,
        "assumptions": assumptions,
        "unknowns": unknowns,
        "evidence_refs": evidence_refs,
        "validation": {
            "status": status,
            "issues": issues,
        },
    }

    schema_issues = validate_ir_against_schema(ir_dict)
    if schema_issues:
        ir_dict["validation"]["status"] = "invalid"
        ir_dict["validation"]["issues"].extend(schema_issues)

    return ir_dict
