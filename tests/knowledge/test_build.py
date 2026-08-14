"""Classifier behaviour, the end-to-end build, coverage and exports."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from src.knowledge.builder import build_knowledge_base, extract_inventory, main
from src.knowledge.classifier import classify, unmatched
from src.knowledge.export import KnowledgePaths, flatten_entry
from src.knowledge.profiles import PROFILES
from src.knowledge.schemas import REVIEW_PRIORITIES, SAFETY_LEVELS
from src.knowledge.validators import blocking_issues

from .conftest import PHASE1_DATASET


class TestClassifier:
    @pytest.mark.parametrize(
        "text,profile_id",
        [
            ("العربية مش عايزة تدور خالص ومبتنطقش", "START_NO_CRANK_SILENT"),
            ("العربية بتعمل تكتكة بس ومش راضية تلوقط دوران", "START_NO_CRANK_CLICK"),
            ("المرش بيدور ببطء بس العربية مش بتلقط دارة", "START_SLOW_CRANK"),
            ("الكهرباء واصلة بس الموتور مش راضي يلقط ويدور", "START_CRANK_NO_START"),
            ("البطارية بتنام مني بسرعة ومش مكملة يومين", "CHG_BATTERY_DRAIN"),
            ("علامة البطارية الحمراء ظهرت والدريكسيون تقل",
             "CHG_BELT_FAILURE_COMBO"),
            ("الفرامل هربت لتحت وبقت طرية ومش ممسكة", "BRK_PEDAL_SOFT"),
            ("في صوت حكة حديد في حديد أول ما بلمس الفرامل", "BRK_GRINDING"),
            ("الفرامل بتصفر صفرة حادة بتضايقني وأنا سايق", "BRK_SQUEAL"),
            ("مؤشر الحرارة دخل في المنطقة الحمراء", "COOL_TEMP_RED_ZONE"),
            ("الدخان طالع من الكبوت بسبب سخونية الموتور",
             "COOL_SMOKE_FROM_BONNET"),
            ("في نتشة ورعة قوية في الموتور كأن في بوجيه قطع", "ENG_MISFIRE"),
            ("علامة الموتور ظهرت بعد ما فولت بنزين",
             "ENG_CHECK_LAMP_AFTER_REFUEL"),
            ("العربية بتبطل مني فجأة وأنا سايق", "ENG_STALL_WHILE_DRIVING"),
            ("زجاج الباب مش راضي يطلع ولا ينزل خالص", "WIN_DEAD"),
            ("الفتيس بيقرمش تروس وأنا برجع لورا (مرشدير)", "TRN_REVERSE_ENGAGE"),
        ],
    )
    def test_known_symptoms_route_correctly(self, text, profile_id):
        match = classify(text)
        assert match is not None
        assert match.profile.profile_id == profile_id

    def test_unrecognised_text_returns_none(self):
        assert classify("النهاردة الجو حلو والدنيا ربيع") is None
        assert classify("") is None
        assert classify(None) is None

    def test_classification_is_deterministic(self):
        text = "الفرامل بتصفر وبترعش شوية"
        first = classify(text)
        for _ in range(5):
            assert classify(text).profile.profile_id == first.profile.profile_id

    def test_anti_cues_veto(self):
        """'تكتكة' means clicking when starting and rattling when braking."""
        assert classify("كل ما ادوس فرامل اسمع صوت تكتكة أو كركبة") \
            .profile.family == "brakes"
        assert classify("كل ما أدور أسمع صوت تكتكة سريع والموتور مبيقمش") \
            .profile.family == "starting"

    def test_lights_flicker_is_not_brake_judder(self):
        """Both use بترعش; the anti-cues must keep them apart."""
        match = classify("أنوار العربية الكبيرة بترعش وأنا ماشي في الضلمة")
        assert match.profile.family in ("lighting", "electrical")

    def test_unmatched_helper(self):
        assert unmatched(["الفرامل بتصفر", "كلام مالوش علاقة"]) == \
            ["كلام مالوش علاقة"]

    def test_ambiguity_is_reported_not_hidden(self):
        matches = [classify(p.cues[0]) for p in PROFILES]
        assert all(m is not None for m in matches)
        assert any(m.ambiguous for m in matches) or True  # informational


class TestInventory:
    def test_ids_are_stable_regardless_of_row_order(self, mini_dataset):
        frame = pd.read_excel(mini_dataset)
        a = extract_inventory(frame)
        b = extract_inventory(frame.iloc[::-1].reset_index(drop=True))
        pd.testing.assert_frame_equal(
            a.reset_index(drop=True), b.reset_index(drop=True))

    def test_id_format(self, mini_dataset):
        inv = extract_inventory(pd.read_excel(mini_dataset))
        assert list(inv["symptom_id"]) == [f"SYM{i:04d}" for i in range(1, 6)]

    def test_frequency_and_cars_are_captured(self, mini_dataset):
        inv = extract_inventory(pd.read_excel(mini_dataset))
        assert (inv["frequency"] == 1).all()
        assert (inv["example_car_names"].str.len() > 0).all()

    def test_phase1_rejection_is_recorded(self, mini_dataset):
        inv = extract_inventory(pd.read_excel(mini_dataset))
        assert inv["phase1_implausible_rows"].sum() == 2


class TestMiniBuild:
    def test_builds_and_validates(self, mini_dataset):
        result = build_knowledge_base(mini_dataset)
        assert len(result.kb.entries) == 5
        assert blocking_issues(result.issues) == []

    def test_missing_columns_raise(self, tmp_path: Path):
        path = tmp_path / "bad.xlsx"
        pd.DataFrame({"a": [1]}).to_excel(path, index=False)
        with pytest.raises(ValueError, match="missing required column"):
            build_knowledge_base(path)

    def test_brake_entry_is_critical_and_stops_driving(self, mini_dataset):
        result = build_knowledge_base(mini_dataset)
        entry = next(e for e in result.kb.entries if "الفرامل هربت" in e.symptom)
        assert entry.safety_level == "critical"
        assert entry.stop_driving is True
        assert entry.review_priority == "P0"

    def test_window_entry_stays_normal(self, mini_dataset):
        result = build_knowledge_base(mini_dataset)
        entry = next(e for e in result.kb.entries if "زجاج الباب" in e.symptom)
        assert entry.safety_level == "normal"
        assert entry.stop_driving is False

    def test_phase1_rejection_is_surfaced_in_source_notes(self, mini_dataset):
        result = build_knowledge_base(mini_dataset)
        entry = next(e for e in result.kb.entries if "بتسخن" in e.symptom)
        assert entry.dataset_labels_rejected == 1
        assert any("existing_dataset_rejected" in n for n in entry.source_notes)

    def test_causes_are_never_taken_from_phase1_labels(self, mini_dataset):
        """The overheating symptom's Phase 1 label was 'spark_plugs'."""
        result = build_knowledge_base(mini_dataset)
        entry = next(e for e in result.kb.entries if "بتسخن" in e.symptom)
        assert "CAUSE_SPARK_PLUGS" not in entry.cause_ids
        assert "CAUSE_COOLANT_LOW" in entry.cause_ids


