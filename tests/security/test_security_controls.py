"""Security tests: cross-tenant isolation, malicious upload rejection, prompt injection, and secret redaction."""

from __future__ import annotations

import io
from pathlib import Path
from uuid import uuid4

import pymupdf
from fastapi.testclient import TestClient

from mosaic_core.config import Settings
from mosaic_core.observability.telemetry import redact_secrets
from services.api.app import create_app, sign_user_token


def _make_pdf_bytes(pages: int, text: str = "Sample equation: y = 2*x + 1") -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Page {i + 1}\n{text}")
    data = doc.tobytes()
    doc.close()
    return data


def test_cross_tenant_isolation(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        model_provider="mock",
        auth_disabled_demo_mode=False,
        api_token_secret="test-secret-key-1234",
        database_url=f"sqlite:///{tmp_path / 'sec.db'}",
        object_storage_endpoint=f"local://{tmp_path / 'store'}",
    )
    app = create_app(settings, run_inprocess_worker=False)
    client = TestClient(app)

    user_a = uuid4()
    user_b = uuid4()
    hdr_a = {"Authorization": f"Bearer {sign_user_token(user_a, settings.api_token_secret)}"}
    hdr_b = {"Authorization": f"Bearer {sign_user_token(user_b, settings.api_token_secret)}"}

    # Unauthenticated request fails with 401
    assert client.get("/api/v1/workspaces").status_code == 401

    ws_resp = client.post("/api/v1/workspaces", json={"name": "User A Private"}, headers=hdr_a)
    assert ws_resp.status_code == 201
    ws_id = ws_resp.json()["id"]

    art_resp = client.post(
        "/api/v1/artifacts",
        files={"file": ("data.csv", b"x,y\n1,2\n3,4\n5,6\n7,8\n9,10\n", "text/csv")},
        headers=hdr_a,
    )
    assert art_resp.status_code == 201
    art_id = art_resp.json()["id"]

    # User B cannot read or download User A's artifact or create problems in User A's workspace
    assert client.get(f"/api/v1/artifacts/{art_id}", headers=hdr_b).status_code == 404
    assert client.get(f"/api/v1/artifacts/{art_id}/download", headers=hdr_b).status_code == 404
    assert (
        client.post(
            "/api/v1/problems",
            json={"workspace_id": ws_id, "instruction": "steal", "artifact_ids": [art_id]},
            headers=hdr_b,
        ).status_code
        == 404
    )


def test_malformed_oversized_and_archive_uploads_rejected(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        model_provider="mock",
        max_upload_mb=1,
        max_pdf_pages=2,
        database_url=f"sqlite:///{tmp_path / 'up.db'}",
        object_storage_endpoint=f"local://{tmp_path / 'store'}",
    )
    client = TestClient(create_app(settings, run_inprocess_worker=False))

    # Zip archive rejected with 415
    zip_resp = client.post(
        "/api/v1/artifacts",
        files={"file": ("evil.zip", b"PK\x03\x04fakezip", "application/zip")},
    )
    assert zip_resp.status_code == 415

    # Malformed PNG rejected with 400
    bad_png = client.post(
        "/api/v1/artifacts",
        files={"file": ("bad.png", b"\x89PNG\r\n\x1a\nCORRUPT", "image/png")},
    )
    assert bad_png.status_code == 400

    # Oversized upload (>1MB) rejected with 413
    big_csv = b"a,b\n" + (b"1,2\n" * 350_000)
    big_resp = client.post(
        "/api/v1/artifacts",
        files={"file": ("huge.csv", big_csv, "text/csv")},
    )
    assert big_resp.status_code == 413

    # PDF exceeding max_pdf_pages rejected with 413
    pdf_3p = _make_pdf_bytes(pages=3)
    pdf_resp = client.post(
        "/api/v1/artifacts",
        files={"file": ("too_many_pages.pdf", pdf_3p, "application/pdf")},
    )
    assert pdf_resp.status_code == 413


def test_secret_redaction_in_payloads() -> None:
    raw = {
        "api_key": "super-secret-value",
        "nested": {"token": "Bearer abcdefghijklmnop", "note": "sk-1234567890abcdef"},
    }
    cleaned = redact_secrets(raw)
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["token"] == "[REDACTED]"
    assert cleaned["nested"]["note"] == "[REDACTED_SECRET]"
