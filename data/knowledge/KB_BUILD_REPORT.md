# Phase 2 — Diagnostic Knowledge Base Build Report

Generated: `2026-08-14T11:51:08.159390+00:00`  
KB version: `2.5.0`  
Source inventory: `data\processed\automotive_faults_cleaned.xlsx`

> **Knowledge source policy.** The Phase 1 `Diagnosis` and `How to Fix the Problem` columns are *not* used as ground truth. They were shown to be randomly paired. Everything below is authored as automotive domain rules and is **pending mechanic review** — this KB is not certified.

## 1. Coverage

| Metric | Value |
|---|---|
| Canonical symptoms in inventory | 220 |
| KB entries built | 220 |
| Coverage | 100.0% |
| Unmatched symptoms | 0 |
| Symptoms missing causes | 0 |
| Symptoms missing questions | 0 |
| Symptoms missing checks | 0 |
| Symptoms missing actions | 0 |

## 2. Knowledge Size

| Metric | Value |
|---|---|
| Symptom families in use | 13 |
| Cause ontology size | 103 |
| Distinct causes actually used | 101 |
| Total possible-cause mappings | 1273 |
| Average causes per symptom | 5.79 |
| Average questions per symptom | 4.88 |
| Average checks per symptom | 3.3 |
| Question bank size | 76 |
| Check bank size | 39 |
| Safety message templates | 21 |
| Alias groups | 70 |
| Clinical profiles | 56 |

## 3. Family Distribution

| Family | Arabic | Symptoms |
|---|---|---|
| brakes | الفرامل | 50 |
| transmission | ناقل الحركة | 46 |
| engine_performance | أداء المحرك | 24 |
| battery_charging | البطارية والشحن | 20 |
| starting | التشغيل | 18 |
| engine_stalling | توقف المحرك | 11 |
| smell_smoke | دخان وروائح | 11 |
| windows_accessories | الزجاج والكماليات | 10 |
| overheating | ارتفاع الحرارة | 8 |
| dashboard_instrumentation | لوحة العدادات | 7 |
| lighting | الإضاءة | 7 |
| electrical | كهرباء السيارة | 6 |
| cooling | دائرة التبريد | 2 |

Secondary families in use: `['air_conditioning', 'clutch', 'cooling', 'dashboard_instrumentation', 'electrical', 'engine_noise', 'exhaust', 'fluid_leaks', 'fuel_system', 'lighting', 'overheating', 'steering', 'suspension', 'transmission']`

## 4. Safety Distribution

| safety_level | Symptoms | Share |
|---|---|---|
| normal | 10 | 4.5% |
| attention | 114 | 51.8% |
| urgent | 82 | 37.3% |
| critical | 14 | 6.4% |

`stop_driving = true`: **14** symptoms.

**Stop-driving symptoms**

| symptom_id | Symptom | Family | Safety codes |
|---|---|---|---|
| SYM0019 | الحرارة وصلت لآخر العداد ولمبة السخونية قادت | overheating | OVERHEATING_RED_ZONE |
| SYM0020 | الدخان طالع من الكبوت بسبب سخونية الموتور | smell_smoke | SMOKE_FROM_BONNET, OVERHEATING_RED_ZONE |
| SYM0023 | الدواسة لينة جداً والعربية مابتوقفش قوام | brakes | BRAKE_PEDAL_TO_FLOOR, BRAKE_FLUID_LEAK |
| SYM0025 | الدواسة مفيهاش عصب، حاسسها طرية ومهوية | brakes | BRAKE_PEDAL_TO_FLOOR, BRAKE_FLUID_LEAK |
| SYM0091 | الفرامل طريت فجأة ولازم أضخ كذا مرة عشان تجمع | brakes | BRAKE_PEDAL_TO_FLOOR, BRAKE_FLUID_LEAK |
| SYM0092 | الفرامل عاملة زي السفنج وبتغرق معايا للأخر عشان تمسك | brakes | BRAKE_PEDAL_TO_FLOOR, BRAKE_FLUID_LEAK |
| SYM0094 | الفرامل مش قوية والدواسة بتنزل للأخر بدون مقاومة | brakes | BRAKE_PEDAL_TO_FLOOR, BRAKE_FLUID_LEAK |
| SYM0095 | الفرامل مش محملة وحاسسها سايبة وطرية تحت رجلي | brakes | BRAKE_PEDAL_TO_FLOOR, BRAKE_FLUID_LEAK |
| SYM0098 | الفرامل هربت لتحت وبقت طرية ومش ممسكة | brakes | BRAKE_PEDAL_TO_FLOOR, BRAKE_FLUID_LEAK |
| SYM0135 | باجي أفرمل بلاقي الدواسة لينة وبتنزل لغاية أرضية العربية | brakes | BRAKE_PEDAL_TO_FLOOR, BRAKE_FLUID_LEAK |
| SYM0140 | بحس الفرامل زي المية وبتسقط لتحت ومفيش ضغط | brakes | BRAKE_PEDAL_TO_FLOOR, BRAKE_FLUID_LEAK |
| SYM0152 | دواسة الفرامل طرية أوي وبتبلع لتحت خالص | brakes | BRAKE_PEDAL_TO_FLOOR, BRAKE_FLUID_LEAK |
| SYM0167 | علامة البطارية الحمراء ظهرت والدريكسيون تقل | battery_charging | BELT_FAILURE_COMBO, STEERING_ASSIST_LOSS |
| SYM0217 | مؤشر الحرارة دخل في المنطقة الحمراء | overheating | OVERHEATING_RED_ZONE |

