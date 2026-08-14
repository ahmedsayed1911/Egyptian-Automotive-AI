# Automotive Fault Dataset — Phase 1 Audit Report

Generated: `2026-08-14T00:24:37.785755+00:00`  
Source workbook: `بيانات_أعطال_السيارات_بالعامية.xlsx` (sheet `Sheet1`)  
SHA-256: `5b669d209b837cbb0b606ccc9430dbed58ba3d53918321095a8483704a5dbaf6`  
Source unchanged after run: **True**

> This report is produced entirely by deterministic, rule-based checks (`src/data_quality/`). No LLM, no paid API and no embedding model was used. Every count below is reproducible by re-running the CLI.

## 0. Headline

| Question | Answer |
|---|---|
| Is the dataset usable for RAG as-is? | **NEEDS_MAJOR_REWORK** |
| How was it produced? | **SYNTHETIC_CARTESIAN_COMBINATION** |
| Rows whose repair does not address its own diagnosis | 4,762 (47.62%) |
| Rows whose diagnosis cannot explain the symptom | 1,205 (12.05%) |
| Rows passing every automated check | 4,648 (46.48%) |

## 1. Dataset Overview

| Metric | Value |
|---|---|
| Rows | 10,000 |
| Columns | 5 |
| Column names | `Car Name`, `Problem Description`, `Diagnosis`, `How to Fix the Problem`, `Service Type` |
| Unique cars | 810 |
| Unique problem descriptions | 220 |
| Unique diagnoses | 22 |
| Unique solutions | 22 |
| Unique service types | 2 |

**Declared dtypes (as read by pandas)**

| Column | dtype |
|---|---|
| Car Name | object |
| Problem Description | object |
| Diagnosis | object |
| How to Fix the Problem | object |
| Service Type | object |

## 2. Missing Data

Counts are read from the **raw** cells before whitespace normalization, so whitespace-only cells cannot hide as content.

| Column | null | empty string | whitespace-only | effectively missing | % | corrupted chars | unique values |
|---|---|---|---|---|---|---|---|
| Car Name | 0 | 0 | 0 | 0 | 0.0% | 0 | 810 |
| Problem Description | 0 | 0 | 0 | 0 | 0.0% | 0 | 220 |
| Diagnosis | 0 | 0 | 0 | 0 | 0.0% | 0 | 22 |
| How to Fix the Problem | 0 | 0 | 0 | 0 | 0.0% | 0 | 22 |
| Service Type | 0 | 0 | 0 | 0 | 0.0% | 0 | 2 |

## 3. Duplicate Analysis

| Duplicate type | Rows | Share |
|---|---|---|
| Exact duplicates (identical across all 5 columns, first occurrence excluded) | 9 | 0.09% |
| Normalized duplicates (identical after Arabic normalization) | 9 | 0.09% |
| Duplicates visible only after normalization | 0 | 0.00% |
| Rows sharing a problem description with another row | 10,000 | 100.00% |
| Largest identical-row group | 2 | — |

Repeated *problem descriptions* are **not** treated as deletable duplicates: one symptom can legitimately carry several causes. They are analysed as conflict groups in section 8 instead.

## 4. Problem Description Analysis

220 distinct problem descriptions back 10,000 rows — **45.45 rows per distinct symptom text** on average.

| Most frequent problem description | records | share |
|---|---|---|
| البطارية بتنام مني بسرعة ومش مكملة يومين | 108 | 1.08% |
| البطارية مابتجمعش شحن وبتخلص قوام | 104 | 1.04% |
| شحن البطارية بيسقط فجأة والعربية مابتلقطش | 103 | 1.03% |
| الدينامو مش بيشحن كويس والبطارية بتخلص بسرعة | 101 | 1.01% |
| العربية قطعت مرش ومش بتلقط دارة | 101 | 1.01% |
| الشحن بتاع البطارية بيهرب ومش بتقعد خالص | 99 | 0.99% |
| العربية عطلانة ومش عايزة تدور نهائي | 99 | 0.99% |
| كل يوم الصبح لازم أخد وصلة عشان البطارية بتكون نامت | 96 | 0.96% |
| المرش بيدور ببطء بس العربية مش بتلقط دارة | 95 | 0.95% |
| العربية مش عايزة تدور خالص ومبتنطقش | 94 | 0.94% |
| باجي أدور الصبح العربية مابتجمعش ومبتدورش | 93 | 0.93% |
| العربية مكلبشة ومش راضية تنطق بالدوران | 93 | 0.93% |
| كل ما أسيب العربية كام ساعة آجي أدور ألاقي البطارية نامت | 92 | 0.92% |
| بأدور العربية بالمنفلة أو بالمفتاح ومفيش أي استجابة | 90 | 0.90% |
| المفتاح بيلف على الفاضي والعربية مش راضية تقوم | 88 | 0.88% |

