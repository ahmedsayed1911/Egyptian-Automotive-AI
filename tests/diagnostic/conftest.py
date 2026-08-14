"""Shared fixtures for the Phase 3 engine tests.

The engine is session-scoped: building the retrieval index is the expensive
part and it is immutable once built. No test touches the network — the semantic
backend either finds a locally cached model or falls back to the offline
encoder, and both are exercised.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.diagnostic.config import (  # noqa: E402
    DEFAULT_CONFIG,
    EngineConfig,
    SemanticConfig,
    kb_path,
)
from src.diagnostic.engine import DiagnosticEngine  # noqa: E402
from src.diagnostic.knowledge_policy import load_knowledge  # noqa: E402

KB_PATH = kb_path(ROOT)


def pytest_configure(config):  # pragma: no cover - pytest hook
    config.addinivalue_line("markers", "slow: builds a retrieval index")


@pytest.fixture(scope="session")
def project_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def engine() -> DiagnosticEngine:
    if not KB_PATH.exists():
        pytest.skip("knowledge base not built")
    return DiagnosticEngine.create(root=ROOT)


@pytest.fixture(scope="session")
def offline_engine() -> DiagnosticEngine:
    """Engine forced onto the deterministic offline encoder.

    Proves the fallback path works on a machine with no cached model, which is
    the configuration CI will run in.
    """
    if not KB_PATH.exists():
        pytest.skip("knowledge base not built")
    config = EngineConfig(semantic=SemanticConfig(backend="hashing_lsa"))
    return DiagnosticEngine.create(root=ROOT, config=config)


@pytest.fixture(scope="session")
def knowledge_view():
    if not KB_PATH.exists():
        pytest.skip("knowledge base not built")
    return load_knowledge(KB_PATH, DEFAULT_CONFIG.policy)


@pytest.fixture
def session(engine: DiagnosticEngine):
    """A fresh session, cleaned up afterwards."""
    session_id = engine.start_session()
    yield session_id
    engine.end_session(session_id)


def converse(engine: DiagnosticEngine, messages: list[str]):
    """Run a whole conversation and return every decision."""
    session_id = engine.start_session()
    decisions = [engine.process(session_id, m) for m in messages]
    engine.end_session(session_id)
    return decisions


def cause_score(decision, cause_id: str):
    for cause in decision.possible_causes:
        if cause.cause_id == cause_id:
            return cause.score
    return None
