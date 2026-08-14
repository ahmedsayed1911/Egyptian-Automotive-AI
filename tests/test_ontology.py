"""Component extraction, symptom families and service-type vocabulary."""

from __future__ import annotations

import pytest

from src.data_quality.ontology import (
    COMPONENTS,
    ELECTRICAL,
    EXPECTED_REPAIR,
    MECHANICAL,
    SYSTEM_OF,
    UNKNOWN_FAMILY,
    classify_symptom_family,
    extract_components,
    plausible_systems_for_family,
    primary_component,
    service_domains_of,
    service_type_domain,
    specific_components,
    systems_of,
)


class TestComponentExtraction:
    @pytest.mark.parametrize(
        "text,expected",
        [
            ("بوجيه", "spark_plugs"),
            ("البوجيهات اتأكلت", "spark_plugs"),
            ("شمعات الاحتراق", "spark_plugs"),
            ("spark plug", "spark_plugs"),
            ("كويل", "ignition_coil"),
            ("الكويلات", "ignition_coil"),
            ("بوبينة", "ignition_coil"),
            ("موبينة الإشعال", "ignition_coil"),
            ("ignition coil", "ignition_coil"),
            ("كاتينة", "timing_belt"),
            ("سير الكاتينة", "timing_belt"),
            ("timing belt", "timing_belt"),
            ("دينامو", "alternator"),
            ("alternator", "alternator"),
            ("مارش", "starter"),
            ("المرش", "starter"),
            ("starter", "starter"),
            ("البطارية", "battery"),
            ("تيل الفرامل", "brake_pads"),
            ("الطنابير", "brake_discs"),
            ("الباكم", "brake_fluid"),
            ("ماستر الفرامل", "brake_master"),
            ("الفتيس", "transmission"),
            ("الدبرياج", "clutch"),
            ("طلمبة البنزين", "fuel_pump"),
            ("الشكمان", "exhaust"),
            ("علبة البيئة", "exhaust"),
            ("الرادياتير", "radiator"),
        ],
    )
    def test_synonym_maps_to_canonical_component(self, text, expected):
        assert expected in extract_components(text)

    def test_arabic_prefixes_are_tolerated(self):
        for form in ("بطارية", "البطارية", "بالبطارية", "والبطارية", "للبطارية"):
            assert "battery" in extract_components(form)

    def test_longest_match_wins_over_substring(self):
        """'موتور الإزاز' is a window motor, not the engine."""
        comps = extract_components("باظت مكنة أو موتور الإزاز الكهرباء")
        assert "window_motor" in comps
        assert "engine" not in comps

    def test_unrelated_text_yields_nothing(self):
        assert extract_components("العربية حلوة النهاردة") == []

    def test_empty_input(self):
        assert extract_components("") == []
        assert extract_components(None) == []

    def test_deterministic_and_sorted(self):
        text = "غير تيل الفرامل وامسح الطنابير"
        assert extract_components(text) == extract_components(text)
        assert extract_components(text) == sorted(extract_components(text))

    def test_mixed_script(self):
        comps = extract_components("Check engine منورة والبوجيهات تعبانة")
        assert "spark_plugs" in comps
        assert "ecu" in comps


class TestComponentHelpers:
    def test_specific_wins_over_generic(self):
        assert specific_components({"engine", "timing_belt"}) == {"timing_belt"}
        assert specific_components({"brakes", "brake_pads"}) == {"brake_pads"}

    def test_generic_kept_when_alone(self):
        assert specific_components({"engine"}) == {"engine"}

    def test_primary_component_prefers_specific(self):
        assert primary_component(["engine", "timing_belt"]) == "timing_belt"

    def test_primary_component_of_empty(self):
        assert primary_component([]) == ""

    def test_systems_lookup(self):
        assert systems_of(["brake_pads", "brake_discs"]) == {"brakes"}
        assert systems_of(["battery"]) == {"starting_charging"}

    def test_service_domain_lookup(self):
        assert service_domains_of(["battery"]) == {ELECTRICAL}
        assert service_domains_of(["brake_pads"]) == {MECHANICAL}


class TestOntologyIntegrity:
    def test_every_component_has_a_repair_rule(self):
        missing = [c.key for c in COMPONENTS if c.key not in EXPECTED_REPAIR]
        assert missing == [], f"components without EXPECTED_REPAIR: {missing}"

    def test_repair_targets_are_known_components(self):
        known = set(SYSTEM_OF)
        for source, targets in EXPECTED_REPAIR.items():
            unknown = targets - known - {"ignition"}
            assert not unknown, f"{source} -> unknown targets {unknown}"

    def test_repair_rules_are_reflexive(self):
        for key, targets in EXPECTED_REPAIR.items():
            assert key in targets, f"{key} should license repairing itself"

    def test_component_keys_are_unique(self):
        keys = [c.key for c in COMPONENTS]
        assert len(keys) == len(set(keys))


class TestSymptomFamilies:
    @pytest.mark.parametrize(
        "text,family",
        [
            ("البطارية بتنام مني بسرعة", "starting_charging"),
            ("العربية مش عايزة تدور خالص ومبتنطقش", "starting_charging"),
            ("الفرامل بتصفر صفرة حادة وأنا سايق", "brakes"),
            ("العربية بتسخن مني جامد والحرارة بترفع", "cooling_overheating"),
            ("الفتيس بيفصل غيارات أول ما العربية تسخن", "transmission"),
            ("زجاج الباب مش راضي يطلع ولا ينزل", "body_electrical_windows"),
            ("الشكمان بيطلع دخان أسود", "exhaust_emissions"),
            ("أنوار العربية بترعش وأنا ماشي", "lighting_dashboard"),
        ],
    )
    def test_family_classification(self, text, family):
        assert classify_symptom_family(text)[0] == family

    def test_unrecognisable_text_is_unknown(self):
        assert classify_symptom_family("النهاردة الجو حلو")[0] == UNKNOWN_FAMILY

    def test_empty_is_unknown(self):
        assert classify_symptom_family("")[0] == UNKNOWN_FAMILY

    def test_brakes_outrank_a_co_occurring_warning_lamp(self):
        text = "لمبة التشيك منورة والفرامل بتصفر جامد"
        assert classify_symptom_family(text)[0] == "brakes"

    def test_plausible_systems_are_declared(self):
        assert "brakes" in plausible_systems_for_family("brakes")
        assert "cooling" in plausible_systems_for_family("cooling_overheating")
        assert plausible_systems_for_family(UNKNOWN_FAMILY) == frozenset()


class TestServiceTypeVocabulary:
    @pytest.mark.parametrize(
        "label,domain",
        [
            ("ميكانيكي", MECHANICAL),
            ("كهربائي سيارات", ELECTRICAL),
            ("كهربائي", ELECTRICAL),
            ("Mechanical", MECHANICAL),
        ],
    )
    def test_known_labels(self, label, domain):
        assert service_type_domain(label) == domain

    def test_unknown_label_returns_empty(self):
        assert service_type_domain("حاجة تانية خالص") == ""
        assert service_type_domain("") == ""
