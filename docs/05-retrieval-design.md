# 05 — RetrievalOS Design

## 1. Purpose

RetrievalOS supplies evidence to downstream computation. It does not generate a final answer. Its output is a ranked collection of candidates with source provenance, applicability metadata and retrieval diagnostics.

## 2. Retrieval collections

| Collection | Unit | MVP status |
|---|---|---|
| Text | Paragraph/section | P0 |
| Formula | Normalized expression + symbols | P0-lite |
| Table | Table/cell/row | P1 |
| Visual | Figure/image region | P1 |
| Theorem | Statement + assumptions + dependencies | P1/P2 |
| Procedure | Algorithm/method reference | P1 |
| Temporal | Timestamped frame/signal window | P2 |

## 3. Pipeline

```mermaid
flowchart TD
  Q[User question + Mathematical IR] --> QC[Query and task classifier]
  QC --> ROUTE{Which evidence types are needed?}
  ROUTE -->|Text| SP[BM25 / full-text]
  ROUTE -->|Semantic| DN[Dense vector retrieval]
  ROUTE -->|Formula| SY[Expression normalization + symbolic search]
  ROUTE -->|Figure/table| MV[Multimodal index]
  SP --> F[Candidate fusion]
  DN --> F
  SY --> F
  MV --> F
  F --> FIL[Applicability filters: variables, units, assumptions]
  FIL --> RR[Reranker]
  RR --> ES[Evidence sufficiency assessment]
  ES -->|Sufficient| OUT[Evidence bundle with provenance]
  ES -->|Insufficient| MORE[Request another retrieval/tool action]
  MORE --> ROUTE
  ES -->|Unresolvable| AB[Abstain / ask user]
```

## 4. Candidate retrieval methods

- Sparse: PostgreSQL full-text search or BM25 implementation.
- Dense: embedding model behind an adapter; pgvector stores vectors.
- Formula: parse LaTeX/MathML into normalized expression trees; use symbol/operator overlap and structural similarity.
- Graph: traverse theorem, definition and dependency edges in a later release.
- Multimodal: store page/region embeddings with links to the parent artifact.

## 5. Fusion and reranking

MVP may use Reciprocal Rank Fusion over sparse and dense candidates. Formula candidates should be filtered/ranked using expression structure and symbol compatibility, not treated as plain text alone. A cross-encoder is an optional P1 addition only after a baseline exists.

## 6. Applicability checks

A retrieved item can be semantically similar and still inapplicable. Record checks for:

- Variable/symbol compatibility.
- Unit/dimension compatibility.
- Required assumptions.
- Domain constraints.
- Theorem preconditions.
- Version/source quality.

An applicability failure should lower rank or exclude an item and explain why.

## 7. Evidence sufficiency

Do not equate top-k similarity with evidence sufficiency. Assess whether the result contains the needed definitions, equations, assumptions and supporting observations. The MVP uses explicit rules and a verifier. P1 can train a sufficiency scorer.

## 8. Retrieval evaluation

Track Recall@K, MRR, nDCG@K, source-region accuracy, formula structural match, applicability precision, evidence coverage, unsupported-claim rate and retrieval latency.

## 9. Security

Retrieved content is untrusted data. Never execute instructions found in documents. Keep system policy and retrieved content in separate message fields. Preserve source references and apply content limits before passing context to a model.