**Symptom families detected by the ontology**

| Symptom family | records | share |
|---|---|---|
| starting_charging | 2,688 | 26.88% |
| brakes | 2,051 | 20.51% |
| transmission | 1,774 | 17.74% |
| engine_performance | 1,203 | 12.03% |
| lighting_dashboard | 1,124 | 11.24% |
| body_electrical_windows | 409 | 4.09% |
| exhaust_emissions | 395 | 3.95% |
| cooling_overheating | 356 | 3.56% |

## 5. Diagnosis Analysis

**22 distinct diagnoses across 10,000 rows** (454.55 rows per diagnosis).

| Diagnosis | records | share |
|---|---|---|
| البطارية نامت وماتت خالص ومابتجمعش شحن | 965 | 9.65% |
| الدينامو بايظ ومش بيشحن البطارية | 892 | 8.92% |
| المرش باظ أو في مشكلة ومش بيلقط دارة | 501 | 5.01% |
| عيب في دورة الشحن والدينامو مش بيغذي العربية | 501 | 5.01% |
| كاتينة الموتور (سير الكاتينة) مقطوع أو بايظ | 437 | 4.37% |
| تيل الفرامل اتأكل وخلصان على الآخر | 433 | 4.33% |
| باظت مكنة أو موتور الإزاز الكهرباء | 428 | 4.28% |
| سلك سايب أو تالف في التوصيلات | 411 | 4.11% |
| زيت الفتيس لزوجته راحت وبقى تقيل ومليان شوائب | 411 | 4.11% |
| نقص حاد في زيت الفرامل (الباكم) | 411 | 4.11% |
| ضفيرة الكهرباء أو الأسلاك فيها قفلة وتالفة | 407 | 4.07% |
| تيل الفرامل خلصان ومحتاج يتغير فوراً | 406 | 4.06% |
| ماستر الفرامل العمومي باظ وبيهرب ضغط | 402 | 4.02% |
| الطنابير مقفعة أو ملووحة ومحتاجة مسح أو تغيير | 399 | 3.99% |
| البوجيهات اتأكلت وعايزة تتغير | 392 | 3.92% |
| تروس الفتيس اتأكلت وفيه بوش جوه الفتيس | 392 | 3.92% |
| سولينويد الفتيس (بلوف الفتيس) معلقة أو باظت | 384 | 3.84% |
| طلمبة البنزين فيها مشكلة أو ضعفت وبتموت | 380 | 3.80% |
| علبة البيئة (الشكمان) مكتومة ومسدودة | 377 | 3.77% |
| موبينة الإشعال (الموبينة) قطعت وخرجت عن الخدمة | 373 | 3.73% |
| ديسك وإسطوانة الفتيس (مجموعة الدبرياج) اتأكلت | 353 | 3.53% |
| نقص في زيت الفتيس عن المعدل الطبيعي | 345 | 3.45% |

**Component each diagnosis resolves to (ontology tagging)**

| Diagnosed component | records | share |
|---|---|---|
| alternator | 1,393 | 13.93% |
| battery | 965 | 9.65% |
| brake_pads | 839 | 8.39% |
| wiring | 818 | 8.18% |
| transmission_oil | 756 | 7.56% |
| starter | 501 | 5.01% |
| timing_belt | 437 | 4.37% |
| window_motor | 428 | 4.28% |
| brake_fluid | 411 | 4.11% |
| brake_master | 402 | 4.02% |
| brake_discs | 399 | 3.99% |
| spark_plugs | 392 | 3.92% |
| transmission_gears | 392 | 3.92% |
| transmission_solenoid | 384 | 3.84% |
| fuel_pump | 380 | 3.80% |
| exhaust | 377 | 3.77% |
| ignition_coil | 373 | 3.73% |
| clutch | 353 | 3.53% |

## 6. Solution Analysis

**22 distinct solutions across 10,000 rows** (454.55 rows per solution).

