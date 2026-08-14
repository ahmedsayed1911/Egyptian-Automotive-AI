"""Pluggable Arabic-capable text-to-speech providers."""

from __future__ import annotations

import asyncio
import platform
import subprocess
import tempfile
import wave
from abc import ABC, abstractmethod
from pathlib import Path

from .config import VoiceConfig
from .schemas import TTSResult, VoiceError, VoiceProcessingError


class TextToSpeechProvider(ABC):
    name = "abstract"

    @abstractmethod
    def synthesize(self, text: str, output_path: str | Path) -> TTSResult:
        raise NotImplementedError


def _ps_literal(path: Path) -> str:
    return str(path.resolve()).replace("'", "''")


class SystemSpeechTTSProvider(TextToSpeechProvider):
    """Offline Windows SAPI provider; voice quality depends on installed voices."""

    name = "windows-system-speech"

    def __init__(self, config: VoiceConfig | None = None):
        self.config = config or VoiceConfig()

    def synthesize(self, text: str, output_path: str | Path) -> TTSResult:
        if platform.system() != "Windows":
            raise VoiceProcessingError(
                "TTS_UNAVAILABLE", "Windows System.Speech is not available.")
        if not text.strip():
            raise VoiceProcessingError("TTS_EMPTY_TEXT", "TTS text is empty.")
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".txt", delete=False) as tmp:
            tmp.write(text)
            text_path = Path(tmp.name)
        voice_select = ""
        if self.config.tts_voice:
            safe_voice = self.config.tts_voice.replace("'", "''")
            voice_select = f"$s.SelectVoice('{safe_voice}');"
        command = (
            "Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            f"{voice_select}$s.Rate={int(self.config.tts_rate)};"
            f"$s.SetOutputToWaveFile('{_ps_literal(path)}');"
            f"$t=[IO.File]::ReadAllText('{_ps_literal(text_path)}',"
            "[Text.Encoding]::UTF8);$s.Speak($t);$s.Dispose()"
        )
        try:
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 command], capture_output=True, text=True, timeout=120,
                check=False)
            if completed.returncode != 0 or not path.exists() or path.stat().st_size == 0:
                detail = (completed.stderr or completed.stdout).strip()
                raise VoiceProcessingError(
                    "TTS_UNAVAILABLE", f"System TTS failed: {detail}")
            duration = _wav_duration(path)
            return TTSResult(True, self.name, str(path.resolve()),
                             self.config.tts_voice or "system-default", duration)
        finally:
            text_path.unlink(missing_ok=True)


class EdgeTTSProvider(TextToSpeechProvider):
    """Optional high-quality Arabic provider; requires network, never paid API."""

    name = "edge-tts"

    def __init__(self, config: VoiceConfig | None = None):
        self.config = config or VoiceConfig()

    def synthesize(self, text: str, output_path: str | Path) -> TTSResult:
        try:
            import edge_tts
        except ImportError as exc:
            raise VoiceProcessingError(
                "TTS_UNAVAILABLE",
                "edge-tts is optional; install requirements-voice.txt.") from exc
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        voice = self.config.tts_voice or "ar-EG-SalmaNeural"

        async def _save() -> None:
            communicate = edge_tts.Communicate(text, voice)
            await communicate.save(str(path))

        try:
            asyncio.run(_save())
        except Exception as exc:
            raise VoiceProcessingError(
                "TTS_UNAVAILABLE", f"Edge TTS failed: {exc}",
                retryable=True) from exc
        if not path.exists() or path.stat().st_size == 0:
            raise VoiceProcessingError("TTS_UNAVAILABLE",
                                       "Edge TTS produced no audio.")
        return TTSResult(True, self.name, str(path.resolve()), voice, None)


class FailingTextToSpeechProvider(TextToSpeechProvider):
    name = "failing-test-provider"

    def synthesize(self, text: str, output_path: str | Path) -> TTSResult:
        raise VoiceProcessingError(
            "TTS_UNAVAILABLE", "Configured TTS provider failed.", retryable=True)


class SilentWaveTTSProvider(TextToSpeechProvider):
    """Deterministic test provider; never selected by application config."""

    name = "silent-wave-test-provider"

    def synthesize(self, text: str, output_path: str | Path) -> TTSResult:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(16_000)
            handle.writeframes(b"\x00\x00" * 1600)
        return TTSResult(True, self.name, str(path.resolve()), "test", 0.1)


def _wav_duration(path: Path) -> float | None:
    try:
        with wave.open(str(path), "rb") as handle:
            return handle.getnframes() / float(handle.getframerate())
    except (wave.Error, OSError, ZeroDivisionError):
        return None


def create_tts_provider(config: VoiceConfig) -> TextToSpeechProvider:
    name = config.tts_provider.strip().lower()
    if name in {"system", "windows", "sapi", "windows-system-speech"}:
        return SystemSpeechTTSProvider(config)
    if name in {"edge", "edge-tts"}:
        return EdgeTTSProvider(config)
    if name in {"none", "off", "disabled"}:
        raise VoiceProcessingError("TTS_UNAVAILABLE", "TTS is disabled.")
    if name == "pyttsx3":
        return Pyttsx3TTSProvider(config)
    raise VoiceProcessingError("TTS_UNAVAILABLE",
                               f"Unknown TTS provider: {config.tts_provider}")


class Pyttsx3TTSProvider(TextToSpeechProvider):
    name = "pyttsx3"

    def __init__(self, config: VoiceConfig | None = None):
        self.config = config or VoiceConfig()

    def synthesize(self, text: str, output_path: str | Path) -> TTSResult:
        try:
            import pyttsx3
        except ImportError as exc:
            raise VoiceProcessingError(
                "TTS_UNAVAILABLE", "pyttsx3 is not installed.") from exc
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            engine = pyttsx3.init()
            if self.config.tts_voice:
                engine.setProperty("voice", self.config.tts_voice)
            engine.save_to_file(text, str(path))
            engine.runAndWait()
        except Exception as exc:
            raise VoiceProcessingError(
                "TTS_UNAVAILABLE", f"pyttsx3 failed: {exc}") from exc
        if not path.exists() or path.stat().st_size == 0:
            raise VoiceProcessingError("TTS_UNAVAILABLE",
                                       "pyttsx3 produced no audio.")
        return TTSResult(True, self.name, str(path.resolve()),
                         self.config.tts_voice, _wav_duration(path))
