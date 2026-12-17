"""Contract tests verifying JSON Schemas, sample fixtures, and OpenAPI parity."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import yaml

from mosaic_core.config import Settings
from mosaic_core.domain.models import EvidenceItem, EvidenceKind, EvidenceOrigin, RunEvent
from mosaic_core.ir.compiler import validate_ir_against_schema
from services.api.app import create_app

ROOT = Path(__file__).resolve().parents[2]


def test_example_geometry_ir_validates_against_schema() -> None:
    ir_data = json.loads((ROOT / "examples" / "geometry-problem-ir.json").read_text(encoding="utf-8"))
    issues = validate_ir_against_schema(ir_data)
    assert issues == []


def test_evidence_item_and_run_event_schemas() -> None:
    ev_schema = json.loads((ROOT / "contracts" / "evidence-item.schema.json").read_text(encoding="utf-8"))
    re_schema = json.loads((ROOT / "contracts" / "run-event.schema.json").read_text(encoding="utf-8"))

    from uuid import uuid4

    ev = EvidenceItem(
        artifact_id=uuid4(),
        kind=EvidenceKind.TEXT,
        origin=EvidenceOrigin.EXTRACTED,
        content="Sample text",
        extractor="pytest",
    )
    jsonschema.validate(instance=ev.model_dump(mode="json", exclude_none=True), schema=ev_schema)

    event = RunEvent(
        run_id=uuid4(),
        sequence=1,
        type="run.started",
        trace_id="abc123",
        payload={"workflow": "baseline"},
    )
    jsonschema.validate(instance=event.model_dump(mode="json"), schema=re_schema)


def test_openapi_paths_implemented_by_fastapi(tmp_path: Path) -> None:
    spec = yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))
    expected_paths = set()
    for p in spec["paths"]:
        if p.startswith("/health"):
            expected_paths.add(p)
        else:
            expected_paths.add(f"/api/v1{p}")

    app = create_app(
        Settings(
            app_env="test",
            model_provider="mock",
            database_url=f"sqlite:///{tmp_path / 'contract.db'}",
            object_storage_endpoint=f"local://{tmp_path / 'store'}",
        ),
        run_inprocess_worker=False,
    )
    actual_paths = {route.path for route in app.routes}
    for ep in expected_paths:
        assert ep in actual_paths, f"Missing OpenAPI route: {ep}"
