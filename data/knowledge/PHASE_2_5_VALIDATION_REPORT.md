# Phase 2.5 — Knowledge Validation & Safety Hardening Report

Generated: `2026-08-14T11:51:08.159390+00:00`  
KB version: `2.5.0` · schema `2.5` · phase `2.5`  
Approval status: **`UNVALIDATED_BY_MECHANIC`**

> This phase did not invent automotive knowledge. It challenged the Phase 2 KB, hardened its safety behaviour and prepared it for a mechanic. **No entry here is mechanic-approved.**

## 1. Review Scope

| Metric | Value |
|---|---|
| Entries in KB | 220 |
| Critical entries reviewed | 14 |
| stop_driving entries reviewed | 14 |
| P0 entries reviewed | 49 |
| Entries with a structured review record | 220 |
| Entries requiring mechanic confirmation | 220 |
| Entries auto-approved | 0 |

## 2. Findings and Fixes

| Category | Found | Fixed | Evidence |
|---|---|---|---|
| Stop-driving contradictions | 1 | 1 | STOP_DRIVING_SAYS_DRIVE on SYM0167 — now a build-blocking rule |
| Unsafe / under-documented checks | 5 | 5 | 5 engine-running or fuel-access checks had no safety note |
| Missing safety messages | 10 | 10 | 10 urgent profiles carried no message template |
| Question-order defects | 24 | 24 | 23 urgent/critical profiles + BRK_GRINDING led with curiosity |
| Cause-ranking issues | 3 | 3 | exhaust-leak rank, terminals component tag, piston-ring floor |
| Classification defects | 1 | 1 | SYM0011 routed to a flicker profile instead of battery drain |
| Service-routing gaps | 1 | 1 | no non-driving route existed for stop-driving entries |
| Coverage gaps closed | 2 | 2 | oil-pressure and fuel-leak causes plus a 12-flag red-flag layer |

Total recorded knowledge changes: **13** (see `KB_CHANGELOG.md`).

## 3. Safety Model After Hardening

| safety_level | Entries | stop_driving |
|---|---|---|
| critical | 14 | 14 |
| urgent | 82 | 0 |
| attention | 114 | 0 |
| normal | 10 | 0 |

`critical` and `stop_driving` are equivalent by validation: an entry can never tell the driver that the situation is critical while also letting them drive on.

**Safety message templates**

| Code | Level | stop_driving |
|---|---|---|
| BELT_FAILURE_COMBO | critical | True |
| BRAKE_FLUID_LEAK | critical | True |
| BRAKE_PEDAL_TO_FLOOR | critical | True |
| ELECTRICAL_BURNING | critical | True |
| FUEL_SMELL | critical | True |
| OIL_PRESSURE_LOSS | critical | True |
| OVERHEATING_RED_ZONE | critical | True |
| SMOKE_FROM_BONNET | critical | True |
| WHEEL_INSTABILITY | critical | True |
| BRAKE_HARD_PEDAL | urgent | False |
| BRAKE_METAL_CONTACT | urgent | False |
| BRAKE_PERFORMANCE_REDUCED | urgent | False |
| BURNING_SMELL | urgent | False |
| CHARGING_FAILURE_LIMITED_RANGE | urgent | False |
| DRIVE_LOSS_RISK | urgent | False |
| OVERHEATING_GENERAL | urgent | False |
| STALL_WHILE_DRIVING | urgent | False |
| STEERING_ASSIST_LOSS | urgent | False |
| TRANSMISSION_OVERHEAT | urgent | False |
| WHITE_SMOKE_COOLANT | urgent | False |
| WARNING_LAMP_DIAGNOSTIC | attention | False |

## 4. Red Flags

Matched over the driver's whole utterance, independently of the symptom classifier. `effective_safety = max(primary, red flag)`.

| red_flag_id | Severity | stop | Immediate action | Arabic |
|---|---|---|---|---|
| RF_ACTIVE_FIRE | critical | True | ACT_EVACUATE_AND_CALL | لهب أو حريق في العربية |
| RF_BRAKE_FAILURE | critical | True | ACT_STOP_AND_TOW | الفرامل مش ماسكة |
| RF_BRAKE_FLUID_LOSS | critical | True | ACT_STOP_AND_TOW | فقد زيت فرامل |
| RF_ELECTRICAL_BURNING | critical | True | ACT_EVACUATE_AND_CALL | ريحة كهربا محروقة |
| RF_ENGINE_BAY_SMOKE | critical | True | ACT_EVACUATE_AND_CALL | دخان من تحت الكبوت |
| RF_FUEL_SMELL | critical | True | ACT_EVACUATE_AND_CALL | ريحة بنزين قوية |
| RF_OIL_PRESSURE_LAMP | critical | True | ACT_STOP_AND_TOW | لمبة ضغط الزيت الحمرا منورة |
| RF_STEERING_LOCK | critical | True | ACT_STOP_AND_TOW | الدركسيون اتقفل أو فقدت التحكم |
| RF_TEMP_RED_ZONE | critical | True | ACT_STOP_AND_COOL | مؤشر الحرارة في المنطقة الحمرا |
| RF_WHEEL_INSTABILITY | critical | True | ACT_STOP_AND_TOW | العجلة بتتهز بعنف أو صوت خبط شديد |
| RF_BURNING_SMELL | urgent | False | ACT_ROADSIDE_ASSIST | ريحة شياط |
| RF_STALL_IN_TRAFFIC | urgent | False | ACT_ROADSIDE_ASSIST | المحرك بيفصل وأنا ماشي |

