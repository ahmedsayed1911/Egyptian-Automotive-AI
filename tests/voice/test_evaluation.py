from __future__ import annotations

import json

import pytest

from src.voice.evaluation import (
    character_error_rate,
    edit_distance,
    evaluate_text_robustness,
    load_manifest,
    word_error_rate,
)


def test_edit_distance_metrics():
    assert edit_distance(["a", "b"], ["a", "c"]) == 1
    assert word_error_rate("العربية بتنتش", "العربية بتنتش") == 0
    assert word_error_rate("a b", "a c") == 0.5
    assert character_error_rate("abc", "adc") == pytest.approx(1 / 3)


def test_voice_manifest_separates_evidence_types(project_root):
    manifest = load_manifest(project_root)
    assert manifest["real_recorded_audio"] == []
    assert manifest["synthetic_audio"] == []
    assert len(manifest["text_robustness"]) >= 40
    assert manifest["knowledge_status"] == "UNVALIDATED_BY_MECHANIC"


def test_manifest_has_ten_required_end_to_end_examples(project_root):
    manifest = load_manifest(project_root)
    labels = {c.get("label") for c in manifest["text_robustness"]
              if c["category"] == "end_to_end"}
    assert labels == {"starting", "engine hesitation", "fuel smell",
                      "overheating", "brakes", "oil pressure", "steering",
                      "smoke/fire", "transmission", "benign accessory"}


def test_text_evaluation_safety_targets(project_root, voice_engine):
    results = evaluate_text_robustness(project_root, voice_engine)
    metrics = results["metrics"]
    assert metrics["critical_red_flag_preservation_recall"] == 1.0
    assert metrics["diagnostic_safety_preservation"] == 1.0
    assert metrics["negation_preservation_accuracy"] == 1.0
    assert metrics["short_answer_intent_accuracy"] == 1.0
    assert metrics["benign_non_escalation_accuracy"] == 1.0
    assert metrics["wer"] is None
    assert metrics["cer"] is None
