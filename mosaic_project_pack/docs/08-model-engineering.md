# 08 — Model Engineering and MLOps

## 1. Model inventory

| Model | Purpose | MVP status | Primary metric |
|---|---|---|---|
| VLM adapter | Image/diagram interpretation | Provider adapter | Entity/relation extraction F1 |
| OCR/equation recognizer | Text and equation extraction | Use proven component/API | CER / expression exact match |
| Task classifier | Predict task category | Optional small baseline | Macro-F1 |
| Tool router | Select next operation | Heuristic in MVP | Utility at fixed budget |
| Verifier scorer | Estimate risk of invalid intermediate result | Rules in MVP | False acceptance / calibration |
| Regression/classification models | Dataset analysis | Scikit-learn baselines | Task-specific metrics |

## 2. Model adapter interface

Provider-specific SDKs must remain behind an internal adapter:

- `generate_structured(input, schema, budget)`
- `embed(texts, model_version)`
- `health()`
- `capabilities()`

Return provider, model ID/version, latency, token usage if available, retry count and structured error. Secrets never enter trace payloads.

## 3. Training lifecycle

```mermaid
flowchart LR
  D[Versioned dataset] --> V[Schema and quality validation]
  V --> SPLIT[Train / validation / test split]
  SPLIT --> TR[Training job]
  TR --> EV[Evaluation and calibration]
  EV --> G{Acceptance gates pass?}
  G -->|No| AN[Failure analysis]
  AN --> TR
  G -->|Yes| REG[Register model artifact]
  REG --> ST[Staging deployment]
  ST --> SM[Smoke and shadow tests]
  SM --> PROD[Promote to production]
  PROD --> MON[Monitor quality / drift / latency]
  MON --> D
```

## 4. Experiment tracking

Track dataset version/hash, git commit, environment, configuration, seed, model weights, metrics, plots, failure cases and evaluation outputs. MLflow is the proposed experiment tracker. See official tracking and evaluation documentation in [References](24-references.md).

## 5. Fine-tuning policy

Fine-tuning is not required for the MVP. Add LoRA only when:

1. A narrow task is identified.
2. A labelled dataset is available with rights to use it.
3. A baseline is measured.
4. A test set is held out before training.
5. Expected improvement justifies training and serving cost.

## 6. Model release gates

- No regression beyond pre-registered tolerance on critical benchmark slices.
- Calibration/uncertainty is reported when used for decisions.
- Model artifact is reproducible and versioned.
- Data lineage and license are documented.
- Latency, memory and cost are measured.
- Rollback path exists.
