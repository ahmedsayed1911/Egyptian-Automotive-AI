"""Fixtures for the Phase 2 knowledge tests.

The full 220-symptom build is expensive, so it is session-scoped and shared.
Everything else runs against hand-written miniatures.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.knowledge.builder import build_knowledge_base  # noqa: E402
from src.knowledge.schemas import (  # noqa: E402
    CauseRef,
    DiagnosticCheck,
    FollowUpQuestion,
    KBEntry,
    RecommendedAction,
)

PHASE1_DATASET = ROOT / "data" / "processed" / "automotive_faults_cleaned.xlsx"


@pytest.fixture(scope="session")
def built():
    """The real build. Skipped if Phase 1 has not been run in this checkout."""
    if not PHASE1_DATASET.exists():
        pytest.skip("Phase 1 cleaned dataset not present")
    return build_knowledge_base(PHASE1_DATASET)


@pytest.fixture(scope="session")
def entries(built):
    return built.kb.entries


@pytest.fixture
def mini_dataset(tmp_path: Path) -> Path:
    """A five-symptom stand-in with the columns the builder reads."""
    rows = [
        ("العربية مش عايزة تدور خالص ومبتنطقش", "Toyota Corolla 2018",
         "battery", "PLAUSIBLE", "CONSISTENT"),
        ("الفرامل هربت لتحت وبقت طرية ومش ممسكة", "Kia Cerato 2019",
         "brake_pads", "IMPLAUSIBLE", "MISMATCH"),
        ("العربية بتسخن مني جامد والحرارة بترفع بسرعة", "BMW 320i 2021",
         "spark_plugs", "IMPLAUSIBLE", "MISMATCH"),
        ("زجاج الباب مش راضي يطلع ولا ينزل خالص", "Skoda Octavia 2020",
         "window_motor", "PLAUSIBLE", "CONSISTENT"),
        ("في نتشة ورعة قوية في الموتور كأن في بوجيه قطع", "Nissan Sunny 2017",
         "spark_plugs", "PLAUSIBLE", "CONSISTENT"),
    ]
    frame = pd.DataFrame(
        [
            {
                "problem_original": p,
                "car_name": car,
                "diagnosis_components": comp,
                "problem_diagnosis_plausibility": pd_v,
                "diagnosis_solution_consistency": ds,
            }
            for p, car, comp, pd_v, ds in rows
        ]
    )
    path = tmp_path / "mini_cleaned.xlsx"
    frame.to_excel(path, index=False)
    return path


def make_entry(**overrides) -> KBEntry:
    """A minimal valid entry that individual tests then break on purpose."""
    base = dict(
        symptom_id="SYM9999",
        symptom="العربية بتنتش",
        normalized_symptom="العربية بتنتش",
        family="engine_performance",
        subsystem=["ignition"],
        possible_causes=[CauseRef("CAUSE_SPARK_PLUGS", "common")],
        follow_up_questions=[
            FollowUpQuestion("Q_ENG_UNDER_LOAD", "سؤال", "purpose")],
        diagnostic_checks=[
            DiagnosticCheck("CHK_OBD_SCAN", "فحص", "easy", True)],
        recommended_actions=[
            RecommendedAction("ACT_OBD_FIRST", "افحص", "soon",
                              "diagnostic_center")],
        service_type=["mechanic"],
        safety_level="attention",
    )
    base.update(overrides)
    return KBEntry(**base)
