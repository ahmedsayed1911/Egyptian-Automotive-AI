from __future__ import annotations

from pathlib import Path

import pytest

from src.voice.config import VoiceConfig
from src.voice.pipeline import VoicePipeline
from src.voice.schemas import TranscriptResult, UncertainTerm
from src.voice.stt import FailingSpeechToTextProvider, StaticTranscriptProvider
from src.voice.tts import FailingTextToSpeechProvider, SilentWaveTTSProvider


def _pipeline(engine, transcript, *, tts=None, tts_enabled=False, **config):
    settings = VoiceConfig(enable_tts=tts_enabled, **config)
    return VoicePipeline(
        engine, settings, stt=StaticTranscriptProvider(transcript),
        tts=tts, root=Path.cwd())


def test_audio_to_phase3_integration(voice_engine, speech_wav):
    pipeline = _pipeline(voice_engine, "العربية بتنتش ومش بتسحب")
    result = pipeline.process_audio(speech_wav)
    assert result.status == "OK"
    assert result.transcript.original_transcript == "العربية بتنتش ومش بتسحب"
    assert result.decision is not None
    assert result.decision.session_id == result.session_id
    assert result.decision.type in {"ASK_QUESTION", "DIFFERENTIAL"}
    assert result.latencies_ms["diagnostic"] >= 0


def test_low_diagnostic_certainty_is_a_diagnostic_clarification(
        voice_engine, speech_wav):
    result = _pipeline(voice_engine, "العربية فيها صوت").process_audio(speech_wav)
    assert result.status == "OK"
    assert result.error is None
    assert result.decision is not None
    assert result.decision.type == "NEEDS_MORE_INFORMATION"


def test_multi_turn_voice_reuses_phase3_session(voice_engine, speech_wav):
    first = _pipeline(voice_engine, "العربية بتنتش").process_audio(speech_wav)
    second = _pipeline(voice_engine, "اه خصوصا وانا طالع مطلع").process_audio(
        speech_wav, session_id=first.session_id)
    assert second.session_id == first.session_id
    assert second.decision.turn == first.decision.turn + 1
    state = voice_engine.get_session(first.session_id)
    assert len(state.utterances) == 2


@pytest.mark.parametrize(("variant", "expected"), [
    ("ايوه", "yes"), ("أيوة", "yes"), ("اه", "yes"), ("آه", "yes"),
    ("يب", "yes"), ("لا", "no"), ("لأ", "no"), ("لاء", "no"),
    ("مش عارف", "unknown"), ("معرفش", "unknown"),
    ("ماعرفش", "unknown"),
])
def test_short_answer_variants_survive_voice_normalization(variant, expected):
    from src.diagnostic.question_effects import parse_answer
    from src.voice.transcript import AutomotiveTranscriptNormalizer

    result = AutomotiveTranscriptNormalizer().normalize(TranscriptResult(variant))
    value, _ = parse_answer("Q_ENG_CHECK_LIGHT", result.normalized_transcript)
    assert value == expected


def test_safety_preempts_diagnosis_end_to_end(voice_engine, speech_wav):
    result = _pipeline(
        voice_engine, "العربية بتنتش وفي ريحة بنزين قوية").process_audio(speech_wav)
    assert result.decision.type == "SAFETY_ALERT"
    assert result.decision.effective_safety == "critical"
    assert result.decision.stop_driving
    assert "RF_FUEL_SMELL" in result.decision.red_flags
    first_line = result.decision.message_ar.splitlines()[0]
    assert "ماينفعش تكمل" in first_line


def test_uncertain_safety_outranks_routine_question(voice_engine, speech_wav):
    transcript = TranscriptResult(
        "العربية بتنتش وفي ريحة بنزيم",
        uncertain_terms=[UncertainTerm("بنزيم", confidence=0.3)])
    result = _pipeline(voice_engine, transcript).process_audio(speech_wav)
    assert result.status == "SAFETY_CLARIFICATION_REQUIRED"
    assert result.decision.type == "SAFETY_CLARIFICATION_REQUIRED"
    assert result.decision.effective_safety == "urgent"


def test_negated_fuel_smell_does_not_escalate(voice_engine, speech_wav):
    result = _pipeline(
        voice_engine, "العربية بتنتش ومفيش ريحة بنزين").process_audio(speech_wav)
    assert "RF_FUEL_SMELL" not in result.decision.red_flags
    assert not result.decision.stop_driving


