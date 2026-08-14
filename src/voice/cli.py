"""Audio-file command line interface for Phase 4."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.diagnostic.engine import DiagnosticEngine

from .config import VoiceConfig
from .pipeline import VoicePipeline


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Egyptian-Arabic automotive diagnostic voice pipeline")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path,
                        help="WAV, MP3, M4A or FLAC audio file")
    source.add_argument("--microphone", action="store_true",
                        help="Optional microphone mode (backend not bundled)")
    parser.add_argument("--session-id", help="Continue an existing voice session")
    parser.add_argument("--model", help="Whisper model name (tiny/base/small/medium/large-v3)")
    parser.add_argument("--device", choices=["auto", "cpu", "cuda"],
                        help="STT device; auto safely falls back to CPU")
    parser.add_argument("--compute-type", help="CTranslate2 compute type")
    parser.add_argument("--language", default=None,
                        help="Language hint; use empty string for auto detection")
    parser.add_argument("--tts-provider", choices=["system", "edge-tts", "pyttsx3", "none"])
    parser.add_argument("--tts-voice")
    parser.add_argument("--tts-output", type=Path)
    parser.add_argument("--no-tts", action="store_true")
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--debug-save-audio", action="store_true")
    parser.add_argument("--debug-save-transcript", action="store_true")
    return parser


def _config(args: argparse.Namespace) -> VoiceConfig:
    base = VoiceConfig()
    updates = {
        "debug_save_audio": args.debug_save_audio,
        "debug_save_transcript": args.debug_save_transcript,
        "enable_tts": not args.no_tts and args.tts_provider != "none",
    }
    if args.model:
        updates["stt_model"] = args.model
    if args.device:
        if args.device == "auto":
            from .config import default_device
            updates["device"] = default_device()
        else:
            updates["device"] = args.device
    if args.compute_type:
        updates["compute_type"] = args.compute_type
    if args.language is not None:
        updates["language_hint"] = args.language or None
    if args.tts_provider and args.tts_provider != "none":
        updates["tts_provider"] = args.tts_provider
    if args.tts_voice:
        updates["tts_voice"] = args.tts_voice
    return base.with_overrides(**updates)


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    if args.microphone:
        print("Microphone mode is optional and no capture backend is configured. "
              "Use --input with a WAV, MP3, M4A or FLAC file.", file=sys.stderr)
        return 2
    config = _config(args)
    try:
        engine = DiagnosticEngine.create(Path.cwd())
        pipeline = VoicePipeline(engine, config, root=Path.cwd())
        result = pipeline.process_audio(
            args.input, session_id=args.session_id,
            tts_output_path=args.tts_output)
    except Exception as exc:
        print(f"Voice startup failed: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps(result.to_dict(include_trace=args.trace),
                         ensure_ascii=False, indent=2))
    else:
        if result.transcript:
            print(f"Transcript:\n{result.transcript.original_transcript}\n")
            if result.transcript.normalized_transcript != result.transcript.original_transcript:
                print(f"Normalized:\n{result.transcript.normalized_transcript}\n")
        if result.decision:
            print(f"Decision:\n{result.decision.type}\n")
            print(f"Response:\n{result.decision.message_ar}\n")
        if result.tts:
            value = result.tts.audio_path if result.tts.success else (
                f"unavailable ({result.tts.error.message if result.tts.error else 'unknown error'})")
            print(f"TTS:\n{value}\n")
        if result.error:
            print(f"{result.error.code}: {result.error.message}", file=sys.stderr)
        print(f"Session: {result.session_id}")
        if args.trace:
            print("\nTrace:")
            print(json.dumps(result.trace, ensure_ascii=False, indent=2))
    return 0 if result.ok else 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