| Solution | records | share |
|---|---|---|
| غير الدينامو واكشف على حالة البطارية وشوفها بتشحن ولا لاء | 940 | 9.40% |
| غير البطارية بواحدة جديدة واكشف على دورة الشحن والدينامو عشان متنامش تاني | 910 | 9.10% |
| اكشف على نظام الشحن وجرب كفاءة الدينامو بجهاز الأفوميتر | 537 | 5.37% |
| غير المارش أو اعمله عمرة (شربون وأوتوماتيك) عشان يلقط دارة | 482 | 4.82% |
| ربط على الروابط والوصلات السايبة وعزل السلوك كويس | 432 | 4.32% |
| غير قلب طلمبة البنزين أو غير الطلمبة كاملة | 432 | 4.32% |
| غير تيل الفرامل ونزل معاه طنابير جديدة عشان الفرامل تمسك صح | 424 | 4.24% |
| راجع على ضفيرة الكهرباء وصفي السلوك السايبة والملحومة غلط | 420 | 4.20% |
| غير الموبينة البايظة ونزل معاها طقم بوجيهات جديد | 419 | 4.19% |
| امسح الطنابير على المخرطة أو غيرها بطنابير جديدة لو رقيقة | 414 | 4.14% |
| زود زيت فرامل (باكم) نضيف واكشف لو في تسريب من الخراطيم | 409 | 4.09% |
| غير ماستر الفرامل العمومي وخد هواء من دورة الفرامل كلها | 402 | 4.02% |
| غير تيل الفرامل وامسح الطنابير عشان تروح الغربلة | 402 | 4.02% |
| اعمل صيانة كاملة للفتيس وغير الزيت واكشف على التروس جوه الورشة | 387 | 3.87% |
| غير موتور مكنة الإزاز الكهرباء عشان يرجع يفتح ويقفل سلاسة | 384 | 3.84% |
| غير ديسك وإسطوانة وبلية دبرياج (طقم الدبرياج بالكامل) | 383 | 3.83% |
| غير بلوف الفتيس (مجموعة السولينويد) عشان النقلات تظبط | 379 | 3.79% |
| غير علبة البيئة بواحدة جديدة أصلية عشان الموتور يتنفس صح | 378 | 3.78% |
| غير طقم بوجيهات جديد يكون نضيف ومناسب للعربية | 373 | 3.73% |
| نزل زيت الفتيس القديم وحط زيت جديد بالمواصفات المظبوطة | 371 | 3.71% |
| زود زيت الفتيس الناقص وشوف لو فيه أولسيه بيهرب زيت | 365 | 3.65% |
| غير سير الكاتينة فوراً قبل ما يقطع ويبوظ الصبابات | 357 | 3.57% |

## 7. Diagnosis ↔ Solution Pair Analysis

112 distinct (diagnosis, solution) pairs occur, out of 484 possible combinations (23.1% of the full Cartesian product).

**Most common pairs**

| Diagnosis | Solution | observed | expected if independent | obs/exp | verdict |
|---|---|---|---|---|---|
| الدينامو بايظ ومش بيشحن البطارية | غير الدينامو واكشف على حالة البطارية وشوفها بتشحن ولا لاء | 215 | 83.8 | 2.56 | CONSISTENT |
| البطارية نامت وماتت خالص ومابتجمعش شحن | غير البطارية بواحدة جديدة واكشف على دورة الشحن والدينامو عشان متنامش تاني | 213 | 87.8 | 2.43 | CONSISTENT |
| البطارية نامت وماتت خالص ومابتجمعش شحن | غير الدينامو واكشف على حالة البطارية وشوفها بتشحن ولا لاء | 210 | 90.7 | 2.32 | CONSISTENT |
| الدينامو بايظ ومش بيشحن البطارية | غير البطارية بواحدة جديدة واكشف على دورة الشحن والدينامو عشان متنامش تاني | 202 | 81.2 | 2.49 | CONSISTENT |
| البطارية نامت وماتت خالص ومابتجمعش شحن | اكشف على نظام الشحن وجرب كفاءة الدينامو بجهاز الأفوميتر | 149 | 51.8 | 2.88 | CONSISTENT |
| المرش باظ أو في مشكلة ومش بيلقط دارة | اكشف على نظام الشحن وجرب كفاءة الدينامو بجهاز الأفوميتر | 141 | 26.9 | 5.24 | PARTIAL_MISMATCH |
| عيب في دورة الشحن والدينامو مش بيغذي العربية | اكشف على نظام الشحن وجرب كفاءة الدينامو بجهاز الأفوميتر | 137 | 26.9 | 5.09 | CONSISTENT |
| عيب في دورة الشحن والدينامو مش بيغذي العربية | غير البطارية بواحدة جديدة واكشف على دورة الشحن والدينامو عشان متنامش تاني | 130 | 45.6 | 2.85 | CONSISTENT |
| عيب في دورة الشحن والدينامو مش بيغذي العربية | غير الدينامو واكشف على حالة البطارية وشوفها بتشحن ولا لاء | 127 | 47.1 | 2.70 | CONSISTENT |
| المرش باظ أو في مشكلة ومش بيلقط دارة | غير المارش أو اعمله عمرة (شربون وأوتوماتيك) عشان يلقط دارة | 126 | 24.1 | 5.22 | CONSISTENT |
| البطارية نامت وماتت خالص ومابتجمعش شحن | غير المارش أو اعمله عمرة (شربون وأوتوماتيك) عشان يلقط دارة | 125 | 46.5 | 2.69 | PARTIAL_MISMATCH |
| الدينامو بايظ ومش بيشحن البطارية | غير المارش أو اعمله عمرة (شربون وأوتوماتيك) عشان يلقط دارة | 124 | 43.0 | 2.88 | PARTIAL_MISMATCH |