## 5. Mechanic Review Queue

| Priority | Meaning | Symptoms |
|---|---|---|
| P0 | Safety-critical — review first | 49 |
| P1 | Ambiguous, urgent or wide differential | 91 |
| P2 | Routine curation review | 75 |
| P3 | Low risk, narrow differential | 5 |

## 6. Validation

No issues raised.

## 7. Cause Ontology

| Subsystem | Arabic | Causes | Used |
|---|---|---|---|
| air_intake | دخول الهواء | 4 | 4 |
| battery | البطارية | 2 | 2 |
| body_electrical | كهرباء الكابينة والأبواب | 5 | 5 |
| brakes | الفرامل | 13 | 13 |
| charging | دائرة الشحن | 5 | 5 |
| clutch | الدبرياج | 4 | 4 |
| cooling | دائرة التبريد | 9 | 9 |
| electrical | كهرباء السيارة | 7 | 7 |
| engine_management | إدارة المحرك والحساسات | 7 | 7 |
| engine_mechanical | ميكانيكا المحرك | 7 | 7 |
| exhaust | دائرة العادم | 3 | 3 |
| fuel_system | دائرة الوقود | 7 | 6 |
| hvac | التكييف | 1 | 1 |
| ignition | دائرة الإشعال | 3 | 3 |
| instrumentation | لوحة العدادات | 1 | 1 |
| lighting | الإضاءة | 2 | 2 |
| lubrication | دائرة التزييت | 2 | 1 |
| starting | دائرة بدء التشغيل | 4 | 4 |
| steering | التوجيه | 2 | 2 |
| suspension | العفشة | 1 | 1 |
| transmission | ناقل الحركة | 11 | 11 |
| wheels | العجل والإطارات | 3 | 3 |

Defined but unused by the current 220 symptoms: `['CAUSE_FUEL_SYSTEM_LEAK', 'CAUSE_OIL_PRESSURE_LOSS']`. Kept because the conversational layer will reach them through follow-up answers, not through the opening symptom.

## 8. What Phase 1 Contributed

| Contribution | Value |
|---|---|
| Canonical Egyptian-Arabic symptom strings reused | 220 |
| Cause mappings the old labels happen to agree with | 318 of 1273 (25.0%) |
| Phase 1 rows whose diagnosis was rejected as implausible | 1205 |

Agreement is *recorded*, not relied on: a cause is in this KB because the domain rule puts it there, and the old label agreeing is a coincidence worth noting rather than evidence.

## 9. Artefacts

| File | Contents |
|---|---|
| `data/knowledge/symptoms_inventory.xlsx` | Canonical symptom inventory with stable IDs and provenance |
| `data/knowledge/automotive_diagnostic_kb.json` | Full nested knowledge base |
| `data/knowledge/automotive_diagnostic_kb.xlsx` | Flattened KB for spreadsheet review |
| `data/knowledge/automotive_diagnostic_kb.parquet` | Flattened KB, Parquet (if pyarrow is available) |
| `data/knowledge/symptom_aliases.json` | Symptom concept and component alias groups |
| `data/knowledge/mechanic_review_queue.xlsx` | Mechanic review queue, P0 first, with blank Approved / Notes columns |
| `data/knowledge/kb_validation.json` | Machine-readable validation output |

## 10. Status

### `READY_FOR_MECHANIC_REVIEW`

Every canonical symptom has a differential, discriminating questions, checks with safety flags, a routed service type and a safety level. Structural validation and contradiction checks pass.

This is **not** production-ready. No entry has been validated by a qualified mechanic, and the safety-critical entries (49 at P0) must be signed off before any of this reaches a user.
