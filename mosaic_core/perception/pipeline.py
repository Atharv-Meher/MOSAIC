"""Multimodal perception adapters: extract structured visual/textual observations with provenance."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import cv2
import numpy as np
from PIL import Image

from mosaic_core.domain.models import (
    Artifact,
    EvidenceItem,
    EvidenceKind,
    EvidenceLocation,
    EvidenceOrigin,
)
from mosaic_core.models.adapter import ModelAdapter


@dataclass
class PerceptionResult:
    extracted_entities: list[dict[str, Any]] = field(default_factory=list)
    extracted_relations: list[dict[str, Any]] = field(default_factory=list)
    extracted_expressions: list[dict[str, Any]] = field(default_factory=list)
    extracted_variables: list[dict[str, Any]] = field(default_factory=list)
    new_evidence: list[EvidenceItem] = field(default_factory=list)
    model_calls_used: int = 0
    notes: list[str] = field(default_factory=list)


def _detect_geometric_primitives_cv(image_bytes: bytes) -> dict[str, Any]:
    """Deterministic OpenCV geometric feature detector for diagrams (CPU-first)."""
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return {"vertices": [], "circles": [], "line_segments": 0}

    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    vertices: list[tuple[float, float]] = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 150:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.03 * peri, True)
        if 3 <= len(approx) <= 8:
            for pt in approx:
                px, py = float(pt[0][0]) / max(w, 1), float(pt[0][1]) / max(h, 1)
                # Deduplicate close points
                if not any(abs(px - vx) < 0.03 and abs(py - vy) < 0.03 for vx, vy in vertices):
                    vertices.append((round(px, 4), round(py, 4)))

    circles_found: list[dict[str, float]] = []
    circles = cv2.HoughCircles(
        blurred,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=max(20, min(h, w) // 8),
        param1=80,
        param2=35,
        minRadius=max(10, min(h, w) // 16),
        maxRadius=max(h, w) // 2,
    )
    if circles is not None:
        for c in np.round(circles[0, :]).astype(float)[:3]:
            circles_found.append(
                {
                    "cx": round(c[0] / max(w, 1), 4),
                    "cy": round(c[1] / max(h, 1), 4),
                    "r": round(c[2] / max(max(w, h), 1), 4),
                }
            )

    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=40, minLineLength=25, maxLineGap=10)
    return {
        "vertices": vertices[:12],
        "circles": circles_found,
        "line_segments": 0 if lines is None else int(len(lines)),
        "width": w,
        "height": h,
    }


def _parse_instruction_math(instruction: str) -> dict[str, Any]:
    """Extract explicit equations, point coordinates, geometry relations, and unknowns from text."""
    entities: list[dict[str, Any]] = []
    relations: list[dict[str, Any]] = []
    expressions: list[dict[str, Any]] = []
    variables: list[dict[str, Any]] = []
    unknowns: list[str] = []

    # Point definitions like A=(0,0), B=(3,0), C=(0,4) or A(0, 0)
    point_matches = re.findall(
        r"\b([A-Z])\s*=?\s*\(\s*([-+]?\d+(?:\.\d+)?)\s*,\s*([-+]?\d+(?:\.\d+)?)\s*\)",
        instruction,
    )
    seen_points: set[str] = set()
    for label, x_val, y_val in point_matches:
        seen_points.add(label)
        entities.append(
            {
                "id": label,
                "type": "point",
                "label": label,
                "geometry": {"coordinate_frame": "cartesian_2d", "x": float(x_val), "y": float(y_val)},
                "confidence": 0.99,
            }
        )
        variables.extend(
            [
                {"id": f"x_{label}", "symbol": f"x_{label}", "kind": "real", "value": float(x_val)},
                {"id": f"y_{label}", "symbol": f"y_{label}", "kind": "real", "value": float(y_val)},
            ]
        )

    # Point references without explicit coordinates (e.g., triangle ABC, points A, B, C)
    tri_match = re.search(r"\btriangle\s+([A-Z])([A-Z])([A-Z])\b", instruction, re.IGNORECASE)
    if tri_match:
        for lbl in tri_match.groups():
            u = lbl.upper()
            if u not in seen_points:
                seen_points.add(u)
                entities.append(
                    {
                        "id": u,
                        "type": "point",
                        "label": u,
                        "geometry": {"coordinate_frame": "normalized_image", "x": f"x_{u}", "y": f"y_{u}"},
                        "confidence": 0.92,
                    }
                )
                variables.extend(
                    [
                        {"id": f"x_{u}", "symbol": f"x_{u}", "kind": "real", "value": None},
                        {"id": f"y_{u}", "symbol": f"y_{u}", "kind": "real", "value": None},
                    ]
                )

    # Geometric relations: AB = AC, AB perpendicular BC, AB || CD, collinear(A,B,C)
    for seg1, seg2 in re.findall(r"\b([A-Z]{2})\s*=\s*([A-Z]{2})\b", instruction):
        relations.append(
            {
                "type": "equals",
                "subjects": [f"length_{seg1}", f"length_{seg2}"],
                "confidence": 0.98,
                "note": f"Explicit equal lengths {seg1} = {seg2}",
            }
        )
    for seg1, seg2 in re.findall(
        r"\b([A-Z]{2})\s*(?:perpendicular(?:\s+to)?|⊥)\s*([A-Z]{2})\b", instruction, re.IGNORECASE
    ):
        relations.append(
            {
                "type": "perpendicular",
                "subjects": [seg1.upper(), seg2.upper()],
                "confidence": 0.98,
                "note": f"Explicit perpendicularity {seg1} _|_ {seg2}",
            }
        )
    for seg1, seg2 in re.findall(
        r"\b([A-Z]{2})\s*(?:parallel(?:\s+to)?|\|\|)\s*([A-Z]{2})\b", instruction, re.IGNORECASE
    ):
        relations.append(
            {
                "type": "parallel",
                "subjects": [seg1.upper(), seg2.upper()],
                "confidence": 0.98,
                "note": f"Explicit parallelism {seg1} || {seg2}",
            }
        )

    # Explicit algebraic equations like 2*x + 3 = 11, x^2 - 5*x + 6 = 0
    # Split on commas and semicolons first so systems of equations parse cleanly
    for clause in re.split(r"[,;\n]+", instruction):
        eq_candidates = re.findall(
            r"(?<![A-Z])([A-Za-z0-9_+\-*/^().\s]+=[A-Za-z0-9_+\-*/^().\s]+)",
            clause,
        )
        for raw_eq in eq_candidates:
            cleaned = raw_eq.strip().rstrip(".")
            if re.match(r"^[A-Z]\s*=\s*\(", cleaned) or re.match(r"^[A-Z]{2}\s*=\s*[A-Z]{2}$", cleaned):
                continue
            if ":" in cleaned:
                cleaned = cleaned.split(":")[-1].strip()
            for prefix in ("solve ", "equation ", "given ", "where ", "find "):
                if cleaned.lower().startswith(prefix):
                    cleaned = cleaned[len(prefix) :].strip()
            if re.search(r"[a-z]{3,}\s+[a-z0-9_+\-*/^().]+\s*=", cleaned, re.IGNORECASE):
                m = re.search(r"([A-Za-z0-9_+\-*/^().\s]{1,40}=\s*[A-Za-z0-9_+\-*/^().\s]{1,40})$", cleaned)
                if m:
                    cleaned = m.group(1).strip()
            if "=" in cleaned and len(cleaned) <= 100:
                expressions.append(
                    {
                        "latex": cleaned,
                        "normalized": cleaned.replace("^", "**"),
                        "expression_type": "equation",
                        "confidence": 0.97,
                    }
                )

    # Calculus expressions without '=' (e.g. "derivative of x^3 + 2*x", "integral of 3*x^2 + 4*x")
    if not expressions:
        calc_match = re.search(
            r"(?:derivative|differentiate|integral|integrate)\s+(?:of\s+)?([A-Za-z0-9_+\-*/^().\s]+?)(?:\s+with\s+respect|\s*$)",
            instruction,
            re.IGNORECASE,
        )
        if calc_match:
            c_expr = calc_match.group(1).strip().rstrip(".")
            if c_expr and len(c_expr) <= 120:
                is_int = "integrat" in instruction.lower() or "integral" in instruction.lower()
                expressions.append(
                    {
                        "latex": c_expr,
                        "normalized": c_expr.replace("^", "**"),
                        "expression_type": "integral" if is_int else "derivative",
                        "confidence": 0.95,
                    }
                )

    # Angle / length / variable unknowns
    for m in re.findall(r"angle[_\s]*([A-Z]{3})", instruction, re.IGNORECASE):
        unknowns.append(f"angle_{m.upper()}")
    for m in re.findall(r"(?:length|distance)[_\s]*([A-Z]{2})", instruction, re.IGNORECASE):
        unknowns.append(f"length_{m.upper()}")
    for m in re.findall(r"\bsolve\s+for\s+([A-Za-z_][A-Za-z0-9_]*)", instruction, re.IGNORECASE):
        unknowns.append(m)

    return {
        "entities": entities,
        "relations": relations,
        "expressions": expressions,
        "variables": variables,
        "unknowns": list(dict.fromkeys(unknowns)),
    }


def _merge_vlm_content(
    content: dict[str, Any],
    *,
    artifact_id: UUID,
    provider: str,
    result: PerceptionResult,
) -> None:
    """Validate and merge structured VLM perception output into PerceptionResult."""
    existing_ids = {e["id"]: e for e in result.extracted_entities}
    for ent in content.get("entities", []) if isinstance(content.get("entities"), list) else []:
        if not isinstance(ent, dict) or not isinstance(ent.get("id"), str) or not isinstance(ent.get("type"), str):
            continue
        eid = ent["id"].strip()
        if not eid:
            continue
        ev = EvidenceItem(
            artifact_id=artifact_id,
            kind=EvidenceKind.IMAGE_REGION,
            origin=EvidenceOrigin.INFERRED,
            content=ent,
            confidence=float(ent["confidence"]) if isinstance(ent.get("confidence"), (int, float)) else 0.75,
            extractor=provider,
        )
        result.new_evidence.append(ev)
        merged = {
            "id": eid,
            "type": ent["type"],
            "label": str(ent.get("label") or eid),
            "attributes": ent.get("attributes") if isinstance(ent.get("attributes"), dict) else {},
            "geometry": ent.get("geometry") if isinstance(ent.get("geometry"), dict) else None,
            "evidence_id": str(ev.evidence_id),
            "confidence": ev.confidence,
        }
        if eid in existing_ids:
            # Prefer explicit/VLM cartesian geometry over anonymous normalized contour defaults
            if merged["geometry"]:
                existing_ids[eid].update(merged)
        else:
            existing_ids[eid] = merged
            result.extracted_entities.append(merged)

    for rel in content.get("relations", []) if isinstance(content.get("relations"), list) else []:
        if isinstance(rel, dict) and isinstance(rel.get("type"), str) and isinstance(rel.get("subjects"), list) and len(rel["subjects"]) >= 2:
            result.extracted_relations.append(
                {
                    "type": rel["type"],
                    "subjects": [str(s) for s in rel["subjects"]],
                    "object": rel.get("object"),
                    "confidence": float(rel["confidence"]) if isinstance(rel.get("confidence"), (int, float)) else 0.75,
                    "note": str(rel.get("note") or f"Extracted by {provider}"),
                }
            )

    seen_latex = {e.get("latex") for e in result.extracted_expressions}
    for exp in content.get("expressions", []) if isinstance(content.get("expressions"), list) else []:
        if isinstance(exp, dict) and isinstance(exp.get("latex"), str) and exp["latex"].strip() not in seen_latex:
            latex = exp["latex"].strip()
            seen_latex.add(latex)
            result.extracted_expressions.append(
                {
                    "latex": latex,
                    "normalized": str(exp.get("normalized") or latex.replace("^", "**")),
                    "expression_type": str(exp.get("expression_type") or "equation"),
                    "confidence": float(exp["confidence"]) if isinstance(exp.get("confidence"), (int, float)) else 0.75,
                }
            )

    seen_vars = {v["id"] for v in result.extracted_variables}
    for var in content.get("variables", []) if isinstance(content.get("variables"), list) else []:
        if isinstance(var, dict) and isinstance(var.get("symbol"), str):
            vid = str(var.get("id") or var["symbol"])
            if vid not in seen_vars:
                seen_vars.add(vid)
                result.extracted_variables.append(
                    {
                        "id": vid,
                        "symbol": var["symbol"],
                        "kind": str(var.get("kind") or "real"),
                        "value": var.get("value"),
                    }
                )


def perceive_inputs(
    *,
    instruction: str,
    artifacts: list[tuple[Artifact, bytes]],
    existing_evidence: list[EvidenceItem],
    model_adapter: ModelAdapter,
    allow_model_call: bool = True,
) -> PerceptionResult:
    """Run multimodal perception over instruction + uploaded artifacts."""
    result = PerceptionResult()
    parsed = _parse_instruction_math(instruction)
    result.extracted_entities.extend(parsed["entities"])
    result.extracted_relations.extend(parsed["relations"])
    result.extracted_expressions.extend(parsed["expressions"])
    result.extracted_variables.extend(parsed["variables"])
    result.notes.append(f"Instruction unknowns detected: {parsed['unknowns']}" if parsed["unknowns"] else "No explicit unknowns in instruction text")

    for artifact, data in artifacts:
        if artifact.media_type.startswith("image/"):
            cv_features = _detect_geometric_primitives_cv(data)
            vertices = cv_features.get("vertices", [])
            circles = cv_features.get("circles", [])
            labels_available = [e["id"] for e in result.extracted_entities if e["type"] == "point"]

            # Create image-region evidence items for detected vertices
            for idx, (vx, vy) in enumerate(vertices):
                label = labels_available[idx] if idx < len(labels_available) else f"P{idx + 1}"
                ev = EvidenceItem(
                    artifact_id=artifact.id,
                    kind=EvidenceKind.IMAGE_REGION,
                    origin=EvidenceOrigin.EXTRACTED,
                    location=EvidenceLocation(
                        bbox=[max(0.0, vx - 0.03), max(0.0, vy - 0.03), min(1.0, vx + 0.03), min(1.0, vy + 0.03)],
                    ),
                    content={"detected_label": label, "x_norm": vx, "y_norm": vy, "coordinate_frame": "normalized_image"},
                    confidence=0.82 if idx < len(labels_available) else 0.72,
                    extractor="opencv-contour-vertex-detector",
                    extractor_version=cv2.__version__,
                )
                result.new_evidence.append(ev)
                if not any(e["id"] == label for e in result.extracted_entities):
                    result.extracted_entities.append(
                        {
                            "id": label,
                            "type": "point",
                            "label": label,
                            "geometry": {"coordinate_frame": "normalized_image", "x": vx, "y": vy},
                            "evidence_id": str(ev.evidence_id),
                            "confidence": ev.confidence,
                        }
                    )

            for c_idx, c in enumerate(circles):
                ev = EvidenceItem(
                    artifact_id=artifact.id,
                    kind=EvidenceKind.IMAGE_REGION,
                    origin=EvidenceOrigin.EXTRACTED,
                    location=EvidenceLocation(
                        bbox=[
                            max(0.0, c["cx"] - c["r"]),
                            max(0.0, c["cy"] - c["r"]),
                            min(1.0, c["cx"] + c["r"]),
                            min(1.0, c["cy"] + c["r"]),
                        ]
                    ),
                    content={"circle_index": c_idx + 1, **c},
                    confidence=0.80,
                    extractor="opencv-hough-circle",
                    extractor_version=cv2.__version__,
                )
                result.new_evidence.append(ev)
                result.extracted_entities.append(
                    {
                        "id": f"Circle_{c_idx + 1}",
                        "type": "circle",
                        "label": f"Circle {c_idx + 1}",
                        "geometry": {"coordinate_frame": "normalized_image", **c},
                        "evidence_id": str(ev.evidence_id),
                        "confidence": 0.80,
                    }
                )

            if allow_model_call and model_adapter.capabilities().get("vision"):
                vlm_schema = {
                    "type": "object",
                    "properties": {
                        "entities": {"type": "array"},
                        "relations": {"type": "array"},
                        "expressions": {"type": "array"},
                        "variables": {"type": "array"},
                    },
                }
                resp = model_adapter.generate_structured(
                    prompt=(
                        "Extract mathematical diagram entities (id, type, label, geometry), "
                        "relations (type, subjects, object), expressions (latex, expression_type), "
                        f"and variables (id, symbol, value) as JSON for: {instruction}"
                    ),
                    schema=vlm_schema,
                    image_bytes=data,
                    image_media_type=artifact.media_type,
                )
                result.model_calls_used += 1
                if resp.error:
                    result.notes.append(f"VLM adapter warning: {resp.error}")
                elif isinstance(resp.content, dict):
                    _merge_vlm_content(
                        resp.content,
                        artifact_id=artifact.id,
                        provider=f"{resp.provider}:{resp.model_id}",
                        result=result,
                    )

    # Also inspect PDF equation evidence items
    for ev in existing_evidence:
        if ev.kind == EvidenceKind.EQUATION and isinstance(ev.content, str):
            result.extracted_expressions.append(
                {
                    "latex": ev.content,
                    "normalized": ev.content.replace("^", "**"),
                    "expression_type": "equation",
                    "evidence_id": str(ev.evidence_id),
                    "confidence": ev.confidence or 0.85,
                }
            )

    return result
