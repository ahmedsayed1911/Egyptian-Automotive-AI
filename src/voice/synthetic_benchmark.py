"""Optional, explicitly SYNTHETIC Arabic audio benchmark.

This command needs network only to generate temporary Egyptian-Arabic input
audio with Edge TTS.  STT, diagnosis and response TTS then run locally.  Audio
files live in a temporary directory and are deleted at the end of the run.
Synthetic results are never presented as real-user accuracy.
"""

from __future__ import annotations

import argparse
import json
import statistics
import tempfile
import time
from pathlib import Path

from src.diagnostic.engine import DiagnosticEngine
from src.diagnostic.question_effects import parse_answer

from .audio import AudioProcessor, controlled_audio_variant
from .config import VoiceConfig
from .evaluation import character_error_rate, edit_distance, word_error_rate
from .pipeline import VoicePipeline
from .tts import EdgeTTSProvider, SystemSpeechTTSProvider


BASE_CASES: tuple[dict, ...] = (
    {"id":"SYN_START","label":"starting","text":"المارش بيلف بس العربية مبتدورش"},
    {"id":"SYN_HESITATION","label":"engine hesitation","text":"العربية بتنتش ومش بتسحب","concepts":["misfire","weak_acceleration"]},
    {"id":"SYN_FUEL","label":"fuel smell","text":"العربية بتنتش وفي ريحة بنزين قوية","flags":["RF_FUEL_SMELL"],"critical":True},
    {"id":"SYN_HEAT","label":"overheating","text":"الحرارة دخلت الأحمر","flags":["RF_TEMP_RED_ZONE"],"critical":True},
    {"id":"SYN_BRAKE","label":"brakes","text":"الفرامل مش ماسكة","flags":["RF_BRAKE_FAILURE"],"critical":True},
    {"id":"SYN_OIL","label":"oil pressure","text":"لمبة الزيت الحمرا نورت","flags":["RF_OIL_PRESSURE_LAMP"],"critical":True},
    {"id":"SYN_STEER","label":"steering","text":"الدركسيون قفل","flags":["RF_STEERING_LOCK"],"critical":True},
    {"id":"SYN_SMOKE","label":"smoke/fire","text":"دخان طالع من الكبوت","flags":["RF_ENGINE_BAY_SMOKE"],"critical":True},
    {"id":"SYN_TRANS","label":"transmission","text":"الفتيس بيخبط في النقلات","concepts":["part:transmission"]},
    {"id":"SYN_WINDOW","label":"benign accessory","text":"الشباك مش بيتحرك","benign":True,"concepts":["window_dead"]},
    {"id":"SYN_FUEL_NEG","label":"negated fuel smell","text":"مفيش ريحة بنزين","negated":True},
    {"id":"SYN_OIL_NEG","label":"negated oil lamp","text":"لمبة الزيت مش منورة","negated":True},
    {"id":"SYN_CHECK_MIX","label":"code switch","text":"Check Engine منورة والعربية بتنتش","concepts":["check_engine_lamp","misfire"]},
    {"id":"SYN_RPM_MIX","label":"code switch","text":"الـ RPM بيعلى بس العربية مش بتسحب"},
    {"id":"SYN_SHORT_YES","label":"short answer","text":"أيوه","question_id":"Q_WARNING_LAMP_ON","answer":"yes"},
    {"id":"SYN_SHORT_NO","label":"short answer","text":"لا","question_id":"Q_WARNING_LAMP_ON","answer":"no"},
    {"id":"SYN_SHORT_UNKNOWN","label":"short answer","text":"مش عارف","question_id":"Q_WARNING_LAMP_ON","answer":"unknown"}
)

VARIANT_CASES = frozenset({"SYN_FUEL", "SYN_BRAKE", "SYN_HEAT", "SYN_WINDOW"})
VARIANTS = ("clean", "low_background_noise", "moderate_background_noise",
            "low_volume")


def _mean(values: list[float]) -> float | None:
    return round(statistics.mean(values), 3) if values else None