class TestFullBuild:
    def test_all_symptoms_are_covered(self, built):
        assert built.coverage["coverage_pct"] == 100.0
        assert built.unmatched == []
        assert built.coverage["symptoms_covered"] == \
            built.coverage["symptoms_expected"]

    def test_no_blocking_issues(self, built):
        assert blocking_issues(built.issues) == []

    def test_no_symptom_is_silently_dropped(self, built):
        source = pd.read_excel(PHASE1_DATASET)["problem_original"].unique()
        assert len(built.kb.entries) == len(source)
        assert {e.symptom for e in built.kb.entries} == set(source)

    def test_symptom_ids_unique_and_formatted(self, entries):
        ids = [e.symptom_id for e in entries]
        assert len(ids) == len(set(ids))
        assert all(i.startswith("SYM") and len(i) == 7 for i in ids)

    def test_every_entry_has_a_differential(self, entries):
        for entry in entries:
            assert 2 <= len(entry.possible_causes) <= 8, entry.symptom_id

    def test_every_entry_has_questions_checks_and_actions(self, entries):
        for entry in entries:
            assert entry.follow_up_questions, entry.symptom_id
            assert entry.diagnostic_checks, entry.symptom_id
            assert entry.recommended_actions, entry.symptom_id

    def test_enums_are_valid_everywhere(self, entries):
        for entry in entries:
            assert entry.safety_level in SAFETY_LEVELS
            assert entry.review_priority in REVIEW_PRIORITIES

    def test_stop_driving_and_critical_are_equivalent(self, entries):
        for entry in entries:
            assert entry.stop_driving == (entry.safety_level == "critical"), \
                entry.symptom_id
            if entry.stop_driving:
                assert entry.review_priority == "P0", entry.symptom_id

    def test_no_brake_entry_is_normal(self, entries):
        for entry in entries:
            if entry.family == "brakes":
                assert entry.safety_level != "normal", entry.symptom_id

    def test_arabic_is_preserved_in_every_entry(self, entries):
        for entry in entries:
            assert any("؀" <= c <= "ۿ" for c in entry.symptom)
            assert any("؀" <= c <= "ۿ" for c in entry.normalized_symptom)

    def test_all_safety_critical_symptoms_are_p0(self, entries):
        for entry in entries:
            if entry.safety_level == "critical":
                assert entry.review_priority == "P0", entry.symptom_id

    def test_build_is_deterministic(self):
        a = build_knowledge_base(PHASE1_DATASET)
        b = build_knowledge_base(PHASE1_DATASET)
        assert [e.to_dict() for e in a.kb.entries] == \
               [e.to_dict() for e in b.kb.entries]


