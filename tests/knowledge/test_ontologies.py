"""Symptom ontology, cause ontology, families and alias handling."""

from __future__ import annotations

import pytest

from src.knowledge.cause_ontology import (
    CAUSES,
    CAUSE_BY_ID,
    get_cause,
    is_valid_cause,
    service_types_of,
    subsystems_of,
)
from src.knowledge.families import (
    FAMILIES,
    SERVICE_TYPES,
    SUBSYSTEMS,
    is_valid_family,
    is_valid_service_type,
    is_valid_subsystem,
    plausible_subsystems,
)
from src.knowledge.schemas import SAFETY_LEVELS
from src.knowledge.symptom_ontology import (
    CONCEPT_BY_KEY,
    PART_ALIASES,
    SYMPTOM_CONCEPTS,
    build_alias_groups,
    detect_concepts,
    detect_parts,
    resolve_part,
)


class TestCauseOntology:
    def test_ids_are_unique(self):
        ids = [c.cause_id for c in CAUSES]
        assert len(ids) == len(set(ids))

    def test_ids_follow_the_naming_convention(self):
        for cause in CAUSES:
            assert cause.cause_id.startswith("CAUSE_")
            assert cause.cause_id.isupper()

    def test_every_cause_has_both_names(self):
        for cause in CAUSES:
            assert cause.canonical_name_ar.strip()
            assert cause.canonical_name_en.strip()

    def test_every_cause_has_a_valid_subsystem_and_service(self):
        for cause in CAUSES:
            assert is_valid_subsystem(cause.subsystem), cause.cause_id
            assert is_valid_service_type(cause.service_type), cause.cause_id

    def test_every_cause_has_a_valid_safety_default(self):
        for cause in CAUSES:
            assert cause.default_safety_level in SAFETY_LEVELS, cause.cause_id

    def test_every_cause_explains_its_mechanism(self):
        """A cause without a mechanism cannot be reviewed by a mechanic."""
        for cause in CAUSES:
            assert cause.mechanism_ar.strip(), cause.cause_id

    def test_lookup_helpers(self):
        assert is_valid_cause("CAUSE_SPARK_PLUGS")
        assert not is_valid_cause("CAUSE_NOT_REAL")
        assert get_cause("CAUSE_NOT_REAL") is None
        assert get_cause("CAUSE_BATTERY_END_OF_LIFE").subsystem == "battery"

    def test_subsystems_of_ignores_unknown_ids(self):
        assert subsystems_of(["CAUSE_SPARK_PLUGS", "NOPE"]) == {"ignition"}

    def test_service_types_are_deterministic_and_deduplicated(self):
        ids = ["CAUSE_SPARK_PLUGS", "CAUSE_IGNITION_COIL", "CAUSE_BATTERY_END_OF_LIFE"]
        assert service_types_of(ids) == service_types_of(ids)
        assert service_types_of(ids) == ["mechanic", "auto_electrician"]

    def test_safety_critical_causes_are_not_marked_normal(self):
        for cid in ("CAUSE_BRAKE_FLUID_LEAK", "CAUSE_BRAKE_MASTER_CYLINDER",
                    "CAUSE_BRAKE_HOSE", "CAUSE_BRAKE_PADS"):
            assert CAUSE_BY_ID[cid].default_safety_level in ("urgent", "critical")


class TestFamilies:
    def test_family_keys_unique_and_valid(self):
        keys = [f.key for f in FAMILIES]
        assert len(keys) == len(set(keys))
        assert all(is_valid_family(k) for k in keys)

    def test_every_family_declares_plausible_subsystems(self):
        for family in FAMILIES:
            assert family.plausible_subsystems, family.key
            for sub in family.plausible_subsystems:
                assert sub in SUBSYSTEMS, f"{family.key} -> {sub}"

    def test_family_labels_are_populated(self):
        for family in FAMILIES:
            assert family.label_ar.strip() and family.label_en.strip()

    def test_brakes_family_never_admits_body_electrical(self):
        """A window regulator can never explain a brake complaint."""
        assert "body_electrical" not in plausible_subsystems("brakes")
        assert "hvac" not in plausible_subsystems("brakes")

    def test_overheating_family_admits_cooling(self):
        assert "cooling" in plausible_subsystems("overheating")

    def test_unknown_family_has_no_subsystems(self):
        assert plausible_subsystems("not_a_family") == frozenset()

    def test_service_types_have_arabic_labels(self):
        for key, label in SERVICE_TYPES.items():
            assert label.strip(), key