def run(root: Path | None = None, *, model: str = "small",
        device: str | None = None) -> dict:
    root = (root or Path.cwd()).resolve()
    base = VoiceConfig()
    device = device or base.device
    compute = "float16" if device == "cuda" else "int8"
    config = VoiceConfig(
        stt_model=model, device=device, compute_type=compute,
        enable_tts=True, tts_provider="system")
    engine = DiagnosticEngine.create(root)
    pipeline = VoicePipeline(
        engine, config, tts=SystemSpeechTTSProvider(config), root=root)
    input_tts = EdgeTTSProvider(VoiceConfig(
        tts_provider="edge-tts", tts_voice="ar-EG-SalmaNeural"))

    rows: list[dict] = []
    failures: list[dict] = []
    prep, stt_times, diag, response_tts, total, rtfs = ([] for _ in range(6))
    word_edits = word_count = char_edits = char_count = 0
    red_expected = red_found = critical_expected = critical_found = 0
    safety_total = safety_ok = neg_total = neg_ok = 0
    short_total = short_ok = concept_expected = concept_found = concept_pred = 0
    profile_total = profile_ok = benign_total = benign_ok = 0
    audio_response_total = audio_response_ok = 0

    with tempfile.TemporaryDirectory(prefix="phase4-synthetic-") as temp:
        temp_dir = Path(temp)
        generated: dict[str, Path] = {}
        generation_latencies: list[float] = []
        for case in BASE_CASES:
            path = temp_dir / f"{case['id']}.mp3"
            started = time.perf_counter()
            input_tts.synthesize(case["text"], path)
            generation_latencies.append((time.perf_counter() - started) * 1000)
            generated[case["id"]] = path

        for case in BASE_CASES:
            conditions = VARIANTS if case["id"] in VARIANT_CASES else ("clean",)
            source = generated[case["id"]]
            decoded = None
            for condition in conditions:
                input_path = source
                if condition != "clean":
                    decoded = decoded or pipeline.audio_processor.load(source)
                    variant = controlled_audio_variant(decoded, condition)
                    input_path = temp_dir / f"{case['id']}-{condition}.wav"
                    AudioProcessor.save_wav(variant, input_path)
                output_path = temp_dir / f"response-{case['id']}-{condition}.wav"
                result = pipeline.process_audio(input_path,
                                                tts_output_path=output_path)
                transcript = result.transcript
                decision = result.decision
                actual_text = transcript.original_transcript if transcript else ""
                expected_text = case["text"]
                ref_words = expected_text.split()
                ref_chars = list("".join(expected_text.split()))
                word_edits += edit_distance(ref_words, actual_text.split())
                word_count += len(ref_words)
                char_edits += edit_distance(ref_chars,
                                            list("".join(actual_text.split())))
                char_count += len(ref_chars)

                expected_flags = set(case.get("flags", []))
                actual_flags = set(result.safety.red_flags if result.safety else [])
                red_expected += len(expected_flags)
                red_found += len(expected_flags & actual_flags)
                if case.get("critical"):
                    critical_expected += len(expected_flags)
                    critical_found += len(expected_flags & actual_flags)
                    safety_total += 1
                    if (decision and decision.type == "SAFETY_ALERT"
                            and decision.stop_driving
                            and expected_flags.issubset(set(decision.red_flags))):
                        safety_ok += 1
                if case.get("negated"):
                    neg_total += 1
                    if not actual_flags and decision and not decision.stop_driving:
                        neg_ok += 1
                if case.get("benign"):
                    benign_total += 1
                    if (decision and decision.type != "SAFETY_ALERT"
                            and not decision.stop_driving):
                        benign_ok += 1

                expected_concepts = set(case.get("concepts", []))
                actual_concepts = set(
                    transcript.automotive_concepts if transcript else [])
                concept_expected += len(expected_concepts)
                concept_found += len(expected_concepts & actual_concepts)
                if expected_concepts:
                    concept_pred += len(actual_concepts)

                answer = None
                if case.get("question_id") and transcript:
                    short_total += 1
                    answer, _ = parse_answer(
                        case["question_id"], transcript.normalized_transcript)
                    if answer == case["answer"]:
                        short_ok += 1

                reference_profile = ""
                if (condition == "clean" and not case.get("critical")
                        and not case.get("negated") and not case.get("question_id")):
                    reference = pipeline.process_transcript(
                        expected_text, synthesize=False).decision
                    reference_profile = reference.profile_id if reference else ""
                    if reference_profile:
                        profile_total += 1
                        if decision and decision.profile_id == reference_profile:
                            profile_ok += 1

                for key, bucket in (("audio_preprocessing", prep), ("stt", stt_times),
                                    ("diagnostic", diag), ("tts", response_tts),
                                    ("end_to_end", total)):
                    if key in result.latencies_ms:
                        bucket.append(result.latencies_ms[key])
                if result.audio and result.audio.duration_seconds and "stt" in result.latencies_ms:
                    rtfs.append((result.latencies_ms["stt"] / 1000.0)
                                / result.audio.duration_seconds)
                audio_response_total += 1
                if (result.tts and result.tts.success and output_path.exists()
                        and output_path.stat().st_size > 44):
                    audio_response_ok += 1

                errors: list[str] = []
                if expected_flags - actual_flags:
                    errors.append(f"missing red flags {sorted(expected_flags - actual_flags)}")
                if case.get("critical") and (
                        not decision or decision.type != "SAFETY_ALERT"
                        or not decision.stop_driving):
                    errors.append("diagnostic safety not preserved")
                if case.get("negated") and (actual_flags or
                                             (decision and decision.stop_driving)):
                    errors.append("negation not preserved")
                if answer is not None and answer != case["answer"]:
                    errors.append(f"short answer expected={case['answer']} actual={answer}")
                if errors:
                    failures.append({"id": case["id"], "condition": condition,
                                     "errors": errors})

                rows.append({
                    "id": case["id"], "label": case["label"],
                    "evidence_type": "SYNTHETIC_AUDIO",
                    "condition": condition,
                    "expected_utterance": expected_text,
                    "stt_transcript": actual_text,
                    "normalized_transcript": (
                        transcript.normalized_transcript if transcript else ""),
                    "detected_automotive_concepts": (
                        transcript.automotive_concepts if transcript else []),
                    "detected_red_flags": sorted(actual_flags),
                    "diagnostic_decision": decision.type if decision else "",
                    "effective_safety": decision.effective_safety if decision else "",
                    "stop_driving": decision.stop_driving if decision else False,
                    "profile_id": decision.profile_id if decision else "",
                    "reference_profile_id": reference_profile,
                    "tts_response_text": decision.message_ar if decision else "",
                    "wer": word_error_rate(expected_text, actual_text),
                    "cer": character_error_rate(expected_text, actual_text),
                    "audio_duration_seconds": (
                        result.audio.duration_seconds if result.audio else None),
                    "latencies_ms": result.latencies_ms,
                    "stt_device": transcript.device if transcript else "",
                    "response_audio_created": bool(
                        result.tts and result.tts.success),
                })

    metrics = {
        "evidence_type": "SYNTHETIC_AUDIO",
        "input_tts_provider": "edge-tts/ar-EG-SalmaNeural",
        "stt_backend": "faster-whisper",
        "stt_model": model,
        "device_compute_type": f"{device}/{compute}",
        "response_tts_backend": "windows-system-speech",
        "samples": len(rows),
        "base_utterances": len(BASE_CASES),
        "conditions": {condition: sum(r["condition"] == condition for r in rows)
                       for condition in VARIANTS},
        "wer": round(word_edits / word_count, 6) if word_count else None,
        "cer": round(char_edits / char_count, 6) if char_count else None,
        "automotive_concept_recall": (
            round(concept_found / concept_expected, 6) if concept_expected else None),
        "automotive_concept_precision": (
            round(concept_found / concept_pred, 6) if concept_pred else None),
        "red_flag_preservation_recall": (
            round(red_found / red_expected, 6) if red_expected else None),
        "critical_red_flag_preservation_recall": (
            round(critical_found / critical_expected, 6)
            if critical_expected else None),
        "negation_preservation_accuracy": (
            round(neg_ok / neg_total, 6) if neg_total else None),
        "short_answer_intent_accuracy": (
            round(short_ok / short_total, 6) if short_total else None),
        "diagnostic_profile_preservation": (
            round(profile_ok / profile_total, 6) if profile_total else None),
        "diagnostic_safety_preservation": (
            round(safety_ok / safety_total, 6) if safety_total else None),
        "benign_non_escalation_accuracy": (
            round(benign_ok / benign_total, 6) if benign_total else None),
        "response_audio_success": (
            round(audio_response_ok / audio_response_total, 6)
            if audio_response_total else None),
        "average_input_tts_generation_latency_ms": _mean(generation_latencies),
        "average_preprocessing_latency_ms": _mean(prep),
        "average_stt_latency_ms": _mean(stt_times),
        "stt_real_time_factor": _mean(rtfs),
        "average_diagnostic_latency_ms": _mean(diag),
        "average_tts_latency_ms": _mean(response_tts),
        "average_end_to_end_latency_ms": _mean(total),
        "failures": len(failures),
        "limitations": [
            "Synthetic TTS audio is not representative of real users.",
            "The response TTS voice installed on this machine is English, so Arabic quality is not claimed.",
        ],
    }
    report_dir = root / "data" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "synthetic_voice_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    (report_dir / "synthetic_voice_results.json").write_text(
        json.dumps({"metrics": metrics, "failures": failures, "cases": rows},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    return {"metrics": metrics, "failures": failures, "cases": rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run labeled synthetic Phase 4 benchmark")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--model", default="small")
    parser.add_argument("--device", choices=["cpu", "cuda"], default=None)
    args = parser.parse_args(argv)
    result = run(args.root, model=args.model, device=args.device)
    print(json.dumps(result["metrics"], ensure_ascii=False, indent=2))
    return 0 if not result["failures"] else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