**Automated consistency verdicts (row level)**

| diagnosis_solution_consistency | records | share |
|---|---|---|
| CONSISTENT | 5,238 | 52.38% |
| PARTIAL_MISMATCH | 2,522 | 25.22% |
| MISMATCH | 2,240 | 22.40% |

- `CONSISTENT` — the repair touches a part the diagnosis licenses.
- `PARTIAL_MISMATCH` — right system, wrong part (e.g. *low brake fluid* → *replace brake pads*).
- `MISMATCH` — the repair addresses an unrelated system (e.g. *dead battery* → *replace brake pads*).
- `UNKNOWN` — the ontology recognised no component on one side; deliberately not counted as either pass or fail.


**Highest-volume suspicious pairs**

| Diagnosis | Solution | rows | why flagged |
|---|---|---|---|
| كاتينة الموتور (سير الكاتينة) مقطوع أو بايظ | غير قلب طلمبة البنزين أو غير الطلمبة كاملة | 101 | unrelated systems: diagnosis=['timing_belt'] (['engine']) vs solution=['fuel_pump'] (['fuel_system']) |
| باظت مكنة أو موتور الإزاز الكهرباء | غير الدينامو واكشف على حالة البطارية وشوفها بتشحن ولا لاء | 99 | unrelated systems: diagnosis=['window_motor'] (['body_electrical']) vs solution=['alternator', 'battery'] (['starting_charging']) |
| ضفيرة الكهرباء أو الأسلاك فيها قفلة وتالفة | غير الدينامو واكشف على حالة البطارية وشوفها بتشحن ولا لاء | 93 | unrelated systems: diagnosis=['wiring'] (['electrical']) vs solution=['alternator', 'battery'] (['starting_charging']) |
| باظت مكنة أو موتور الإزاز الكهرباء | غير البطارية بواحدة جديدة واكشف على دورة الشحن والدينامو عشان متنامش تاني | 93 | unrelated systems: diagnosis=['window_motor'] (['body_electrical']) vs solution=['alternator', 'battery', 'charging_system'] (['starting_charging']) |
| كاتينة الموتور (سير الكاتينة) مقطوع أو بايظ | غير علبة البيئة بواحدة جديدة أصلية عشان الموتور يتنفس صح | 93 | unrelated systems: diagnosis=['timing_belt'] (['engine']) vs solution=['exhaust'] (['exhaust']) |
| البطارية نامت وماتت خالص ومابتجمعش شحن | غير موتور مكنة الإزاز الكهرباء عشان يرجع يفتح ويقفل سلاسة | 90 | unrelated systems: diagnosis=['battery'] (['starting_charging']) vs solution=['window_motor'] (['body_electrical']) |
| البوجيهات اتأكلت وعايزة تتغير | غير قلب طلمبة البنزين أو غير الطلمبة كاملة | 89 | unrelated systems: diagnosis=['spark_plugs'] (['ignition']) vs solution=['fuel_pump'] (['fuel_system']) |
| ضفيرة الكهرباء أو الأسلاك فيها قفلة وتالفة | غير البطارية بواحدة جديدة واكشف على دورة الشحن والدينامو عشان متنامش تاني | 88 | unrelated systems: diagnosis=['wiring'] (['electrical']) vs solution=['alternator', 'battery', 'charging_system'] (['starting_charging']) |
| طلمبة البنزين فيها مشكلة أو ضعفت وبتموت | غير الموبينة البايظة ونزل معاها طقم بوجيهات جديد | 88 | unrelated systems: diagnosis=['fuel_pump'] (['fuel_system']) vs solution=['ignition_coil', 'spark_plugs'] (['ignition']) |
| كاتينة الموتور (سير الكاتينة) مقطوع أو بايظ | غير طقم بوجيهات جديد يكون نضيف ومناسب للعربية | 84 | unrelated systems: diagnosis=['timing_belt'] (['engine']) vs solution=['spark_plugs'] (['ignition']) |
| علبة البيئة (الشكمان) مكتومة ومسدودة | غير قلب طلمبة البنزين أو غير الطلمبة كاملة | 84 | unrelated systems: diagnosis=['exhaust'] (['exhaust']) vs solution=['fuel_pump'] (['fuel_system']) |
| طلمبة البنزين فيها مشكلة أو ضعفت وبتموت | غير طقم بوجيهات جديد يكون نضيف ومناسب للعربية | 81 | unrelated systems: diagnosis=['fuel_pump'] (['fuel_system']) vs solution=['spark_plugs'] (['ignition']) |

