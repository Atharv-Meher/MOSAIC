"""Provider-neutral model adapter interfaces and implementations (08-model-engineering.md)."""

from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from mosaic_core.config import Settings


@dataclass(frozen=True)
class ModelResponse:
    provider: str
    model_id: str
    content: dict[str, Any]
    latency_ms: int
    input_tokens: int = 0
    output_tokens: int = 0
    retries: int = 0
    error: str | None = None


class ModelAdapter(Protocol):
    def generate_structured(
        self,
        *,
        prompt: str,
        schema: dict[str, Any],
        budget: dict[str, Any] | None = None,
        image_bytes: bytes | None = None,
        image_media_type: str | None = None,
    ) -> ModelResponse: ...

    def embed(self, texts: list[str], model_version: str | None = None) -> list[list[float]]: ...

    def health(self) -> dict[str, Any]: ...

    def capabilities(self) -> dict[str, Any]: ...


def _hash_embed(text: str, dim: int = 64) -> list[float]:
    """Deterministic lightweight dense projection over character/word n-grams (CPU-first)."""
    vec = [0.0] * dim
    tokens = [t.strip(".,:;!?()[]{}\"'").lower() for t in text.split() if t.strip()]
    if not tokens:
        return vec
    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:2], "big") % dim
        sign = 1.0 if (digest[2] & 1) == 0 else -1.0
        vec[idx] += sign
        # Character trigrams for formula/symbol overlap resilience
        for i in range(max(0, len(tok) - 2)):
            tri = tok[i : i + 3]
            td = hashlib.sha256(tri.encode("utf-8")).digest()
            tidx = int.from_bytes(td[:2], "big") % dim
            tsign = 1.0 if (td[2] & 1) == 0 else -1.0
            vec[tidx] += 0.5 * tsign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class MockModelAdapter:
    """Deterministic local adapter for CPU-first MVP and reproducible tests."""

    def __init__(self, model_name: str = "mosaic-heuristic-v1") -> None:
        self.provider = "mock"
        self.model_name = model_name

    def generate_structured(
        self,
        *,
        prompt: str,
        schema: dict[str, Any],
        budget: dict[str, Any] | None = None,
        image_bytes: bytes | None = None,
        image_media_type: str | None = None,
    ) -> ModelResponse:
        start = time.perf_counter()
        payload: dict[str, Any] = {
            "note": "Deterministic mock structured output",
            "prompt_chars": len(prompt),
            "has_image": image_bytes is not None,
        }
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        return ModelResponse(
            provider=self.provider,
            model_id=self.model_name,
            content=payload,
            latency_ms=latency_ms,
            input_tokens=max(1, len(prompt) // 4),
            output_tokens=max(1, len(json.dumps(payload)) // 4),
            retries=0,
        )

    def embed(self, texts: list[str], model_version: str | None = None) -> list[list[float]]:
        return [_hash_embed(t) for t in texts]

    def health(self) -> dict[str, Any]:
        return {"status": "ok", "provider": self.provider, "model": self.model_name}

    def capabilities(self) -> dict[str, Any]:
        return {
            "structured_output": True,
            "vision": True,
            "embeddings": True,
            "deterministic": True,
        }


class GeminiModelAdapter:
    """Optional Google Gemini adapter behind the provider-neutral ModelAdapter interface."""

    def __init__(self, api_key: str, model_name: str = "gemini-2.5-flash") -> None:
        self.provider = "gemini"
        self.api_key = api_key
        self.model_name = model_name or "gemini-2.5-flash"

    def generate_structured(
        self,
        *,
        prompt: str,
        schema: dict[str, Any],
        budget: dict[str, Any] | None = None,
        image_bytes: bytes | None = None,
        image_media_type: str | None = None,
    ) -> ModelResponse:
        start = time.perf_counter()
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self.api_key)
            contents: list[Any] = [prompt]
            if image_bytes and image_media_type:
                contents.append(types.Part.from_bytes(data=image_bytes, mime_type=image_media_type))
            resp = client.models.generate_content(
                model=self.model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )
            parsed = json.loads(resp.text or "{}")
            latency_ms = max(1, int((time.perf_counter() - start) * 1000))
            return ModelResponse(
                provider=self.provider,
                model_id=self.model_name,
                content=parsed if isinstance(parsed, dict) else {"raw": parsed},
                latency_ms=latency_ms,
            )
        except Exception as exc:
            latency_ms = max(1, int((time.perf_counter() - start) * 1000))
            return ModelResponse(
                provider=self.provider,
                model_id=self.model_name,
                content={},
                latency_ms=latency_ms,
                error=str(exc),
            )

    def embed(self, texts: list[str], model_version: str | None = None) -> list[list[float]]:
        return [_hash_embed(t) for t in texts]

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok" if bool(self.api_key) else "degraded",
            "provider": self.provider,
            "model": self.model_name,
        }

    def capabilities(self) -> dict[str, Any]:
        return {
            "structured_output": True,
            "vision": True,
            "embeddings": True,
            "deterministic": False,
        }


def build_model_adapter(settings: Settings) -> ModelAdapter:
    if settings.model_provider == "gemini" and settings.model_api_key:
        return GeminiModelAdapter(api_key=settings.model_api_key, model_name=settings.model_name)
    return MockModelAdapter(model_name=settings.model_name or "mosaic-heuristic-v1")
