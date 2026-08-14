# Knowledge Base Changelog

KB version: `2.5.0` · phase `2.5` · approval status `UNVALIDATED_BY_MECHANIC`

Every knowledge change is recorded here with the rule or test that motivated it. Nothing in the KB changes silently.

## Phase 2.5 — validation, safety hardening, review workflow

### cause ontology

**CAUSE_BATTERY_TERMINALS**

- old: `component = 'battery'`
- new: `component = 'battery_terminals'`
- reason: Terminals are a connection, not the battery. Tagging both as 'battery' made two distinct causes look like the same answer offered twice in every starting differential.
- motivated by: `review.review_causes → CAUSE_COMPONENT_DUPLICATE`

### cause ranking

**COOL_TRANSMISSION_HEAT_CABIN**

- old: `CAUSE_EXHAUST_LEAK = possible`
- new: `CAUSE_EXHAUST_LEAK = common`
- reason: Heat rising near the gear lever is more often a loose or missing exhaust heat shield than a blocked transmission cooler, and the exhaust route carries a carbon-monoxide risk that must not sit in the tail of the differential.
- motivated by: `review.review_causes ranking audit`

### classification

**SYM0011 «البطارية مابتستحملش تشغيل الكاسيت ربع ساعة وبتنام»**

- old: `profile = ELE_FLICKER_WITH_LOAD (family electrical)`
- new: `profile = CHG_BATTERY_DRAIN (family battery_charging)`
- reason: A battery going flat while the stereo runs is a drain problem, not a flickering lamp. The bare cue «الكاسيت» outranked the drain cues and sent the driver down an alternator-ripple differential.
- motivated by: `Phase 2.5 cause-ranking audit; anti_cues added to ELE_FLICKER_WITH_LOAD; test_battery_drain_not_flicker`

### coverage

**red_flags.py (new)**

- old: `no red-flag layer`
- new: `12 red flags with aliases, severity, stop_driving, action code`
- reason: The inventory contains no fuel-smell, oil-pressure, steering-lock or wheel-detachment symptom, yet drivers volunteer them as asides. Without this layer «العربية بتنتش وفي ريحة بنزين» would have been answered with spark-plug advice.
- motivated by: `red_flags.effective_safety; test_red_flag_overrides_primary_symptom`

**CAUSE_OIL_PRESSURE_LOSS, CAUSE_FUEL_SYSTEM_LEAK (new)**

- old: `absent from the cause ontology`
- new: `present, critical default, reachable via red flags`
- reason: Two of the most dangerous conditions a driver can describe had no representation in the KB at all.
- motivated by: `Phase 2.5 sections 10 and 12`

### diagnostic checks

**39 checks**

- old: `user_safe + free-text safety note only`
- new: `seven explicit hazard flags per check`
- reason: A validator can enforce 'hot engine access is never user_safe' only if the hazard is a field rather than a sentence buried in Arabic prose.
- motivated by: `validators → HAZARDOUS_CHECK_MARKED_SAFE, COLD_ENGINE_NOT_STATED`

**CHK_HEATER_OUTPUT, CHK_BRAKE_BOOSTER_TEST, CHK_CLUTCH_BITE_TEST, CHK_FUEL_CAP, CHK_ENGINE_OIL_LEVEL**

- old: `no safety note`
- new: `explicit Arabic safety note`
- reason: All five run the engine, move the vehicle or open the fuel filler, and were being offered as casual steps with nothing telling the user what to keep clear of.
- motivated by: `validators → ENGINE_RUNNING_CHECK_NO_NOTE; test_engine_running_checks_have_notes`

### question order

**BRK_GRINDING and 5 other brake profiles**

- old: `first question = Q_BRK_PAD_AGE (service history)`
- new: `first question = Q_SAFETY_BRAKING_EFFECTIVE`
- reason: Metal-on-metal braking opened by asking when the pads were last changed. The first thing to establish is whether the car still stops, which is also what separates a noise complaint from a loss of braking.
- motivated by: `review.review_questions → QUESTION_ORDER_SUBOPTIMAL; test_critical_entries_lead_with_safety_question`

**23 urgent and critical profiles**

- old: `opened with a differential question`
- new: `open with a safety question (Q_SAFETY_*)`
- reason: A car sitting in the red zone does not need to be asked whether it overheats in traffic before it is stopped. SAFETY ACTION > DIAGNOSTIC CURIOSITY, expressed in the knowledge rather than left to the caller.
- motivated by: `validators → CRITICAL_NOT_LED_BY_SAFETY_QUESTION`

### safety

**CHG_BELT_FAILURE_COMBO (SYM0167)**

- old: `actions = ACT_STOP_AND_TOW + ACT_MECHANIC_INSPECTION`
- new: `actions = ACT_STOP_AND_TOW + ACT_ROADSIDE_ASSIST`
- reason: The entry told the driver to stop the car and, in the next line, to take it to a mechanic. A broken accessory belt removes charging, steering assist and often the water pump, so the vehicle must not be driven anywhere.
- motivated by: `validators.detect_contradictions → STOP_DRIVING_SAYS_DRIVE; test_stop_driving_never_says_drive`

### safety level

**CAUSE_PISTON_RINGS**

- old: `default_safety_level = 'urgent'`
- new: `default_safety_level = 'attention'`
- reason: Worn rings are a wear and repair-cost condition, not a roadside hazard. The 'urgent' floor was escalating every blue-smoke entry and would have contributed to alert fatigue.
- motivated by: `review.review_safety over-escalation audit`

### safety messages

**10 urgent profiles (brakes, charging, drive loss)**

- old: `safety_codes = ()`
- new: `BRAKE_PERFORMANCE_REDUCED / CHARGING_FAILURE_LIMITED_RANGE / DRIVE_LOSS_RISK`
- reason: Urgent entries carried no message template, so the assistant would have had to improvise wording on exactly the entries where improvised wording is most dangerous.
- motivated by: `review.review_safety → SAFETY_MESSAGE_MISSING`

### service routing

**SERVICE_TYPES**

- old: `6 categories (mechanic … diagnostic_center)`
- new: `10 categories incl. brake_specialist, towing, roadside_assistance, emergency_services`
- reason: A stop-driving entry had nowhere to route that was not a workshop the driver has to reach under their own power.
- motivated by: `validators → STOP_DRIVING_WITHOUT_RECOVERY`

## Phase 2 — initial knowledge build

Baseline. 220 symptoms, 101 causes, 56 clinical profiles, built from the Phase 1 symptom inventory only; the Phase 1 `Diagnosis` and `How to Fix the Problem` columns were never used as ground truth. See `KB_BUILD_REPORT.md`.

## Policy

- No entry has been approved by a qualified mechanic.
- `AUTO_VALIDATED` means no automated rule objected. It is not an approval.
- Approval states live in `mechanic_validation_workbook.xlsx` and default to `UNREVIEWED`.