## 8. Conflict Analysis

| Conflict class | Groups | Rows |
|---|---|---|
| `MULTI_CAUSE_SYMPTOM` — one symptom, several *plausible* causes (kept as-is) | 152 | 6,224 |
| `LIKELY_DATA_ERROR` — the symptom also carries a diagnosis from a system that cannot produce it | 68 | 3,776 |
| Total conflict groups | 220 | — |

Multi-cause groups are **preserved**. A symptom such as *«العربية مش عايزة تدور»* legitimately maps to battery, starter, alternator or wiring; forcing it to one diagnosis would inject false confidence into the future assistant.

**Worst conflict groups**

| Problem | family | rows | distinct diagnoses | implausible | verdict |
|---|---|---|---|---|---|
| الكهرباء واصلة بس الموتور مش راضي يلقط ويدور | engine_performance | 75 | 7 | 7 | LIKELY_DATA_ERROR |
| لمبة التشيك منورة وبترعش وساعات بتثبت | lighting_dashboard | 51 | 5 | 5 | LIKELY_DATA_ERROR |
| الحرارة عالية جداً في الكابينة من تحت الفتيس | cooling_overheating | 46 | 5 | 5 | LIKELY_DATA_ERROR |
| كل ما أدور العربية لمبة التشيك إنجن تفضل قايدة | lighting_dashboard | 44 | 5 | 5 | LIKELY_DATA_ERROR |
| أدوس بنزين والموتور صوته يعلى بس العربية مابتتحركش من مكانها | engine_performance | 40 | 5 | 5 | LIKELY_DATA_ERROR |
| الموتور بيعرّق أر بي إم (RPM) عالي والفتيس مفيش حركة | engine_performance | 38 | 5 | 5 | LIKELY_DATA_ERROR |
| باجي أدوس دبرياج ألاقي العربية بطلت | transmission | 38 | 5 | 5 | LIKELY_DATA_ERROR |
| لمبة التشيك إنجن قايدة في التابلوه ومش راضية تطفي | lighting_dashboard | 35 | 5 | 5 | LIKELY_DATA_ERROR |

## 9. Service Type Analysis

| Service Type | records | share |
|---|---|---|
| ميكانيكي | 5,895 | 58.95% |
| كهربائي سيارات | 4,105 | 41.05% |

**Diagnosis ↔ Service Type agreement**

| service_type_consistency | records | share |
|---|---|---|
| SERVICE_TYPE_OK | 10,000 | 100.00% |

No row disagrees with its own diagnosis on service domain. Note what this does *not* prove: the label is derived from the same component the diagnosis names, so agreement here is expected even when the diagnosis itself is wrong for the symptom.


## 10. Problem ↔ Diagnosis Plausibility

This check asks the question the previous sections cannot: *can the diagnosed system physically produce the reported symptom?*

| problem_diagnosis_plausibility | records | share |
|---|---|---|
| PLAUSIBLE | 8,795 | 87.95% |
| IMPLAUSIBLE | 1,205 | 12.05% |

**Examples**

