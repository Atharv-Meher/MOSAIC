"""Integration tests: idempotency keys, workspace deletion cascade, and worker crash reconciliation (AC-4)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from mosaic_core.config import Settings
from mosaic_core.domain.models import RunStatus
from mosaic_core.persistence.models import RunRow
from services.api.app import create_app
from services.worker.processor import reconcile_stale_runs


def test_idempotency_and_workspace_deletion_cascade(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        model_provider="mock",
        database_url=f"sqlite:///{tmp_path / 'int.db'}",
        object_storage_endpoint=f"local://{tmp_path / 'store'}",
    )
    app = create_app(settings, run_inprocess_worker=False)
    client = TestClient(app)

    ws_id = client.post("/api/v1/workspaces", json={"name": "Integration WS"}).json()["id"]
    prob_id = client.post(
        "/api/v1/problems",
        json={"workspace_id": ws_id, "instruction": "Solve for x: 3*x = 12", "artifact_ids": []},
    ).json()["id"]

    r1 = client.post(
        f"/api/v1/problems/{prob_id}/runs",
        json={"workflow": "baseline"},
        headers={"Idempotency-Key": "idem-key-1"},
    )
    assert r1.status_code == 202

    # Repeat with same key and payload -> returns identical run
    r2 = client.post(
        f"/api/v1/problems/{prob_id}/runs",
        json={"workflow": "baseline"},
        headers={"Idempotency-Key": "idem-key-1"},
    )
    assert r2.status_code == 202
    assert r2.json()["id"] == r1.json()["id"]

    # Repeat with same key but different workflow -> 409 Conflict
    r3 = client.post(
        f"/api/v1/problems/{prob_id}/runs",
        json={"workflow": "adaptive"},
        headers={"Idempotency-Key": "idem-key-1"},
    )
    assert r3.status_code == 409

    # Delete workspace -> 204 and workspace disappears
    del_resp = client.delete(f"/api/v1/workspaces/{ws_id}")
    assert del_resp.status_code == 204
    assert all(w["id"] != ws_id for w in client.get("/api/v1/workspaces").json()["items"])


def test_ac4_killed_worker_reconciler_marks_run_failed(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        model_provider="mock",
        database_url=f"sqlite:///{tmp_path / 'rec.db'}",
        object_storage_endpoint=f"local://{tmp_path / 'store'}",
    )
    app = create_app(settings, run_inprocess_worker=False)
    client = TestClient(app)
    container = app.state.container

    ws_id = client.post("/api/v1/workspaces", json={"name": "Crash Test"}).json()["id"]
    prob_id = client.post(
        "/api/v1/problems",
        json={"workspace_id": ws_id, "instruction": "Solve for x: x + 1 = 2", "artifact_ids": []},
    ).json()["id"]
    run_id = client.post(f"/api/v1/problems/{prob_id}/runs", json={"workflow": "baseline"}).json()["id"]

    # Simulate worker crash while run was executing 10 minutes ago
    with container.session_factory() as db:
        row = db.get(RunRow, run_id)
        assert row is not None
        row.status = RunStatus.EXECUTING.value
        row.created_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        db.commit()

    reconciled = reconcile_stale_runs(session_factory=container.session_factory, stale_after_seconds=60)
    assert run_id in reconciled

    res = client.get(f"/api/v1/runs/{run_id}/result").json()
    assert res["status"] == "failed"
    assert res["verification"] == []


def test_worker_atomic_claim_prevents_double_execution(tmp_path: Path) -> None:
    from services.worker.processor import process_run

    settings = Settings(
        app_env="test",
        model_provider="mock",
        database_url=f"sqlite:///{tmp_path / 'claim.db'}",
        object_storage_endpoint=f"local://{tmp_path / 'store'}",
    )
    app = create_app(settings)
    assert app.state.container.run_inprocess_worker is False
    client = TestClient(app)
    container = app.state.container

    ws_id = client.post("/api/v1/workspaces", json={"name": "Worker Claim WS"}).json()["id"]
    prob_id = client.post(
        "/api/v1/problems",
        json={"workspace_id": ws_id, "instruction": "Solve for x: 2*x = 10", "artifact_ids": []},
    ).json()["id"]
    run_id = client.post(f"/api/v1/problems/{prob_id}/runs", json={"workflow": "baseline"}).json()["id"]

    # Remains queued until worker claims it
    assert client.get(f"/api/v1/runs/{run_id}").json()["status"] == "queued"

    s1 = process_run(
        run_id=run_id,
        session_factory=container.session_factory,
        storage=container.storage,
        settings=settings,
    )
    s2 = process_run(
        run_id=run_id,
        session_factory=container.session_factory,
        storage=container.storage,
        settings=settings,
    )
    assert s1 == RunStatus.SUCCEEDED
    assert s2 == RunStatus.SUCCEEDED
    # Events and tool calls were emitted only once
    events = client.get(f"/api/v1/runs/{run_id}/events").json()["items"]
    assert sum(1 for e in events if e["type"] == "run.started") == 1
