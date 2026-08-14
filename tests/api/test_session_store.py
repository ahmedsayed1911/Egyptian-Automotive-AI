from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.api.errors import ApiError
from src.api.store import InMemorySessionStore
from src.diagnostic.engine import DiagnosticEngine


def test_session_ttl_removes_engine_state(api_engine: DiagnosticEngine):
    monotonic = [100.0]
    wall = [datetime(2026, 8, 14, 12, 0, tzinfo=timezone.utc)]
    store = InMemorySessionStore(
        api_engine,
        ttl_seconds=60,
        clock=lambda: monotonic[0],
        utcnow=lambda: wall[0],
    )
    record = store.create()
    assert record.session_id in api_engine.sessions
    monotonic[0] += 61
    wall[0] += timedelta(seconds=61)
    with pytest.raises(ApiError) as caught:
        store.get(record.session_id)
    assert caught.value.code == "SESSION_NOT_FOUND"
    assert record.session_id not in api_engine.sessions


def test_session_touch_extends_expiry(api_engine: DiagnosticEngine):
    monotonic = [100.0]
    wall = [datetime(2026, 8, 14, 12, 0, tzinfo=timezone.utc)]
    store = InMemorySessionStore(
        api_engine,
        ttl_seconds=60,
        clock=lambda: monotonic[0],
        utcnow=lambda: wall[0],
    )
    record = store.create()
    first_expiry = record.expires_at
    monotonic[0] += 30
    wall[0] += timedelta(seconds=30)
    touched = store.get(record.session_id)
    assert touched.expires_at > first_expiry
    monotonic[0] += 31
    assert store.get(record.session_id).session_id == record.session_id
    store.clear()