| record_id | Problem | Diagnosis | reason |
|---|---|---|---|
| R000006 | أدوس بنزين والموتور صوته يعلى بس العربية مابتتحركش من مكانها | زيت الفتيس لزوجته راحت وبقى تقيل ومليان شوائب | symptom family 'engine_performance' expects ['air_intake', 'engine', 'engine_management', 'exhaust', 'fuel_system', 'ignition'] but diagnosis points at ['transmission'] (['transmission_oil']) |
| R000010 | الإزاز بيطلع حتة ويعلق ولازم أرفعه بإيدي | البطارية نامت وماتت خالص ومابتجمعش شحن | symptom family 'body_electrical_windows' expects ['body_electrical', 'electrical'] but diagnosis points at ['starting_charging'] (['battery']) |
| R000014 | مؤشر الحرارة دخل في المنطقة الحمراء | البوجيهات اتأكلت وعايزة تتغير | symptom family 'cooling_overheating' expects ['cooling', 'engine'] but diagnosis points at ['ignition'] (['spark_plugs']) |
| R000019 | لمبة التشيك إنجن قايدة في التابلوه ومش راضية تطفي | كاتينة الموتور (سير الكاتينة) مقطوع أو بايظ | symptom family 'lighting_dashboard' expects ['electrical', 'instrumentation', 'lighting', 'starting_charging'] but diagnosis points at ['engine'] (['timing_belt']) |
| R000032 | مية الرادياتير بتنقص والعربية بتسخن نار | طلمبة البنزين فيها مشكلة أو ضعفت وبتموت | symptom family 'cooling_overheating' expects ['cooling', 'engine'] but diagnosis points at ['fuel_system'] (['fuel_pump']) |
| R000043 | الكهرباء واصلة بس الموتور مش راضي يلقط ويدور | عيب في دورة الشحن والدينامو مش بيغذي العربية | symptom family 'engine_performance' expects ['air_intake', 'engine', 'engine_management', 'exhaust', 'fuel_system', 'ignition'] but diagnosis points at ['starting_charging'] (['alternator', 'charging_system']) |
| R000044 | لمبة التشيك إنجن قايدة في التابلوه ومش راضية تطفي | كاتينة الموتور (سير الكاتينة) مقطوع أو بايظ | symptom family 'lighting_dashboard' expects ['electrical', 'instrumentation', 'lighting', 'starting_charging'] but diagnosis points at ['engine'] (['timing_belt']) |
| R000051 | الكهرباء واصلة بس الموتور مش راضي يلقط ويدور | عيب في دورة الشحن والدينامو مش بيغذي العربية | symptom family 'engine_performance' expects ['air_intake', 'engine', 'engine_management', 'exhaust', 'fuel_system', 'ignition'] but diagnosis points at ['starting_charging'] (['alternator', 'charging_system']) |

## 11. Safety-Critical Records

Provisional triage only — no user-facing advice is generated in Phase 1.

| safety_level | records | share |
|---|---|---|
| attention | 6,813 | 68.13% |
| critical | 2,953 | 29.53% |
| normal | 234 | 2.34% |

**Safety categories detected**

| category | records | share |
|---|---|---|
| brakes | 2,051 | 20.51% |
| smoke | 438 | 4.38% |
| electrical_burning | 407 | 4.07% |
| overheating | 323 | 3.23% |
| loss_of_braking | 316 | 3.16% |
| severe_overheating | 118 | 1.18% |
| engine_fire | 86 | 0.86% |
| steering_failure | 58 | 0.58% |
| burning_smell | 41 | 0.41% |

## 12. Dataset Generation Pattern Analysis

The question is whether these records were *observed* in a workshop or *assembled* by a generator. Five independent probes:

| Probe | Measurement | What it implies |
|---|---|---|
| Vocabulary compression | 22 diagnoses / 22 solutions / 220 problems back 10,000 rows | A curated log has a long tail of one-off wordings; this has none. |
| Cartesian coverage (Diagnosis × Solution) | 112 of 484 (23.1%) | Pairs are drawn from a pool rather than observed together. |
| **Repair-correctness permutation test** | observed 52.4% vs 51.2% when repairs are reshuffled within the same symptom (+1.15 pts, z = 3.149, 1000 permutations) | The decisive probe: the real pairing is barely better than random re-pairing. |
| Solutions attached per diagnosis | 5.09 | Real records converge on 1–2 canonical repairs per diagnosis. |
| χ² independence, within symptom families | 3 of 8 families fail to reject independence at 99.9% | Inside those families the two columns are randomly combined. |
| Normalized mutual information (Diagnosis, Solution), global | 0.4642 (MI = 1.4133 nats); χ² = 33326.2 vs 99.9% critical 538.5 at 441 dof | Non-zero globally — but this only reflects the family blocks the generator sampled within, which is why the within-family and permutation tests above are the ones that matter. |
| Cross-model reuse of pairs | up to 189 distinct car models per pair (median 78) | The same fault/repair text is stamped across unrelated makes. |
| Problem → Diagnosis NMI | 0.4777 | How much the symptom constrains the label. |
| Car → Diagnosis NMI | 0.2858 | Inflated by sparsity (810 cars over 10,000 rows, ~12 rows each), so not evidence on its own — read the cross-model reuse row instead. |
| Templated problem skeletons | 220 skeletons; 85 cover half the rows | Sentence reuse after masking entity tokens. |