Worked example — a red flag mentioned as an aside to a routine complaint:

```
utterance : العربية بتنتش وفي ريحة بنزين
primary   : ENG_MISFIRE → attention, stop_driving = false
red flag  : RF_FUEL_SMELL → critical, stop_driving = true
effective : critical, stop_driving = true, ACT_EVACUATE_AND_CALL
```

## 5. Diagnostic Check Safety

| Metric | Value |
|---|---|
| Checks in bank | 39 |
| Marked workshop-only (user_safe = false) | 10 |
| Requiring hot-engine access | 3 |
| Cold-engine-only (coolant, oil, discs, vacuum) | 6 |
| Requiring the engine to run | 10 |
| Requiring vehicle lifting | 1 |
| Requiring brake disassembly | 1 |
| Requiring fuel-system access | 2 |

Enforced rules: hot-engine access, vehicle lifting and brake disassembly can never be `user_safe`; opening the fuel system with the engine running can never be `user_safe`; every engine-running check must carry an Arabic safety note; every cold-engine-only check must say «بارد» in Arabic.

| Hot / lifting / disassembly check | user_safe | Hazards |
|---|---|---|
| CHK_FAN_OPERATION | False | requires_engine_running, requires_hot_engine_access |
| CHK_WHEEL_HEAT_SMELL | False | requires_hot_engine_access |
| CHK_ATF_LEVEL | False | requires_engine_running, requires_hot_engine_access |
| CHK_BRAKE_INSPECTION_WORKSHOP | False | requires_vehicle_lifting, requires_brake_disassembly |

## 6. Automated Review Verdicts

| Status | Entries | Meaning |
|---|---|---|
| SAFETY_REVIEW_REQUIRED | 0 | A safety or check rule failed — blocks the build |
| STRUCTURAL_ERROR | 0 | A cause, question or routing rule failed — blocks the build |
| MECHANIC_CONFIRMATION_REQUIRED | 96 | Urgent, critical or stop-driving — never auto-validated |
| PLAUSIBLE_NEEDS_MECHANIC | 47 | Passes, with notes a mechanic should read |
| AUTO_VALIDATED | 77 | No rule objected — still not an approval |

**Outstanding advisory notes** (non-blocking, for the mechanic)

| Issue code | Entries |
|---|---|
| CAUSE_COMPONENT_DUPLICATE | 55 |
| CAUSE_RANKING_WIDE | 36 |
| CAUSE_RANKING_FLAT | 6 |

## 7. Service Routing

| Route | Arabic | Entries |
|---|---|---|
| mechanic | ميكانيكي | 177 |
| auto_electrician | كهربائي سيارات | 79 |
| transmission_specialist | فني فتيس / أوتوماتيك | 53 |
| brake_specialist | فني فرامل | 50 |
| diagnostic_center | مركز فحص بالكمبيوتر (OBD) | 43 |
| roadside_assistance | مساعدة على الطريق | 18 |
| towing | ونش / سطحة | 14 |
| tire_shop | فني إطارات وميزان | 10 |
| ac_technician | فني تكييف سيارات | 7 |

Every `stop_driving` entry routes to towing, roadside assistance or emergency services, and none of them carries an action with mobility `drive_ok`.

## 8. What Still Needs a Human

| Queue | Entries | Why |
|---|---|---|
| P0 | 49 | Safety-critical: stop-driving rules, brake and overheating wording |
| P1 | 91 | Ambiguous classification, urgent level or wide differential |
| P2 | 75 | Routine curation review |
| P3 | 5 | Low risk, narrow differential |

**220 of 220 entries require mechanic confirmation — every entry in the KB.** The automated pass narrows *where to look first*; it does not replace review.

## 9. Readiness

### `READY_FOR_MECHANIC_VALIDATION`

Zero blocking safety or structural issues. Every critical entry leads with a safety question, routes to a non-driving service and carries a message template. Hazardous checks are flagged and cannot be presented as casual DIY steps. Red flags override lower-risk primary symptoms. Benign accessory faults are not escalated.

This is **not** production readiness and **not** mechanic approval. The workbook at `data/knowledge/mechanic_validation_workbook.xlsx` is the next step, starting with the 49 P0 entries and the 14 stop-driving rules.

