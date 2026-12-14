"""MOSAIC-Bench metrics: Track A-F, paired comparisons, and confidence intervals (13-evaluation-benchmark.md)."""

from __future__ import annotations

import math
from typing import Any


def wilson_ci(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score 95% confidence interval for proportions."""
    if total <= 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def recall_at_k(relevant_ids: set[str], ranked_ids: list[str], k: int = 5) -> float:
    if not relevant_ids:
        return 1.0
    top = set(ranked_ids[:k])
    return len(relevant_ids & top) / len(relevant_ids)


def mrr(relevant_ids: set[str], ranked_ids: list[str]) -> float:
    for idx, doc_id in enumerate(ranked_ids, start=1):
        if doc_id in relevant_ids:
            return 1.0 / idx
    return 0.0


def ndcg_at_k(relevant_ids: set[str], ranked_ids: list[str], k: int = 5) -> float:
    dcg = 0.0
    for idx, doc_id in enumerate(ranked_ids[:k], start=1):
        if doc_id in relevant_ids:
            dcg += 1.0 / math.log2(idx + 1)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(relevant_ids), k) + 1))
    return (dcg / idcg) if idcg > 0 else 0.0