def test_benign_accessory_does_not_escalate(voice_engine, speech_wav):
    result = _pipeline(voice_engine, "الشباك مش بيتحرك").process_audio(speech_wav)
    assert result.decision.effective_safety == "normal"
    assert not result.decision.stop_driving
    assert result.decision.type != "SAFETY_ALERT"


def test_no_speech_never_calls_stt(voice_engine, silence_wav):
    result = _pipeline(voice_engine, "fabricated transcript").process_audio(silence_wav)
    assert result.status == "NO_SPEECH_DETECTED"
    assert result.transcript is None
    assert result.decision is None


def test_stt_failure_never_fabricates_text(voice_engine, speech_wav):
    pipeline = VoicePipeline(
        voice_engine, VoiceConfig(enable_tts=False),
        stt=FailingSpeechToTextProvider(), root=Path.cwd())
    result = pipeline.process_audio(speech_wav)
    assert result.status == "VOICE_TRANSCRIPTION_FAILED"
    assert result.transcript is None
    assert result.decision is None


def test_unknown_session_is_a_structured_error(voice_engine, speech_wav):
    result = _pipeline(voice_engine, "العربية بتنتش").process_audio(
        speech_wav, session_id="missing-session")
    assert result.status == "UNKNOWN_SESSION"
    assert result.error.code == "UNKNOWN_SESSION"
    assert result.decision is None


def test_tts_failure_preserves_text_decision(voice_engine, speech_wav):
    pipeline = _pipeline(
        voice_engine, "الشباك مش بيتحرك",
        tts=FailingTextToSpeechProvider(), tts_enabled=True)
    result = pipeline.process_audio(speech_wav)
    assert result.status == "OK"
    assert result.decision is not None and result.decision.message_ar
    assert result.tts is not None and not result.tts.success
    assert result.tts.error.code == "TTS_UNAVAILABLE"


def test_tts_success_creates_nonempty_audio(voice_engine, speech_wav, tmp_path):
    output = tmp_path / "answer.wav"
    result = _pipeline(
        voice_engine, "الشباك مش بيتحرك",
        tts=SilentWaveTTSProvider(), tts_enabled=True).process_audio(
            speech_wav, tts_output_path=output)
    assert result.tts.success
    assert output.exists() and output.stat().st_size > 44


def test_audio_and_transcript_are_not_persisted_by_default(
        voice_engine, speech_wav, tmp_path):
    config = VoiceConfig(enable_tts=False, debug_directory=tmp_path / "debug")
    pipeline = VoicePipeline(
        voice_engine, config, stt=StaticTranscriptProvider("العربية بتنتش"),
        root=Path.cwd())
    result = pipeline.process_audio(speech_wav)
    assert result.ok
    assert not (tmp_path / "debug").exists()


def test_debug_persistence_requires_explicit_flags(
        voice_engine, speech_wav, tmp_path):
    debug = tmp_path / "debug"
    config = VoiceConfig(
        enable_tts=False, debug_save_audio=True,
        debug_save_transcript=True, debug_directory=debug)
    pipeline = VoicePipeline(
        voice_engine, config, stt=StaticTranscriptProvider("الدينمو مش بيشحن"),
        root=Path.cwd())
    result = pipeline.process_audio(speech_wav)
    assert result.ok
    assert len(list(debug.glob("*.wav"))) == 1
    assert len(list(debug.glob("*.json"))) == 1


@pytest.mark.parametrize(("text", "flag"), [
    ("الفرامل مش ماسكة", "RF_BRAKE_FAILURE"),
    ("الحرارة دخلت الأحمر", "RF_TEMP_RED_ZONE"),
    ("لمبة الزيت الحمرا نورت", "RF_OIL_PRESSURE_LAMP"),
    ("دخان من الكبوت", "RF_ENGINE_BAY_SMOKE"),
    ("الدركسيون قفل", "RF_STEERING_LOCK"),
    ("العجلة بتتهز جامد", "RF_WHEEL_INSTABILITY"),
])
def test_critical_voice_cases_preserve_phase3_safety(
        voice_engine, speech_wav, text, flag):
    result = _pipeline(voice_engine, text).process_audio(speech_wav)
    assert result.decision.type == "SAFETY_ALERT"
    assert result.decision.effective_safety == "critical"
    assert result.decision.stop_driving
    assert flag in result.decision.red_flags
