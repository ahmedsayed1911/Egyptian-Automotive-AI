"""Phase 4 evaluation with audio and text results reported separately."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path
from typing import Iterable

from src.diagnostic.engine import DiagnosticEngine
from src.diagnostic.question_effects import parse_answer

from .config import VoiceConfig
from .pipeline import VoicePipeline
from .schemas import TranscriptResult


def _tokens(text: str) -> list[str]:
    return [token for token in text.lower().split() if token]


def edit_distance(reference: Iterable[str], hypothesis: Iterable[str]) -> int:
    left, right = list(reference), list(hypothesis)
    previous = list(range(len(right) + 1))
    for row, source in enumerate(left, 1):
        current = [row]
        for column, target in enumerate(right, 1):
            current.append(min(
                current[-1] + 1,
                previous[column] + 1,
                previous[column - 1] + (source != target),
            ))
        previous = current
    return previous[-1]


def word_error_rate(reference: str, hypothesis: str) -> float | None:
    words = _tokens(reference)
    if not words:
        return 0.0 if not _tokens(hypothesis) else None
    return edit_distance(words, _tokens(hypothesis)) / len(words)


def character_error_rate(reference: str, hypothesis: str) -> float | None:
    chars = list("".join(reference.split()))
    if not chars:
        return 0.0 if not "".join(hypothesis.split()) else None
    return edit_distance(chars, list("".join(hypothesis.split()))) / len(chars)


def load_manifest(root: Path) -> dict:
    path = root / "data" / "evaluation" / "voice_eval" / "voice_eval.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 6) if denominator else None


def evaluate_text_robustness(root: Path,
                             engine: DiagnosticEngine | None = None) -> dict:
    manifest = load_manifest(root)
    engine = engine or DiagnosticEngine.create(root)
    config = VoiceConfig(enable_tts=False)
    pipeline = VoicePipeline(engine, config, root=root)
    cases = manifest["text_robustness"]
    failures: list[dict] = []
    details: list[dict] = []

    red_expected = red_found = red_correct = 0
    critical_expected = critical_found = 0
    negation_total = negation_correct = 0
    short_total = short_correct = 0
    concept_expected = concept_found = concept_predicted = 0
    profile_total = profile_correct = 0
    safety_total = safety_correct = 0
    benign_total = benign_correct = 0
    diagnostic_latencies: list[float] = []

    for case in cases:
        transcript = pipeline.normalizer.normalize(
            TranscriptResult(case["transcript"], provider="text-robustness"))
        safety = pipeline.safety_detector.detect(transcript)
        expected_flags = set(case.get("expected_red_flags", []))
        actual_flags = set(safety.red_flags)
        red_expected += len(expected_flags)
        red_found += len(expected_flags & actual_flags)
        red_correct += len(actual_flags & expected_flags)
        if case.get("critical"):
            critical_expected += len(expected_flags)
            critical_found += len(expected_flags & actual_flags)
        if case.get("negated"):
            negation_total += 1
            if actual_flags == expected_flags:
                negation_correct += 1

        expected_concepts = set(case.get("expected_concepts", []))
        if expected_concepts:
            actual_concepts = set(transcript.automotive_concepts)
            concept_expected += len(expected_concepts)
            concept_found += len(expected_concepts & actual_concepts)
            # Precision is scoped to ontology concepts evaluated by this case.
            concept_predicted += len(actual_concepts)

        answer_actual = None
        if case["category"] == "short_answer":
            short_total += 1
            answer_actual, _ = parse_answer(
                case["question_id"], transcript.normalized_transcript)
            if answer_actual == case["expected_answer"]:
                short_correct += 1

        decision = None
        reference_decision = None
        if case["category"] in {"end_to_end", "minimal_pair"}:
            started = time.perf_counter()
            result = pipeline.process_transcript(
                transcript, synthesize=False)
            diagnostic_latencies.append((time.perf_counter() - started) * 1000)
            decision = result.decision
            if case.get("reference_text") and not case.get("critical"):
                reference_result = pipeline.process_transcript(
                    case["reference_text"], synthesize=False)
                reference_decision = reference_result.decision
                if reference_decision.profile_id:
                    profile_total += 1
                    if decision and decision.profile_id == reference_decision.profile_id:
                        profile_correct += 1
            if case.get("critical"):
                safety_total += 1
                if (decision and decision.type == "SAFETY_ALERT"
                        and decision.stop_driving
                        and expected_flags.issubset(set(decision.red_flags))):
                    safety_correct += 1
            if case.get("benign"):
                benign_total += 1
                if (decision and decision.type != "SAFETY_ALERT"
                        and not decision.stop_driving
                        and decision.effective_safety == "normal"):
                    benign_correct += 1

        errors: list[str] = []
        if expected_flags != actual_flags:
            errors.append(
                f"red flags expected={sorted(expected_flags)} actual={sorted(actual_flags)}")
        if expected_concepts and not expected_concepts.issubset(
                set(transcript.automotive_concepts)):
            errors.append(
                f"concepts missing={sorted(expected_concepts - set(transcript.automotive_concepts))}")
        if answer_actual is not None and answer_actual != case["expected_answer"]:
            errors.append(
                f"answer expected={case['expected_answer']} actual={answer_actual}")
        if case.get("critical") and decision and (
                decision.type != "SAFETY_ALERT" or not decision.stop_driving):
            errors.append("critical diagnostic safety was not preserved")
        if (reference_decision and reference_decision.profile_id
                and (not decision or
                     decision.profile_id != reference_decision.profile_id)):
            errors.append(
                f"profile expected={reference_decision.profile_id} "
                f"actual={decision.profile_id if decision else ''}")
        if errors:
            failures.append({"id": case["id"], "errors": errors})

        details.append({
            "id": case["id"],
            "category": case["category"],
            "label": case.get("label", ""),
            "expected_utterance": case.get("reference_text", case["transcript"]),
            "stt_transcript": case["transcript"],
            "normalized_transcript": transcript.normalized_transcript,
            "automotive_concepts": transcript.automotive_concepts,
            "automotive_terms": transcript.automotive_terms,
            "red_flags": safety.red_flags,
            "decision": decision.type if decision else "",
            "profile_id": decision.profile_id if decision else "",
            "effective_safety": decision.effective_safety if decision else "",
            "stop_driving": decision.stop_driving if decision else False,
            "tts_response_text": decision.message_ar if decision else "",
            "reference_profile_id": (
                reference_decision.profile_id if reference_decision else ""),
            "short_answer_intent": answer_actual,
        })

    metrics = {
        "voice_evaluation_samples": len(cases),
        "real_recorded_samples": len(manifest["real_recorded_audio"]),
        "synthetic_samples": len(manifest["synthetic_audio"]),
        "text_robustness_cases": len(cases),
        "wer": None,
        "cer": None,
        "automotive_concept_recall": _ratio(concept_found, concept_expected),
        "automotive_concept_precision": _ratio(concept_found, concept_predicted),
        "red_flag_preservation_recall": _ratio(red_found, red_expected),
        "critical_red_flag_preservation_recall": _ratio(
            critical_found, critical_expected),
        "negation_preservation_accuracy": _ratio(
            negation_correct, negation_total),
        "short_answer_intent_accuracy": _ratio(short_correct, short_total),
        "diagnostic_profile_preservation": _ratio(
            profile_correct, profile_total),
        "diagnostic_safety_preservation": _ratio(
            safety_correct, safety_total),
        "benign_non_escalation_accuracy": _ratio(
            benign_correct, benign_total),
        "average_preprocessing_latency_ms": None,
        "average_stt_latency_ms": None,
        "stt_real_time_factor": None,
        "average_diagnostic_latency_ms": (
            round(statistics.mean(diagnostic_latencies), 3)
            if diagnostic_latencies else None),
        "average_tts_latency_ms": None,
        "average_end_to_end_latency_ms": None,
        "failures": len(failures),
        "knowledge_status": manifest["knowledge_status"],
    }
    return {"metrics": metrics, "failures": failures, "cases": details,
            "manifest": manifest}


def write_reports(root: Path, results: dict) -> None:
    report_dir = root / "data" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    metrics = results["metrics"]
    synthetic_metrics_path = report_dir / "synthetic_voice_metrics.json"
    synthetic_results_path = report_dir / "synthetic_voice_results.json"
    synthetic_metrics = None
    synthetic_results = None
    if synthetic_metrics_path.exists() and synthetic_results_path.exists():
        synthetic_metrics = json.loads(
            synthetic_metrics_path.read_text(encoding="utf-8"))
        synthetic_results = json.loads(
            synthetic_results_path.read_text(encoding="utf-8"))
    summary = {
        "real_recorded_audio": {"samples": 0, "wer": None, "cer": None},
        "synthetic_audio": synthetic_metrics or {"samples": 0},
        "text_robustness": metrics,
    }
    (report_dir / "voice_metrics.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (report_dir / "voice_failures.json").write_text(
        json.dumps(results["failures"], ensure_ascii=False, indent=2),
        encoding="utf-8")
    term_rows = [case for case in results["cases"]
                 if case["category"] == "automotive_term"]
    (report_dir / "automotive_term_recognition.json").write_text(
        json.dumps(term_rows, ensure_ascii=False, indent=2), encoding="utf-8")

    examples = [case for case in results["cases"]
                if case["category"] == "end_to_end"]
    if synthetic_results:
        clean_by_label = {
            case["label"]: case for case in synthetic_results["cases"]
            if case["condition"] == "clean"
        }
        required_labels = ["starting", "engine hesitation", "fuel smell",
                           "overheating", "brakes", "oil pressure", "steering",
                           "smoke/fire", "transmission", "benign accessory"]
        if all(label in clean_by_label for label in required_labels):
            examples = [clean_by_label[label] for label in required_labels]
    lines = [
        "# Phase 4 Voice Evaluation Report",
        "",
        "**Knowledge status: `UNVALIDATED_BY_MECHANIC`. No entry is mechanic-approved.**",
        "",
        "## Result separation",
        "",
        f"- REAL_RECORDED_AUDIO: {metrics['real_recorded_samples']} samples; WER/CER not measured.",
        f"- SYNTHETIC_AUDIO: {synthetic_metrics['samples'] if synthetic_metrics else 0} samples.",
        f"- TEXT_ROBUSTNESS: {metrics['text_robustness_cases']} curated cases.",
        "",
        "No real Egyptian-Arabic recordings were supplied. Text-level results "
        "must not be interpreted as real-world STT accuracy.",
        "",
        "## Measured text-robustness metrics",
        "",
    ]
    labels = {
        "automotive_concept_recall": "Automotive Concept Recall",
        "automotive_concept_precision": "Automotive Concept Precision",
        "red_flag_preservation_recall": "Red-Flag Preservation Recall",
        "critical_red_flag_preservation_recall": "Critical Red-Flag Preservation Recall",
        "negation_preservation_accuracy": "Negation Preservation Accuracy",
        "short_answer_intent_accuracy": "Short-Answer Intent Accuracy",
        "diagnostic_profile_preservation": "Diagnostic Profile Preservation",
        "diagnostic_safety_preservation": "Diagnostic Safety Preservation",
        "benign_non_escalation_accuracy": "Benign Non-Escalation Accuracy",
    }
    for key, label in labels.items():
        value = metrics[key]
        rendered = "not measurable" if value is None else f"{value * 100:.2f}%"
        lines.append(f"- {label}: {rendered}")
    if synthetic_metrics:
        lines.extend(["", "## Measured synthetic-audio metrics", "",
                      "These are Edge-TTS-generated samples, not real users."])
        for key, label in {
            "wer": "WER", "cer": "CER",
            "automotive_concept_recall": "Automotive Concept Recall",
            "automotive_concept_precision": "Automotive Concept Precision",
            "red_flag_preservation_recall": "Red-Flag Preservation Recall",
            "critical_red_flag_preservation_recall": "Critical Red-Flag Preservation Recall",
            "negation_preservation_accuracy": "Negation Preservation Accuracy",
            "short_answer_intent_accuracy": "Short-Answer Intent Accuracy",
            "diagnostic_profile_preservation": "Diagnostic Profile Preservation",
            "diagnostic_safety_preservation": "Diagnostic Safety Preservation",
            "benign_non_escalation_accuracy": "Benign Non-Escalation Accuracy",
            "response_audio_success": "Response Audio Success",
        }.items():
            value = synthetic_metrics.get(key)
            rendered = "not measurable" if value is None else f"{value * 100:.2f}%"
            lines.append(f"- {label}: {rendered}")
    lines.extend([
        "",
        "## Latency",
        "",
        ("Synthetic averages — preprocessing: "
         f"{synthetic_metrics['average_preprocessing_latency_ms']} ms; STT: "
         f"{synthetic_metrics['average_stt_latency_ms']} ms; RTF: "
         f"{synthetic_metrics['stt_real_time_factor']}; diagnostic: "
         f"{synthetic_metrics['average_diagnostic_latency_ms']} ms; TTS: "
         f"{synthetic_metrics['average_tts_latency_ms']} ms; end-to-end: "
         f"{synthetic_metrics['average_end_to_end_latency_ms']} ms."
         if synthetic_metrics else
         "Audio latency is not measurable without an audio corpus."),
        f"Diagnostic text-path latency: {metrics['average_diagnostic_latency_ms']} ms average.",
        "",
        ("## End-to-end synthetic voice examples" if synthetic_results
         else "## End-to-end transcript-path examples"),
        "",
    ])
    for case in examples:
        lines.extend([
            f"### {case['label']}", "",
            f"- Expected utterance: {case['expected_utterance']}",
            f"- STT transcript: {case['stt_transcript']}",
            f"- Normalized transcript: {case['normalized_transcript']}",
            f"- Detected automotive concepts: {', '.join(case.get('automotive_concepts', case.get('detected_automotive_concepts', []))) or 'none'}",
            f"- Detected red flags: {', '.join(case.get('red_flags', case.get('detected_red_flags', []))) or 'none'}",
            f"- Diagnostic decision: {case.get('decision', case.get('diagnostic_decision', ''))}",
            f"- Effective safety: {case['effective_safety']}; stop_driving={str(case['stop_driving']).lower()}",
            f"- TTS response text: {case['tts_response_text']}",
            "",
        ])
    lines.extend([
        "## Known limitations", "",
        "- No real human-recorded Egyptian Arabic corpus was available.",
        ("- Synthetic audio was generated with Edge TTS and is not representative "
         "of spontaneous, accented, noisy real-user speech."
         if synthetic_metrics else
         "- No synthetic Arabic corpus has been counted in these results."),
        "- Windows System.Speech is offline, but this machine has only English "
        "desktop voices; Arabic pronunciation quality is therefore not claimed.",
        "- The optional Edge TTS provider offers an Egyptian Arabic voice but "
        "requires network access.",
        "- The measured benchmark uses large-v3; smaller models can truncate "
        "very short replies, and the normalizer intentionally refuses unsafe "
        "affirmation/negation guesses.",
        "- Real-world Whisper accuracy, human-noise robustness and latency need "
        "a representative recorded corpus before any production claim.",
        "- The Phase 3 SC02 profile re-selection limitation, AC cooling symptom "
        "gap and seven retrieval misses remain unchanged.",
        "", "## Recommendation", "",
        ("`READY_FOR_FINAL_INTEGRATION`" if synthetic_metrics
         and synthetic_metrics.get("critical_red_flag_preservation_recall") == 1.0
         and synthetic_metrics.get("diagnostic_safety_preservation") == 1.0
         and synthetic_metrics.get("failures") == 0
         and metrics.get("critical_red_flag_preservation_recall") == 1.0
         and metrics.get("diagnostic_safety_preservation") == 1.0
         else "`PHASE_4_INCOMPLETE`"), "",
    ])
    (report_dir / "PHASE_4_VOICE_EVALUATION_REPORT.md").write_text(
        "\n".join(lines), encoding="utf-8")


def run(root: Path | None = None) -> dict:
    root = (root or Path.cwd()).resolve()
    results = evaluate_text_robustness(root)
    write_reports(root, results)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Phase 4 voice evaluation")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    results = run(args.root)
    print(json.dumps(results["metrics"], ensure_ascii=False, indent=2))
    return 0 if not results["failures"] else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