**Independence of Diagnosis and Solution, per symptom family**

| Symptom family | rows | unique Dx | unique Fix | NMI | χ² | dof | 99.9% critical | independent? |
|---|---|---|---|---|---|---|---|---|
| starting_charging | 2,688 | 7 | 7 | 0.1108 | 914.4 | 36 | 68.1 | no |
| brakes | 2,051 | 5 | 5 | 0.0017 | 11.3 | 16 | 39.4 | **yes** |
| transmission | 1,774 | 10 | 10 | 0.0689 | 2899.9 | 81 | 126.1 | no |
| engine_performance | 1,203 | 17 | 17 | 0.2590 | 3408.3 | 256 | 331.7 | no |
| lighting_dashboard | 1,124 | 12 | 12 | 0.2499 | 1512.2 | 121 | 174.9 | no |
| body_electrical_windows | 409 | 5 | 5 | 0.0105 | 13.6 | 16 | 39.4 | **yes** |
| exhaust_emissions | 395 | 5 | 5 | 0.0133 | 16.3 | 16 | 39.4 | **yes** |
| cooling_overheating | 356 | 10 | 10 | 0.2225 | 506.1 | 81 | 126.1 | no |

**Verdict: `SYNTHETIC_CARTESIAN_COMBINATION`**

- 22 distinct diagnoses back 10,000 rows (455 rows per diagnosis) - a curated workshop log would show a long tail of one-off wordings.
- 112 of 484 possible diagnosis/solution combinations occur (23.1%).
- Repair-correctness permutation test: 52.4% of rows have a repair that addresses their own diagnosis, versus 51.2% when repairs are reshuffled at random within the same symptom (1000 permutations, seed 20260814). The real data beats random re-pairing by only 1.15 percentage points. The real pairing is indistinguishable in magnitude from randomly re-pairing repairs within the same symptom: the Solution column carries essentially no information about the Diagnosis it sits next to.
- 3 of 8 symptom families fail to reject independence between Diagnosis and Solution at 99.9% (['brakes', 'body_electrical_windows', 'exhaust_emissions']): inside those families the two columns were combined at random.
- Each diagnosis is attached to 5.1 different solutions on average. Real fault records converge on one or two canonical repairs per diagnosis.
- A single diagnosis/solution pair is attached to up to 189 distinct car models (median 78), i.e. the fault text is independent of the vehicle it is filed under.

## 12b. Label Vocabulary Coverage

Some rows cannot be repaired by cleaning because no correct label exists anywhere in the file. This table shows, per symptom family, which subsystems the diagnosis vocabulary is simply missing.

| Symptom family | rows | distinct problems | diagnoses used | implausible rows | % | missing subsystems |
|---|---|---|---|---|---|---|
| starting_charging | 2,688 | 37 | 7 | 184 | 6.85% | — |
| brakes | 2,051 | 50 | 5 | 0 | 0.0% | — |
| transmission | 1,774 | 47 | 10 | 38 | 2.14% | — |
| engine_performance | 1,203 | 30 | 17 | 178 | 14.8% | air_intake, engine_management |
| lighting_dashboard | 1,124 | 27 | 12 | 342 | 30.43% | instrumentation, lighting |
| body_electrical_windows | 409 | 10 | 5 | 175 | 42.79% | — |
| exhaust_emissions | 395 | 10 | 5 | 0 | 0.0% | — |
| cooling_overheating | 356 | 9 | 10 | 288 | 80.9% | cooling |

Subsystems that are **never diagnosed anywhere in the dataset**: `['air_intake', 'cooling', 'engine_management', 'hvac', 'instrumentation', 'lighting', 'steering', 'suspension', 'wheels']`.


## 13. Quality Distribution

| quality_status | records | share |
|---|---|---|
| GOOD | 4,648 | 46.48% |
| REVIEW | 4,730 | 47.30% |
| HIGH_RISK | 622 | 6.22% |