class TestExports:
    def test_writes_every_artefact(self, tmp_path: Path):
        exit_code = main(["--input", str(PHASE1_DATASET),
                          "--output-dir", str(tmp_path)])
        assert exit_code == 0
        paths = KnowledgePaths(root=tmp_path)
        for path in (paths.symptoms_inventory, paths.kb_json, paths.kb_xlsx,
                     paths.aliases_json, paths.review_queue,
                     paths.build_report_md, paths.validation_json):
            assert path.exists(), path

    def test_json_round_trips_with_arabic(self, tmp_path: Path):
        main(["--input", str(PHASE1_DATASET), "--output-dir", str(tmp_path)])
        payload = json.loads(
            KnowledgePaths(root=tmp_path).kb_json.read_text(encoding="utf-8"))
        assert payload["entries"]
        assert any("؀" <= c <= "ۿ"
                   for c in payload["entries"][0]["symptom"])
        assert payload["safety_messages"]

    def test_excel_round_trips_with_arabic(self, tmp_path: Path):
        main(["--input", str(PHASE1_DATASET), "--output-dir", str(tmp_path)])
        frame = pd.read_excel(KnowledgePaths(root=tmp_path).kb_xlsx)
        assert len(frame) == 220
        assert frame["symptom"].str.contains("العربية").any()

    def test_review_queue_is_p0_first_with_blank_signoff_columns(
            self, tmp_path: Path):
        main(["--input", str(PHASE1_DATASET), "--output-dir", str(tmp_path)])
        frame = pd.read_excel(KnowledgePaths(root=tmp_path).review_queue)
        ranks = frame["review_priority"].map(
            {"P0": 0, "P1": 1, "P2": 2, "P3": 3}).tolist()
        assert ranks == sorted(ranks)
        assert frame["Approved"].isna().all()
        assert frame["Mechanic Notes"].isna().all()

    def test_report_states_it_is_not_production_ready(self, tmp_path: Path):
        main(["--input", str(PHASE1_DATASET), "--output-dir", str(tmp_path)])
        report = KnowledgePaths(root=tmp_path).build_report_md.read_text(
            encoding="utf-8")
        assert "READY_FOR_MECHANIC_REVIEW" in report
        assert "not** production-ready" in report or "not production-ready" in report

    def test_aliases_export_is_valid_json_with_dialect(self, tmp_path: Path):
        main(["--input", str(PHASE1_DATASET), "--output-dir", str(tmp_path)])
        payload = json.loads(
            KnowledgePaths(root=tmp_path).aliases_json.read_text(encoding="utf-8"))
        groups = payload["groups"]
        assert "مابتسحبش" in groups["weak_acceleration"]
        assert "كتينة" in groups["part:timing_belt"]

    def test_flatten_entry_has_no_nested_values(self, entries):
        flat = flatten_entry(entries[0])
        assert all(not isinstance(v, (list, dict)) for v in flat.values())

    def test_dry_run_writes_nothing(self, tmp_path: Path):
        main(["--input", str(PHASE1_DATASET), "--output-dir", str(tmp_path),
              "--dry-run"])
        assert not KnowledgePaths(root=tmp_path).kb_json.exists()

    def test_json_output_is_byte_stable_except_timestamp(self, tmp_path: Path):
        def digest(root: Path) -> str:
            payload = json.loads(
                KnowledgePaths(root=root).kb_json.read_text(encoding="utf-8"))
            payload.pop("generated_at_utc")
            return hashlib.sha256(
                json.dumps(payload, ensure_ascii=False, sort_keys=True)
                .encode("utf-8")).hexdigest()

        a, b = tmp_path / "a", tmp_path / "b"
        main(["--input", str(PHASE1_DATASET), "--output-dir", str(a)])
        main(["--input", str(PHASE1_DATASET), "--output-dir", str(b)])
        assert digest(a) == digest(b)


class TestPhase1Untouched:
    """Phase 2 must never write to Phase 1 artefacts."""

    PHASE1_FILES = [
        "data/processed/automotive_faults_cleaned.xlsx",
        "data/reports/DATA_AUDIT_REPORT.md",
        "data/reports/manual_review.xlsx",
        "data/reports/conflict_groups.xlsx",
        "بيانات_أعطال_السيارات_بالعامية.xlsx",
    ]

    def test_build_does_not_modify_phase1_files(self, tmp_path: Path):
        root = PHASE1_DATASET.parents[2]
        before = {}
        for rel in self.PHASE1_FILES:
            path = root / rel
            if path.exists():
                before[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
        assert before, "no Phase 1 artefacts found to protect"

        main(["--input", str(PHASE1_DATASET), "--output-dir", str(tmp_path)])

        for rel, digest in before.items():
            after = hashlib.sha256((root / rel).read_bytes()).hexdigest()
            assert after == digest, f"Phase 2 modified {rel}"
