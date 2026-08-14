"""In-memory lifecycle stores; no user conversation or audio is persisted."""

from __future__ import annotations

import secrets
import shutil
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterator

from src.diagnostic.engine import DiagnosticEngine

from .errors import unknown_session


def _utc_iso(timestamp: datetime) -> str:
    return timestamp.astimezone(timezone.utc).isoformat()


@dataclass
class SessionRecord:
    session_id: str
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class InMemorySessionStore:
    """TTL session registry that coordinates access to engine-owned state."""

    def __init__(
        self,
        engine: DiagnosticEngine,
        ttl_seconds: int,
        *,
        clock: Callable[[], float] = time.monotonic,
        utcnow: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self.engine = engine
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._utcnow = utcnow
        self._records: dict[str, tuple[SessionRecord, float]] = {}
        self._session_locks: dict[str, threading.RLock] = {}
        self._lock = threading.RLock()

    def create(self) -> SessionRecord:
        with self._lock:
            self._purge_expired_locked()
            session_id = self.engine.start_session()
            now = self._utcnow()
            record = SessionRecord(
                session_id=session_id,
                created_at=now,
                updated_at=now,
                expires_at=now + timedelta(seconds=self.ttl_seconds),
            )
            self._records[session_id] = (record, self._clock() + self.ttl_seconds)
            self._session_locks[session_id] = threading.RLock()
            return record

    def get(self, session_id: str, *, touch: bool = True) -> SessionRecord:
        with self._lock:
            self._purge_expired_locked()
            pair = self._records.get(session_id)
            if pair is None:
                raise unknown_session(session_id)
            record, _ = pair
            if touch:
                self._touch_locked(record)
            return record

    @contextmanager
    def guard(self, session_id: str) -> Iterator[SessionRecord]:
        with self._lock:
            self._purge_expired_locked()
            session_lock = self._session_locks.get(session_id)
            if session_lock is None:
                raise unknown_session(session_id)
        with session_lock:
            with self._lock:
                pair = self._records.get(session_id)
                if pair is None or pair[1] <= self._clock():
                    self._remove_locked(session_id)
                    raise unknown_session(session_id)
                record = pair[0]
                self._touch_locked(record)
            yield record
            with self._lock:
                if session_id in self._records:
                    self._touch_locked(record)

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._purge_expired_locked()
            session_lock = self._session_locks.get(session_id)
            if session_lock is None:
                raise unknown_session(session_id)
        with session_lock:
            with self._lock:
                if session_id not in self._records:
                    raise unknown_session(session_id)
                self._remove_locked(session_id)

    def reset(self, session_id: str) -> SessionRecord:
        self.delete(session_id)
        return self.create()

    def purge_expired(self) -> int:
        with self._lock:
            return self._purge_expired_locked()

    def clear(self) -> None:
        with self._lock:
            for session_id in list(self._records):
                self.engine.end_session(session_id)
            self._records.clear()
            self._session_locks.clear()

    def _touch_locked(self, record: SessionRecord) -> None:
        now = self._utcnow()
        record.updated_at = now
        record.expires_at = now + timedelta(seconds=self.ttl_seconds)
        self._records[record.session_id] = (
            record,
            self._clock() + self.ttl_seconds,
        )

    def _purge_expired_locked(self) -> int:
        now = self._clock()
        expired = [sid for sid, (_, deadline) in self._records.items() if deadline <= now]
        removed = 0
        for session_id in expired:
            session_lock = self._session_locks.get(session_id)
            if session_lock is not None and not session_lock.acquire(blocking=False):
                continue
            try:
                pair = self._records.get(session_id)
                if pair is not None and pair[1] <= self._clock():
                    self._remove_locked(session_id)
                    removed += 1
            finally:
                if session_lock is not None:
                    session_lock.release()
        return removed

    def _remove_locked(self, session_id: str) -> None:
        self.engine.end_session(session_id)
        self._records.pop(session_id, None)
        self._session_locks.pop(session_id, None)


@dataclass(frozen=True)
class AudioArtifact:
    token: str
    path: Path
    media_type: str
    deadline: float


class AudioArtifactStore:
    """Short-lived generated response audio with explicit shutdown cleanup."""

    def __init__(self, ttl_seconds: int, clock: Callable[[], float] = time.monotonic):
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self.directory = Path(tempfile.mkdtemp(prefix="automotive-api-audio-"))
        self._artifacts: dict[str, AudioArtifact] = {}
        self._lock = threading.Lock()

    def reserve(self, suffix: str) -> tuple[str, Path]:
        token = secrets.token_urlsafe(24)
        handle = tempfile.NamedTemporaryFile(
            prefix="response-", suffix=suffix, dir=self.directory, delete=False
        )
        handle.close()
        return token, Path(handle.name)

    def commit(self, token: str, path: Path, media_type: str) -> AudioArtifact:
        artifact = AudioArtifact(
            token=token,
            path=path.resolve(),
            media_type=media_type,
            deadline=self._clock() + self.ttl_seconds,
        )
        with self._lock:
            self._purge_locked()
            self._artifacts[token] = artifact
        return artifact

    def discard(self, token: str, path: Path) -> None:
        with self._lock:
            self._artifacts.pop(token, None)
        path.unlink(missing_ok=True)

    def get(self, token: str) -> AudioArtifact | None:
        with self._lock:
            self._purge_locked()
            artifact = self._artifacts.get(token)
            if artifact is None or not artifact.path.is_file():
                return None
            return artifact

    def cleanup(self) -> None:
        with self._lock:
            self._artifacts.clear()
        shutil.rmtree(self.directory, ignore_errors=True)

    def _purge_locked(self) -> None:
        now = self._clock()
        expired = [token for token, item in self._artifacts.items() if item.deadline <= now]
        for token in expired:
            item = self._artifacts.pop(token)
            item.path.unlink(missing_ok=True)


def record_to_dict(record: SessionRecord, engine: DiagnosticEngine) -> dict[str, object]:
    state = engine.get_session(record.session_id)
    return {
        "session_id": record.session_id,
        "created_at": _utc_iso(record.created_at),
        "updated_at": _utc_iso(record.updated_at),
        "expires_at": _utc_iso(record.expires_at),
        "turn": state.turn,
        "vehicle": state.vehicle.known_fields(),
    }
