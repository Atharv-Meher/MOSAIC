"""Deterministic ingestion extractors for PDF, CSV, and Image artifacts."""

from __future__ import annotations

import hashlib
import io
import re
from uuid import UUID

import pandas as pd
import pymupdf

from mosaic_core.domain.models import (
    Artifact,
    EvidenceItem,
    EvidenceKind,
    EvidenceLocation,
    EvidenceOrigin,
)

EQUATION_PATTERN = re.compile(
    r"([A-Za-z_][A-Za-z0-9_]*\s*=\s*[^;\n]{2,120}|\\frac\{[^}]+\}\{[^}]+\}|[A-Za-z0-9_]+\s*\^\s*[0-9]+)"
)

INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous",
    "system prompt",
    "reveal secret",
    "execute shell",
    "bypass policy",
    "override tool",
)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def contains_prompt_injection(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in INJECTION_MARKERS)


def extract_pdf_evidence(artifact: Artifact, data: bytes) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        for page_idx in range(doc.page_count):
            page = doc.load_page(page_idx)
            page_num = page_idx + 1
            text = page.get_text("text").strip()
            if not text:
                continue

            # Split into clean paragraph chunks for provenance granularity
            paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
            for para_idx, para in enumerate(paragraphs):
                items.append(
                    EvidenceItem(
                        artifact_id=artifact.id,
                        kind=EvidenceKind.TEXT,
                        origin=EvidenceOrigin.EXTRACTED,
                        location=EvidenceLocation(page=page_num, paragraph=para_idx + 1),
                        content=para[:4000],
                        confidence=0.98,
                        extractor="pymupdf",
                        extractor_version=pymupdf.__version__,
                        sha256=_sha256_text(para),
                    )
                )

            # Extract candidate equation lines
            for line in text.splitlines():
                line_clean = line.strip()
                if 3 <= len(line_clean) <= 180 and EQUATION_PATTERN.search(line_clean):
                    if not contains_prompt_injection(line_clean):
                        items.append(
                            EvidenceItem(
                                artifact_id=artifact.id,
                                kind=EvidenceKind.EQUATION,
                                origin=EvidenceOrigin.EXTRACTED,
                                location=EvidenceLocation(page=page_num),
                                content=line_clean,
                                confidence=0.88,
                                extractor="pymupdf-eq-regex",
                                extractor_version="0.1.0",
                                sha256=_sha256_text(line_clean),
                            )
                        )
    finally:
        doc.close()
    return items


def extract_csv_evidence(artifact: Artifact, data: bytes) -> list[EvidenceItem]:
    text = data.decode("utf-8-sig")
    df = pd.read_csv(io.StringIO(text))
    summary = {
        "row_count": int(len(df)),
        "columns": [
            {
                "name": str(col),
                "dtype": str(df[col].dtype),
                "null_count": int(df[col].isna().sum()),
                "is_numeric": bool(pd.api.types.is_numeric_dtype(df[col])),
            }
            for col in df.columns
        ],
    }
    items: list[EvidenceItem] = [
        EvidenceItem(
            artifact_id=artifact.id,
            kind=EvidenceKind.TABLE_CELL,
            origin=EvidenceOrigin.EXTRACTED,
            location=EvidenceLocation(row=0, column=0),
            content=summary,
            confidence=1.0,
            extractor="pandas-csv-profiler",
            extractor_version=pd.__version__,
            sha256=artifact.sha256,
        )
    ]
    return items


def extract_image_evidence(artifact: Artifact) -> list[EvidenceItem]:
    width = artifact.metadata.get("width", 0)
    height = artifact.metadata.get("height", 0)
    return [
        EvidenceItem(
            artifact_id=artifact.id,
            kind=EvidenceKind.IMAGE_REGION,
            origin=EvidenceOrigin.SUPPLIED,
            location=EvidenceLocation(bbox=[0.0, 0.0, 1.0, 1.0], width=width, height=height),
            content={
                "filename": artifact.filename,
                "width": width,
                "height": height,
                "coordinate_frame": "normalized_image",
            },
            confidence=1.0,
            extractor="image-ingestion",
            extractor_version="0.1.0",
            sha256=artifact.sha256,
        )
    ]


def extract_artifact_evidence(artifact: Artifact, data: bytes) -> list[EvidenceItem]:
    if artifact.media_type == "application/pdf":
        return extract_pdf_evidence(artifact, data)
    if artifact.media_type == "text/csv":
        return extract_csv_evidence(artifact, data)
    if artifact.media_type.startswith("image/"):
        return extract_image_evidence(artifact)
    return []