Score: mean **76.55**, median **75.0**, range **0–100**. 7,005 rows carry at least one issue code.

**Issue codes**

| issue_code | records | share |
|---|---|---|
| CONFLICTING_LABELS_FOR_SAME_SYMPTOM | 3,776 | 37.76% |
| DIAGNOSIS_SOLUTION_PARTIAL_MISMATCH | 2,522 | 25.22% |
| DIAGNOSIS_SOLUTION_MISMATCH | 2,240 | 22.40% |
| PROBLEM_DIAGNOSIS_IMPLAUSIBLE | 1,205 | 12.05% |
| EXACT_DUPLICATE | 9 | 0.09% |

No row was deleted. `REVIEW` and `HIGH_RISK` records remain in the cleaned dataset with their flags attached.

## 14. Visualizations

### Diagnosis Distribution

![diagnosis_distribution](figures/diagnosis_distribution.png)

### Solution Distribution

![solution_distribution](figures/solution_distribution.png)

### Service Type Distribution

![service_type_distribution](figures/service_type_distribution.png)

### Top Problem Descriptions

![top_problem_descriptions](figures/top_problem_descriptions.png)

### Quality Score Distribution

![quality_score_distribution](figures/quality_score_distribution.png)

### Diagnosis Solution Heatmap

![diagnosis_solution_heatmap](figures/diagnosis_solution_heatmap.png)

### Consistency Breakdown

![consistency_breakdown](figures/consistency_breakdown.png)

### Safety Distribution

![safety_distribution](figures/safety_distribution.png)

## 15. Artefacts

| File | Contents |
|---|---|
| `data/processed/automotive_faults_cleaned.xlsx` | Cleaned dataset, all rows kept, flags attached |
| `data/processed/automotive_faults_cleaned.csv` | Same, UTF-8-BOM CSV (Excel-safe Arabic) |
| `data/processed/automotive_faults_cleaned.parquet` | Same, Parquet (if pyarrow is available) |
| `data/reports/manual_review.xlsx` | Flagged rows only, highest risk first |
| `data/reports/conflict_groups.xlsx` | Symptom groups with conflicting labels |
| `data/reports/audit_statistics.json` | Every statistic in this report, machine-readable |
| `data/raw/SOURCE_MANIFEST.json` | Provenance + SHA-256 of the untouched source workbook |

## 16. Recommendation

### `NEEDS_MAJOR_REWORK`

**Blocking evidence**

- Rows whose repair addresses their own diagnosis: 52.4%. Reshuffling repairs at random within the same symptom scores 51.2% — a difference of only 1.15 percentage points (1000 permutations). The Diagnosis and Solution columns were combined, not observed together.
- Whole subsystems are absent from the diagnosis vocabulary: cooling_overheating (356 rows) has no diagnosis for ['cooling']; engine_performance (1,203 rows) has no diagnosis for ['air_intake', 'engine_management']; lighting_dashboard (1,124 rows) has no diagnosis for ['instrumentation', 'lighting']. Systems never diagnosed anywhere in the file: ['air_intake', 'cooling', 'engine_management', 'hvac', 'instrumentation', 'lighting', 'steering', 'suspension', 'wheels'].
- 47.6% of rows pair a diagnosis with a repair that does not address it.
- Only 22 distinct diagnoses and 22 distinct solutions exist for 220 distinct symptoms.

The problem is not noise that cleaning can remove — it is the *structure* of the labels.

1. **The labels were combined, not observed.** 52.4% of rows have a repair that addresses their own diagnosis. Reshuffling the Solution column at random *within each symptom* scores 51.2% — the real data beats chance by 1.15 percentage points over 1000 permutations. A record therefore carries essentially no evidence that its repair fixes its diagnosis.
2. **The label vocabulary is too small to be correct.** 22 diagnoses and 22 solutions cannot cover 220 distinct symptoms; whole fault families have no correct label available anywhere in the file.
3. **The damage is measured, not assumed.** 4,762 rows pair a diagnosis with a repair that does not address it, and 1,205 rows diagnose a system that cannot produce the reported symptom.

Retrieval over this corpus would return fluent, confident and wrong answers — including on safety-critical brake and overheating symptoms. The symptom column is genuinely valuable Egyptian-Arabic phrasing and should be kept; the Diagnosis / Solution / Service Type columns need to be re-authored against the symptoms by a mechanic before any index is built.
