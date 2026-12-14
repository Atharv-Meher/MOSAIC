"""RetrievalOS: Sparse + Dense + Formula retrieval with RRF, applicability checks, and injection guard."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from mosaic_core.domain.models import EvidenceItem, EvidenceKind
from mosaic_core.ingestion.extractors import contains_prompt_injection
from mosaic_core.models.adapter import ModelAdapter


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[A-Za-z0-9_]+", text.lower()) if len(t) > 0]


def _extract_math_tokens(text: str) -> set[str]:
    # Extract symbols, operators, and numbers for formula structural overlap
    return set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[+\-*/^=()]|\d+", text))


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


@dataclass
class RetrievedCandidate:
    evidence_id: str
    artifact_id: str
    kind: str
    content: Any
    location: dict[str, Any] | None
    rrf_score: float
    sparse_rank: int | None = None
    dense_rank: int | None = None
    formula_rank: int | None = None
    applicability_passed: bool = True
    applicability_notes: list[str] = field(default_factory=list)
    quarantined: bool = False


@dataclass
class RetrievalBundle:
    candidates: list[RetrievedCandidate]
    sufficient: bool
    sufficiency_reason: str
    quarantined_count: int = 0
    methods_used: list[str] = field(default_factory=list)


def retrieve_evidence(
    *,
    query: str,
    problem_ir: dict[str, Any],
    corpus: list[EvidenceItem],
    model_adapter: ModelAdapter,
    top_k: int = 5,
) -> RetrievalBundle:
    """Execute RetrievalOS pipeline: sparse + dense + formula + RRF + applicability + sufficiency."""
    if not corpus:
        return RetrievalBundle(
            candidates=[],
            sufficient=bool(problem_ir.get("expressions") or problem_ir.get("constraints")),
            sufficiency_reason="No external reference corpus supplied; relying on direct problem IR.",
            methods_used=[],
        )

    # Filter & quarantine prompt-injection payloads (05-retrieval-design.md section 9)
    safe_docs: list[tuple[EvidenceItem, str]] = []
    quarantined_count = 0
    for item in corpus:
        text_repr = item.content if isinstance(item.content, str) else str(item.content or "")
        if contains_prompt_injection(text_repr):
            quarantined_count += 1
            continue
        safe_docs.append((item, text_repr))

    if not safe_docs:
        return RetrievalBundle(
            candidates=[],
            sufficient=False,
            sufficiency_reason="All candidate evidence items were quarantined by prompt-injection security filters.",
            quarantined_count=quarantined_count,
            methods_used=["security_quarantine"],
        )

    q_tokens = _tokenize(query)
    doc_tokens_list = [_tokenize(txt) for _, txt in safe_docs]
    avg_len = sum(len(d) for d in doc_tokens_list) / max(len(doc_tokens_list), 1)

    # 1. Sparse BM25 scoring
    k1, b = 1.5, 0.75
    n_docs = len(safe_docs)
    df: dict[str, int] = {}
    for dtoks in doc_tokens_list:
        for tok in set(dtoks):
            df[tok] = df.get(tok, 0) + 1

    sparse_scores: list[tuple[int, float]] = []
    for idx, dtoks in enumerate(doc_tokens_list):
        score = 0.0
        dl = len(dtoks) or 1
        tf_map: dict[str, int] = {}
        for t in dtoks:
            tf_map[t] = tf_map.get(t, 0) + 1
        for qt in q_tokens:
            if qt not in tf_map:
                continue
            idf = math.log((n_docs - df.get(qt, 0) + 0.5) / (df.get(qt, 0) + 0.5) + 1.0)
            tf = tf_map[qt]
            denom = tf + k1 * (1.0 - b + b * dl / max(avg_len, 1.0))
            score += idf * (tf * (k1 + 1.0)) / max(denom, 1e-9)
        sparse_scores.append((idx, score))
    sparse_ranked = [idx for idx, _ in sorted(sparse_scores, key=lambda x: x[1], reverse=True)]
    sparse_rank_map = {idx: rank + 1 for rank, idx in enumerate(sparse_ranked)}

    # 2. Dense retrieval via ModelAdapter.embed
    embeddings = model_adapter.embed([query] + [txt for _, txt in safe_docs])
    q_vec = embeddings[0]
    dense_scores = [(idx, _cosine(q_vec, embeddings[idx + 1])) for idx in range(len(safe_docs))]
    dense_ranked = [idx for idx, _ in sorted(dense_scores, key=lambda x: x[1], reverse=True)]
    dense_rank_map = {idx: rank + 1 for rank, idx in enumerate(dense_ranked)}

    # 3. Formula structural similarity (Jaccard over math tokens)
    ir_math_text = " ".join(
        [e.get("latex", "") for e in problem_ir.get("expressions", [])]
        + [v.get("symbol", "") for v in problem_ir.get("variables", [])]
    )
    q_math_tokens = _extract_math_tokens(query + " " + ir_math_text)
    formula_scores: list[tuple[int, float]] = []
    for idx, (item, txt) in enumerate(safe_docs):
        if item.kind == EvidenceKind.EQUATION or "=" in txt:
            d_math = _extract_math_tokens(txt)
            union = len(q_math_tokens | d_math) or 1
            jaccard = len(q_math_tokens & d_math) / union
            formula_scores.append((idx, jaccard + (0.2 if item.kind == EvidenceKind.EQUATION else 0.0)))
        else:
            formula_scores.append((idx, 0.0))
    formula_ranked = [idx for idx, s in sorted(formula_scores, key=lambda x: x[1], reverse=True) if s > 0]
    formula_rank_map = {idx: rank + 1 for rank, idx in enumerate(formula_ranked)}

    # 4. Reciprocal Rank Fusion (RRF) + Applicability checks
    rrf_k = 60.0
    ir_vars = {v.get("symbol", "").lower() for v in problem_ir.get("variables", []) if v.get("symbol")}
    candidates: list[RetrievedCandidate] = []

    for idx, (item, txt) in enumerate(safe_docs):
        s_rank = sparse_rank_map.get(idx)
        d_rank = dense_rank_map.get(idx)
        f_rank = formula_rank_map.get(idx)
        rrf = 0.0
        if s_rank:
            rrf += 1.0 / (rrf_k + s_rank)
        if d_rank:
            rrf += 1.0 / (rrf_k + d_rank)
        if f_rank:
            rrf += 1.2 / (rrf_k + f_rank)

        app_notes: list[str] = []
        app_ok = True
        doc_syms = {tok.lower() for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", txt)}
        if ir_vars and not (ir_vars & doc_syms) and item.kind == EvidenceKind.EQUATION:
            app_ok = False
            app_notes.append("No variable overlap with Mathematical IR")
            rrf *= 0.65
        else:
            app_notes.append("Passed variable/domain applicability check")

        candidates.append(
            RetrievedCandidate(
                evidence_id=str(item.evidence_id),
                artifact_id=str(item.artifact_id),
                kind=item.kind.value,
                content=item.content,
                location=item.location.model_dump(exclude_none=True) if item.location else None,
                rrf_score=round(rrf, 6),
                sparse_rank=s_rank,
                dense_rank=d_rank,
                formula_rank=f_rank,
                applicability_passed=app_ok,
                applicability_notes=app_notes,
            )
        )

    candidates.sort(key=lambda c: c.rrf_score, reverse=True)
    top = candidates[:top_k]
    sufficient = len(top) > 0 and any(c.applicability_passed for c in top)
    reason = (
        f"Retrieved {len(top)} ranked evidence item(s) via RRF (quarantined {quarantined_count} unsafe item(s))."
        if sufficient
        else "Retrieved evidence did not satisfy applicability requirements."
    )
    return RetrievalBundle(
        candidates=top,
        sufficient=sufficient,
        sufficiency_reason=reason,
        quarantined_count=quarantined_count,
        methods_used=["sparse_bm25", "dense_embedding", "formula_ast_overlap", "rrf_fusion"],
    )
