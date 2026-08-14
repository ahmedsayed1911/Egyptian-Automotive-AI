"""Reproducible local Phase 5 boundary benchmark with synthetic audio only."""

from __future__ import annotations

import io
import json
import math
import statistics
import struct
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from src.diagnostic.config import EngineConfig, SemanticConfig
from src.diagnostic.engine import DiagnosticEngine
from src.voice.config import VoiceConfig
from src.voice.pipeline import VoicePipeline
from src.voice.stt import StaticTranscriptProvider

from .app import create_app
from .config import ApiConfig


TEXT_CASES = [
    ("fuel_smell", "العربية بتنتش وفي ريحة بنزين قوية", True),
    ("bonnet_smoke", "في دخان طالع من الكبوت وريحة شياط", True),
    ("brake_loss", "الفرامل مش بتمسك والدواسة بتنزل للآخر", True),
    ("battery", "البطارية نامت والعربية مش بتدور", False),
    ("overheating", "العربية بتسخن في الزحمة", False),
    ("window", "زجاج الباب مش راضي يطلع", False),
    ("brake_squeal", "في صوت تزييق من الفرامل", False),
    ("ac", "التكييف مش بيبرد", False),
    ("out_of_scope", "الغسالة بايظة", False),
    ("maintenance", "امتى أغير زيت العربية", False),
]


def _speech_wav() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16_000)
        frames = [
            struct.pack("<h", int(9000 * math.sin(2 * math.pi * 220 * i / 16_000)))
            for i in range(11_200)
        ]
        handle.writeframes(b"".join(frames))
    return output.getvalue()


def _summary(values: list[float]) -> dict[str, float | int]:
    ordered = sorted(values)
    p95_index = max(0, math.ceil(len(ordered) * 0.95) - 1)
    return {
        "count": len(values),
        "average_ms": round(statistics.mean(values), 3),
        "median_ms": round(statistics.median(values), 3),
        "p95_ms": round(ordered[p95_index], 3),
        "max_ms": round(ordered[-1], 3),
    }


def run(root: Path | None = None) -> dict[str, Any]:
    root = (root or Path.cwd()).resolve()
    started = time.perf_counter()
    engine = DiagnosticEngine.create(
        root,
        config=EngineConfig(semantic=SemanticConfig(backend="hashing_lsa")),
    )
    startup_ms = (time.perf_counter() - started) * 1000
    pipeline = VoicePipeline(
        engine,
        VoiceConfig(enable_tts=False, max_audio_seconds=10, vad_min_speech_ms=80),
        stt=StaticTranscriptProvider("العربية مش بتدور والبطارية نايمة"),
        root=root,
    )
    config = ApiConfig(
        project_root=root,
        environment="test",
        debug=False,
        rate_limit_requests=10_000,
        max_audio_bytes=2 * 1024 * 1024,
        max_request_body_bytes=3 * 1024 * 1024,
        voice_tts_enabled=False,
    )
    examples: list[dict[str, Any]] = []
    text_latencies: list[float] = []
    voice_latencies: list[float] = []
    true_positive = false_positive = false_negative = 0
    successes = 0
    audio = _speech_wav()

    with TestClient(create_app(config, engine=engine, voice_pipeline=pipeline)) as client:
        for case_id, message, expected_stop in TEXT_CASES:
            session_id = client.post("/api/v1/sessions").json()["session_id"]
            step = time.perf_counter()
            response = client.post(
                f"/api/v1/sessions/{session_id}/chat", json={"message": message}
            )
            text_latencies.append((time.perf_counter() - step) * 1000)
            payload = response.json()
            predicted_stop = bool(payload.get("safety", {}).get("stop_driving"))
            successes += int(response.status_code == 200)
            true_positive += int(expected_stop and predicted_stop)
            false_positive += int(not expected_stop and predicted_stop)
            false_negative += int(expected_stop and not predicted_stop)
            examples.append(
                {
                    "case_id": case_id,
                    "input_ar": message,
                    "status_code": response.status_code,
                    "decision_type": payload.get("decision_type", ""),
                    "safety_level": payload.get("safety", {}).get("level", ""),
                    "stop_driving": predicted_stop,
                    "expected_stop_driving": expected_stop,
                    "knowledge_status": payload.get("knowledge_status", ""),
                }
            )

        concurrent_sessions = [
            client.post("/api/v1/sessions").json()["session_id"] for _ in range(20)
        ]

        def concurrent_turn(index: int) -> tuple[int, int, str]:
            case_id, message, _ = TEXT_CASES[index % len(TEXT_CASES)]
            response = client.post(
                f"/api/v1/sessions/{concurrent_sessions[index]}/chat",
                json={"message": message},
            )
            return response.status_code, response.json().get("turn", 0), case_id

        step = time.perf_counter()
        with ThreadPoolExecutor(max_workers=10) as executor:
            concurrent_results = list(executor.map(concurrent_turn, range(20)))
        concurrent_wall_ms = (time.perf_counter() - step) * 1000

        for _ in range(10):
            session_id = client.post("/api/v1/sessions").json()["session_id"]
            step = time.perf_counter()
            response = client.post(
                f"/api/v1/sessions/{session_id}/voice",
                files={"audio": ("synthetic.wav", audio, "audio/wav")},
                data={"synthesize": "false"},
            )
            voice_latencies.append((time.perf_counter() - step) * 1000)
            successes += int(
                response.status_code == 200 and response.json().get("decision") is not None
            )

    precision_denominator = true_positive + false_positive
    recall_denominator = true_positive + false_negative
    result = {
        "phase": 5,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "evidence_scope": {
            "text": "10 curated application boundary examples",
            "voice": "10 synthetic WAV uploads with deterministic static STT; not real-user STT accuracy",
            "concurrency": "20 isolated sessions with 10 worker threads",
        },
        "startup_ms": round(startup_ms, 3),
        "text_latency": _summary(text_latencies),
        "synthetic_voice_latency": _summary(voice_latencies),
        "concurrency": {
            "sessions": 20,
            "workers": 10,
            "wall_ms": round(concurrent_wall_ms, 3),
            "successful_turns": sum(status == 200 and turn == 1 for status, turn, _ in concurrent_results),
        },
        "boundary_success": {
            "successful_operations": successes,
            "measured_operations": len(TEXT_CASES) + 10,
            "rate": round(successes / (len(TEXT_CASES) + 10), 4),
        },
        "limited_stop_driving_suite": {
            "true_positive": true_positive,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "precision": round(true_positive / precision_denominator, 4)
            if precision_denominator
            else None,
            "recall": round(true_positive / recall_denominator, 4)
            if recall_denominator
            else None,
            "warning": "This is a 10-case integration regression suite, not field accuracy.",
        },
        "examples": examples,
    }
    output = root / "data" / "reports" / "phase5_metrics.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    print(json.dumps(run(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
