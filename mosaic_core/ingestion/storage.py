"""Object storage abstraction for immutable artifacts and run outputs."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid4

from mosaic_core.domain.errors import NotFoundError, SecurityViolationError


class ObjectStorage(Protocol):
    def put_bytes(
        self,
        *,
        namespace: str,
        owner_id: UUID,
        extension: str,
        data: bytes,
    ) -> tuple[str, str, int]:
        """Store bytes under a generated storage key. Returns (storage_key, sha256, size_bytes)."""
        ...

    def get_bytes(self, storage_key: str) -> bytes: ...

    def delete(self, storage_key: str) -> None: ...

    def exists(self, storage_key: str) -> bool: ...


class LocalObjectStorage:
    """Filesystem-backed object storage using generated UUID keys (never user filenames)."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe(self, storage_key: str) -> Path:
        if ".." in storage_key or storage_key.startswith("/") or storage_key.startswith("\\"):
            raise SecurityViolationError("Invalid storage key path")
        target = (self.root_dir / storage_key).resolve()
        if not str(target).startswith(str(self.root_dir)):
            raise SecurityViolationError("Storage key escaped root directory")
        return target

    def put_bytes(
        self,
        *,
        namespace: str,
        owner_id: UUID,
        extension: str,
        data: bytes,
    ) -> tuple[str, str, int]:
        safe_ext = "".join(ch for ch in extension.lower() if ch.isalnum())[:10] or "bin"
        safe_ns = "".join(ch for ch in namespace.lower() if ch.isalnum() or ch in ("-", "_")) or "misc"
        key = f"{safe_ns}/{owner_id}/{uuid4().hex}.{safe_ext}"
        path = self._resolve_safe(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        return key, digest, len(data)

    def get_bytes(self, storage_key: str) -> bytes:
        path = self._resolve_safe(storage_key)
        if not path.is_file():
            raise NotFoundError(f"Artifact object not found: {storage_key}")
        return path.read_bytes()

    def delete(self, storage_key: str) -> None:
        path = self._resolve_safe(storage_key)
        if path.is_file():
            path.unlink()

    def exists(self, storage_key: str) -> bool:
        path = self._resolve_safe(storage_key)
        return path.is_file()