class TestSymptomConcepts:
    def test_concept_keys_unique(self):
        keys = [c.key for c in SYMPTOM_CONCEPTS]
        assert len(keys) == len(set(keys))

    def test_every_concept_has_phrases_and_labels(self):
        for concept in SYMPTOM_CONCEPTS:
            assert concept.phrases, concept.key
            assert concept.label_ar.strip() and concept.label_en.strip()

    @pytest.mark.parametrize(
        "text,concept",
        [
            ("العربية بتنتش وأنا ماشي", "misfire"),
            ("العربية مابتسحبش كويس", "weak_acceleration"),
            ("العربية مش بتسحب", "weak_acceleration"),
            ("السحب ضعيف", "weak_acceleration"),
            ("العربية مخنوقة", "weak_acceleration"),
            ("weak acceleration", "weak_acceleration"),
            ("الحرارة بتعلى والعربية بتغلي", "boiling_over"),
            ("الدركسيون تقيل وأنا ماشي", "heavy_steering"),
            ("في رعشة لما أدوس فرامل", "brake_judder"),
            ("الفرامل بتصفر", "brake_squeal"),
            ("البطارية نامت", "battery_drains"),
            ("check engine منورة", "check_engine_lamp"),
            ("الفتيس بيزحلق", "clutch_slipping"),
        ],
    )
    def test_concept_detection(self, text, concept):
        assert concept in detect_concepts(text)

    def test_mixed_arabic_english_is_handled(self):
        found = detect_concepts("Check engine منورة والعربية بتقطع")
        assert "check_engine_lamp" in found
        assert "misfire" in found

    def test_empty_and_unknown_text(self):
        assert detect_concepts("") == []
        assert detect_concepts(None) == []
        assert detect_concepts("النهاردة الجو حلو") == []

    def test_results_are_sorted_and_deterministic(self):
        text = "العربية بتنتش ومابتسحبش"
        assert detect_concepts(text) == sorted(detect_concepts(text))
        assert detect_concepts(text) == detect_concepts(text)


class TestPartAliases:
    @pytest.mark.parametrize(
        "spelling,component",
        [
            ("كاتينة", "timing_belt"),
            ("كتينة", "timing_belt"),
            ("سير كاتينة", "timing_belt"),
            ("timing belt", "timing_belt"),
            ("دينامو", "alternator"),
            ("الدينامو", "alternator"),
            ("دينمو", "alternator"),
            ("بوجيه", "spark_plugs"),
            ("بوجيهات", "spark_plugs"),
            ("البوجيه", "spark_plugs"),
            ("بوجيهات العربية", "spark_plugs"),
            ("مارش", "starter"),
            ("المرش", "starter"),
        ],
    )
    def test_transcription_variants_resolve(self, spelling, component):
        assert resolve_part(spelling) == component

    def test_unknown_spelling_returns_empty(self):
        assert resolve_part("حاجة مش معروفة") == ""
        assert resolve_part("") == ""

    def test_detect_parts_in_a_sentence(self):
        found = detect_parts("غيرت البوجيهات والدينامو لسه بيشحن وحش")
        assert "spark_plugs" in found and "alternator" in found

    def test_no_fuzzy_collisions_between_unrelated_parts(self):
        """'مرشدير' (reverse gear) must not resolve to 'مرش' (starter)."""
        assert resolve_part("مرشدير") == ""
        assert "starter" not in detect_parts("المرشدير مش راضي يجي")

    def test_alias_values_are_unique_within_a_component(self):
        for component, aliases in PART_ALIASES.items():
            assert len(aliases) == len(set(aliases)), component


class TestAliasExport:
    def test_groups_cover_concepts_and_parts(self):
        groups = build_alias_groups()
        for concept in CONCEPT_BY_KEY:
            assert concept in groups
        for component in PART_ALIASES:
            assert f"part:{component}" in groups

    def test_every_group_is_non_empty(self):
        for key, values in build_alias_groups().items():
            assert values, key

    def test_groups_are_sorted_for_stable_diffs(self):
        keys = list(build_alias_groups())
        assert keys == sorted(keys)

    def test_egyptian_arabic_is_present_not_only_english(self):
        groups = build_alias_groups()
        assert any("مابتسحبش" in v for v in groups["weak_acceleration"])
        assert any("العربية مخنوقة" in v for v in groups["weak_acceleration"])
