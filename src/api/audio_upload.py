"""Streaming upload validation based on bytes, not names or MIME claims."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

from .config import ApiConfig
from .errors import ApiError


_MEDIA_TYPES = {
    "wav": {"audio/wav", "audio/x-wav", "audio/wave"},
    "mp3": {"audio/mpeg", "audio/mp3"},
    "m4a": {"audio/mp4", "audio/x-m4a", "video/mp4"},
    "flac": {"audio/flac", "audio/x-flac"},
    "webm": {"audio/webm", "video/webm"},
    "ogg": {"audio/ogg", "application/ogg"},
}
_GENERIC_MEDIA_TYPES = {"", "application/octet-stream"}


@dataclass(frozen=True)
class ValidatedAudioUpload:
    path: Path
    declared_media_type: str
    detected_container: str
    size_bytes: int

    def debug_dict(self) -> dict[str, str | int]:
        return {
            "declared_media_type": self.declared_media_type,
            "detected_container": self.detected_container,
            "size_bytes": self.size_bytes,
        }


def detect_audio_container(header: bytes) -> str | None:
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE":
        return "wav"
    if header.startswith(b"fLaC"):
        return "flac"
    if header.startswith(b"ID3") or (
        len(header) >= 2 and header[0] == 0xFF and (header[1] & 0xE0) == 0xE0
    ):
        return "mp3"
    if len(header) >= 12 and header[4:8] == b"ftyp":
        return "m4a"
    if header.startswith(b"\x1aE\xdf\xa3"):
        return "webm"
    if header.startswith(b"OggS"):
        return "ogg"
    return None


async def save_validated_upload(
    upload: UploadFile, config: ApiConfig
) -> ValidatedAudioUpload:
    """Stream an upload to a private temp file with bounded memory and size."""
    handle = tempfile.NamedTemporaryFile(
        prefix="automotive-upload-", suffix=".pending", delete=False
    )
    path = Path(handle.name)
    total = 0
    header = bytearray()
    try:
        while True:
            chunk = await upload.read(64 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > config.max_audio_bytes:
                raise ApiError(
                    413,
                    "AUDIO_TOO_LARGE",
                    "The audio upload exceeds the configured size limit.",
                    details={"maximum_bytes": config.max_audio_bytes},
                )
            if len(header) < 64:
                header.extend(chunk[: 64 - len(header)])
            handle.write(chunk)
        handle.flush()
        handle.close()
        if total == 0:
            raise ApiError(400, "EMPTY_AUDIO", "The uploaded audio file is empty.")
        container = detect_audio_container(bytes(header))
        if container is None:
            raise ApiError(
                415,
                "UNSUPPORTED_AUDIO_FORMAT",
                "The uploaded bytes are not a supported audio container.",
            )
        declared_media_type = (upload.content_type or "").strip().lower()
        claimed = declared_media_type.split(";", 1)[0]
        if claimed not in _GENERIC_MEDIA_TYPES and claimed not in _MEDIA_TYPES[container]:
            raise ApiError(
                415,
                "AUDIO_TYPE_MISMATCH",
                "The declared media type does not match the audio container.",
                details={"detected_format": container},
            )
        # Preserve the real container. A WebM/Opus upload named as WAV is
        # misleading in traces and makes decoding rely on probing heuristics.
        final_path = path.with_suffix(f".{container}")
        path.replace(final_path)
        return ValidatedAudioUpload(
            path=final_path,
            declared_media_type=declared_media_type,
            detected_container=container,
            size_bytes=total,
        )
    except Exception:
        handle.close()
        path.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()
