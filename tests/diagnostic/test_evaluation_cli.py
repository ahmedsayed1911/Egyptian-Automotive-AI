"""Evaluation harness, curated datasets, CLI and trace."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.diagnostic.cli import main as cli_main
from src.diagnostic.evaluation import run_evaluation, run_scenario
from src.diagnostic.evaluation_report import build_report

from .conftest import ROOT, converse

EVAL_DIR = ROOT / "data" / "evaluation"


@pytest.fixture(scope="module")
def retrieval_cases() -> list[dict]:
    path = EVAL_DIR / "retrieval_eval.json"
    if not path.exists():
        pytest.skip("evaluation set not present")
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


@pytest.fixture(scope="module")
def scenarios() -> list[dict]:
    path = EVAL_DIR / "conversation_scenarios.json"
    if not path.exists():
        pytest.skip("scenarios not present")
    return json.loads(path.read_text(encoding="utf-8"))["scenarios"]


class TestEvaluationDataset:
    def test_size_meets_the_target(self, retrieval_cases):
        assert 80 <= len(retrieval_cases) <= 200

    def test_ids_are_unique(self, retrieval_cases):
        ids = [c["id"] for c in retrieval_cases]
        assert len(ids) == len(set(ids))

    def test_covers_every_required_category(self, retrieval_cases):
        categories = {c.get("category") for c in retrieval_cases}
        for required in ("egyptian_arabic", "msa", "english", "mixed",
                         "latinised", "misspelled", "vague", "multi_symptom",
                         "red_flag", "out_of_scope"):
            assert required in categories, required

    def test_labels_reference_real_knowledge(self, retrieval_cases):
        from src.knowledge.families import FAMILY_BY_KEY
        from src.knowledge.profiles import PROFILE_BY_ID
        from src.knowledge.red_flags import RED_FLAG_BY_ID

        for case in retrieval_cases:
            if case.get("expected_profile"):
                assert case["expected_profile"] in PROFILE_BY_ID, case["id"]
            if case.get("expected_family"):
                assert case["expected_family"] in FAMILY_BY_KEY, case["id"]
            for flag in case.get("expected_red_flags", []):
                assert flag in RED_FLAG_BY_ID, case["id"]

    def test_labels_are_not_engine_generated(self, retrieval_cases):
        payload = json.loads(
            (EVAL_DIR / "retrieval_eval.json").read_text(encoding="utf-8"))
        assert payload["_meta"]["label_source"] == "curated_kb_manual"

    def test_queries_are_not_copies_of_kb_symptom_strings(self, retrieval_cases,
                                                          knowledge_view):
        """A set of verbatim KB strings would measure memorisation."""
        kb_symptoms = {e.symptom for e in knowledge_view.entries}
        copies = [c["id"] for c in retrieval_cases if c["query"] in kb_symptoms]
        assert len(copies) <= 2, copies

    def test_scenario_count_meets_the_target(self, scenarios):
        assert len(scenarios) >= 20

    def test_scenarios_cover_the_required_families(self, scenarios):
        families = {s.get("family") for s in scenarios}
        for required in ("starting", "engine_performance", "overheating",
                         "brakes", "transmission", "battery_charging",
                         "windows_accessories", "smell_smoke", "safety"):
            assert required in families, required


class TestEvaluationRun:
    @pytest.fixture(scope="class")
    def report(self):
        return run_evaluation(ROOT, include_scenarios=True)

    def test_critical_red_flag_recall_is_total(self, report):
        """The Phase 3 completion gate."""
        assert report.safety_metrics()["critical_red_flag_recall"] == 100.0

    def test_red_flag_recall_is_total(self, report):
        assert report.safety_metrics()["red_flag_recall"] == 100.0

    def test_no_benign_query_is_escalated(self, report):
        assert report.safety_metrics()["false_critical_escalations"] == 0

    def test_stop_driving_is_never_wrong(self, report):
        assert report.safety_metrics()["stop_driving_accuracy"] == 100.0

    def test_retrieval_is_usable(self, report):
        metrics = report.retrieval_metrics()
        assert metrics["top1_accuracy"] >= 80.0
        assert metrics["top3_recall"] >= 95.0
        assert metrics["mrr"] >= 0.85
        assert metrics["family_accuracy"] >= 90.0

    def test_scope_handling(self, report):
        decisions = report.decision_metrics()
        assert decisions["out_of_scope"]["accuracy"] == 100.0

    def test_scenarios_mostly_pass(self, report):
        metrics = report.scenario_metrics()
        assert metrics["pass_rate"] >= 90.0

    def test_report_renders_and_states_a_verdict(self, report):
        text = build_report(report)
        assert "Phase 3" in text
        verdicts = [v for v in ("READY_FOR_VOICE_PHASE",
                                "PHASE_3_INCOMPLETE") if v in text]
        assert len(verdicts) == 1

    def test_report_never_claims_production_readiness(self, report):
        text = build_report(report)
        assert "READY_FOR_PRODUCTION" not in text
        assert "MECHANIC_APPROVED" not in text

    def test_report_shows_failures(self, report):
        text = build_report(report)
        assert "Retrieval Failures" in text

    def test_latency_is_measured(self, report):
        latency = report.latency()
        assert latency["mean_ms"] > 0
        assert latency["p95_ms"] >= latency["mean_ms"]


class TestScenarioHarness:
    def test_a_passing_scenario_reports_no_failures(self, engine):
        result = run_scenario(engine, {
            "id": "T1", "name": "fuel red flag",
            "turns": [{"user": "في ريحة بنزين قوية",
                       "expect_decision": "SAFETY_ALERT",
                       "expect_stop_driving": True,
                       "expect_no_question": True}],
            "max_turns_to_conclude": 1,
        })
        assert result["passed"] is True
        assert result["failures"] == []

    def test_a_broken_expectation_is_reported(self, engine):
        result = run_scenario(engine, {
            "id": "T2", "name": "deliberately wrong",
            "turns": [{"user": "الشبابيك مش شغالة",
                       "expect_stop_driving": True}],
            "max_turns_to_conclude": 1,
        })
        assert result["passed"] is False
        assert result["failures"]

    def test_transcript_is_captured(self, engine):
        result = run_scenario(engine, {
            "id": "T3", "name": "transcript",
            "turns": [{"user": "العربية بتنتش"}],
            "max_turns_to_conclude": 3,
        })
        assert len(result["transcript"]) == 1
        assert result["transcript"][0]["type"]


class TestTrace:
    def test_trace_is_collected_for_developers(self, engine):
        decision = converse(engine, ["العربية بتنتش"])[-1]
        assert decision.trace
        for key in ("normalized_text", "red_flags", "retrieval",
                    "decision_type", "timings_ms"):
            assert key in decision.trace

    def test_trace_renders(self, engine):
        decision = converse(engine, ["الفرامل مش ماسكة"])[-1]
        rendered = decision.trace["_render"]
        assert "trace" in rendered
        assert "red flags" in rendered

    def test_trace_is_excluded_from_the_default_payload(self, engine):
        decision = converse(engine, ["العربية بتنتش"])[-1]
        assert "trace" not in decision.to_dict()
        assert "trace" in decision.to_dict(include_trace=True)

    def test_sessions_are_not_persisted_by_default(self, engine):
        assert engine.config.persist_sessions is False


class TestCli:
    def test_single_query_mode(self, capsys):
        assert cli_main(["--query", "العربية بتنتش", "--root", str(ROOT)]) == 0
        out = capsys.readouterr().out
        assert "type" in out

    def test_json_mode_is_valid_json(self, capsys):
        cli_main(["--query", "الفرامل مش ماسكة", "--json", "--root", str(ROOT)])
        payload = json.loads(capsys.readouterr().out)
        assert payload["type"] == "SAFETY_ALERT"
        assert payload["stop_driving"] is True
        assert payload["knowledge_status"] == "UNVALIDATED"

    def test_trace_mode_prints_the_trace(self, capsys):
        cli_main(["--query", "العربية بتنتش", "--trace", "--root", str(ROOT)])
        captured = capsys.readouterr()
        assert "trace · turn 1" in captured.out
        assert "[index]" in captured.err

    def test_red_flag_query_escalates_immediately(self, capsys):
        cli_main(["--query", "العربية بتنتش وفي ريحة بنزين", "--json",
                  "--root", str(ROOT)])
        payload = json.loads(capsys.readouterr().out)
        assert payload["type"] == "SAFETY_ALERT"
        assert payload["effective_safety"] == "critical"
        assert "RF_FUEL_SMELL" in payload["red_flags"]


class TestNoNetworkOrPaidApis:
    def test_llm_adapter_is_off_by_default(self, engine):
        assert engine.config.enable_llm is False

    def test_engine_works_without_an_llm(self, engine):
        decision = converse(engine, ["العربية بتنتش"])[-1]
        assert decision.message_ar
        assert decision.type == "ASK_QUESTION"

    def test_no_phase4_modules_exist(self):
        forbidden = ["stt.py", "tts.py", "whisper.py", "api.py", "server.py",
                     "app.py", "main.py"]
        present = [f for f in forbidden
                   if (ROOT / "src" / "diagnostic" / f).exists()]
        assert present == []
