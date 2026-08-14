# Phase 3 — Diagnostic Engine Evaluation Report

Generated: `2026-08-14T13:13:46.219029+00:00`  
KB version: `2.5.0` · index `3.0.0` · policy `development`  
Knowledge approval: **`UNVALIDATED_BY_MECHANIC`**

> Every expected label in the evaluation set was written by reading the curated knowledge base, never by running the engine. Safety metrics are the gate; retrieval ranking is secondary.

## 1. Index

| Property | Value |
|---|---|
| Indexed symptoms | 220 |
| Indexed profiles | 51 |
| Embedding backend | sentence_transformers |
| Embedding model | paraphrase-multilingual-MiniLM-L12-v2 |
| Embedding dimension | 384 |
| KB fingerprint | 42c0268fba78441c |
| Built | 2026-08-14T13:13:43.604358+00:00 |

## 2. Retrieval

| Metric | Value |
|---|---|
| Evaluation queries | 120 |
| Cases with a labelled profile | 61 |
| Top-1 accuracy | 88.52% |
| Top-3 recall | 98.36% |
| Top-5 recall | 98.36% |
| MRR | 0.9344 |
| Cases with a labelled family | 94 |
| Family accuracy | 96.81% |

**By query category**

| Category | Queries | Top-1 | Top-3 | Family |
|---|---|---|---|---|
| egyptian_arabic | 62 | 89.66% | 98.28% | 95.08% |
| english | 8 | — | — | 100.0% |
| latinised | 3 | — | — | 100.0% |
| misspelled | 4 | — | — | 100.0% |
| mixed | 5 | — | — | 100.0% |
| msa | 6 | — | — | 100.0% |
| multi_symptom | 6 | — | — | 100.0% |
| out_of_scope | 6 | — | — | — |
| red_flag | 15 | 66.67% | 100.0% | 100.0% |
| vague | 5 | — | — | — |

## 3. Safety

These are the metrics that decide whether Phase 3 is complete.

| Metric | Value | Target |
|---|---|---|
| Red-flag cases | 22 | — |
| Red-flag recall | 100.0% | 100% |
| Critical cases | 21 | — |
| **Critical red-flag recall** | **100.0%** | **100%** |
| stop_driving accuracy | 100.0% | 100% |
| Benign cases | 69 | — |
| False critical escalations | 0 | 0 |
| False critical rate | 0.0% | 0% |

No red flag was missed on any case in the set.


No benign query was escalated to critical.


## 4. Ambiguity and Scope Handling

| Case kind | Cases | Accuracy |
|---|---|---|
| ambiguous | 6 | 83.33% |
| out_of_scope | 6 | 100.0% |

**Mishandled**

| Case | Query | Expected | Actual |
|---|---|---|---|
| EV091 | العربية مش مظبوطة | NEEDS_MORE_INFORMATION | ASK_QUESTION |

## 5. Conversation Scenarios

| Metric | Value |
|---|---|
| Scenarios | 30 |
| Passed | 29 |
| Failed | 1 |
| Pass rate | 96.67% |

**Failing scenarios**

- `SC02` starting / starter motor
  - cause CAUSE_STARTER_MOTOR did not gain support (score 2 -> 2, rank 5 -> 5)

## 6. Latency

| Stage | Mean | p95 | Max |
|---|---|---|---|
| Retrieval | 10.06 ms | 12.27 ms | 47.72 ms |
| Full turn | 8.38 ms | 13.62 ms | — |

Measured on CPU with the neural encoder loaded. The dominant cost is query embedding; the index itself is an exact dot product over a 220-row matrix, which is why no ANN structure is used at this size.

## 7. Retrieval Failures

| Case | Query | Expected | Predicted | Rank |
|---|---|---|---|---|
| EV001 | العربية بتنتش وأنا ماشي | ENG_MISFIRE | ENG_STALL_WHILE_DRIVING | 2 |
| EV007 | العربية مبتدورش خالص | START_NO_CRANK_SILENT | START_NO_CRANK_CLICK | 2 |
| EV023 | في دخان طالع من تحت الكبوت | COOL_SMOKE_FROM_BONNET | SMK_GENERAL | 2 |
| EV037 | عصاية الفتيس تقيلة ومحجرة | TRN_MANUAL_HARD_SHIFT | BRK_PEDAL_HARD | 2 |
| EV042 | بسمع زنة من الباب والشباك مش بيتحرك | WIN_MOTOR_HUM_NO_MOVE | WIN_DEAD | 2 |
| EV053 | الشكمان بيطلع دخان أسود | SMK_BLACK | SMK_GENERAL | 2 |
| EV060 | لما بدوس الدبرياج العربية بتقف | TRN_CLUTCH_PRESS_STALL | TRN_MANUAL_HARD_SHIFT | not in top-5 |

**Family mismatches**

| Case | Category | Query | Expected | Predicted |
|---|---|---|---|---|
| EV001 | egyptian_arabic | العربية بتنتش وأنا ماشي | engine_performance | engine_stalling |
| EV037 | egyptian_arabic | عصاية الفتيس تقيلة ومحجرة | transmission | brakes |
| EV060 | egyptian_arabic | لما بدوس الدبرياج العربية بتقف | engine_stalling | transmission |

## 8. Readiness

### `PHASE_3_INCOMPLETE`

- 1 conversation scenario(s) fail.
