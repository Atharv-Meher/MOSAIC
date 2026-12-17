"""Unit tests for OllamaModelAdapter (qwen3-vl:2b, qwen3-vl:4b) and adapter factory."""

from __future__ import annotations

import json
from typing import Any

import httpx

from mosaic_core.config import Settings
from mosaic_core.models.adapter import (
    OLLAMA_SUPPORTED_MODELS,
    OllamaModelAdapter,
    build_model_adapter,
)


def test_build_model_adapter_for_ollama_models() -> None:
    assert "qwen3-vl:2b" in OLLAMA_SUPPORTED_MODELS
    assert "qwen3-vl:4b" in OLLAMA_SUPPORTED_MODELS

    s_default = Settings(
        app_env="test",
        model_provider="ollama",
        model_name="mosaic-heuristic-v1",
        ollama_base_url="http://localhost:11434",
    )
    a_default = build_model_adapter(s_default)
    assert isinstance(a_default, OllamaModelAdapter)
    assert a_default.model_name == "qwen3-vl:2b"

    a_4b = build_model_adapter(s_default, model_name_override="qwen3-vl:4b")
    assert isinstance(a_4b, OllamaModelAdapter)
    assert a_4b.model_name == "qwen3-vl:4b"


def test_ollama_generate_structured_strips_think_and_sends_image(monkeypatch) -> None:
    captured: dict[str, Any] = {}

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {
                "message": {
                    "content": '<think>internal reasoning</think>\n```json\n{"entities": [{"id": "A", "type": "point"}], "expressions": [{"latex": "x + 1 = 3"}]}\n```'
                },
                "prompt_eval_count": 42,
                "eval_count": 18,
            }

    class FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> "FakeClient":
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def post(self, url: str, json: dict[str, Any]) -> FakeResponse:
            captured["url"] = url
            captured["payload"] = json
            return FakeResponse()

    monkeypatch.setattr(httpx, "Client", FakeClient)

    adapter = OllamaModelAdapter(base_url="http://localhost:11434", model_name="qwen3-vl:4b")
    resp = adapter.generate_structured(
        prompt="Extract diagram entities",
        schema={"type": "object"},
        image_bytes=b"fake-png-bytes",
        image_media_type="image/png",
    )

    assert captured["url"] == "http://localhost:11434/api/chat"
    assert captured["payload"]["model"] == "qwen3-vl:4b"
    assert captured["payload"]["format"] == "json"
    assert len(captured["payload"]["messages"][0]["images"]) == 1
    assert resp.error is None
    assert resp.input_tokens == 42
    assert resp.output_tokens == 18
    assert resp.content["entities"][0]["id"] == "A"
    assert resp.content["expressions"][0]["latex"] == "x + 1 = 3"


def test_ollama_health_reports_installed_models(monkeypatch) -> None:
    class FakeTagsResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"models": [{"name": "qwen3-vl:2b"}, {"name": "qwen3-vl:4b"}]}

    class FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> "FakeClient":
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def get(self, url: str) -> FakeTagsResp:
            return FakeTagsResp()

    monkeypatch.setattr(httpx, "Client", FakeClient)

    adapter = OllamaModelAdapter(model_name="qwen3-vl:2b")
    h = adapter.health()
    assert h["status"] == "ok"
    assert h["provider"] == "ollama"
    assert h["model"] == "qwen3-vl:2b"
    assert "qwen3-vl:4b" in h["installed_models"]
