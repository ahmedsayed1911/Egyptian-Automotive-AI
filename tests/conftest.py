"""Shared synthetic fixtures.

Unit tests never touch the real 10k-row workbook — every fixture here is a
hand-written miniature that exercises one behaviour.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_quality.config import (  # noqa: E402
    COL_CAR,
    COL_DIAGNOSIS,
    COL_PROBLEM,
    COL_SERVICE,
    COL_SOLUTION,
)

MECHANIC = "ميكانيكي"
ELECTRICIAN = "كهربائي سيارات"


def record(car, problem, diagnosis, solution, service) -> dict[str, str]:
    return {
        COL_CAR: car,
        COL_PROBLEM: problem,
        COL_DIAGNOSIS: diagnosis,
        COL_SOLUTION: solution,
        COL_SERVICE: service,
    }


#: 12 rows, each planted to trip exactly one detector.
SYNTHETIC_ROWS: list[dict[str, str]] = [
    # 0 — clean electrical record
    record(
        "Toyota Corolla 2018",
        "البطارية بتنام مني بسرعة ومش مكملة يومين",
        "البطارية نامت وماتت خالص ومابتجمعش شحن",
        "غير البطارية بواحدة جديدة واكشف على دورة الشحن",
        ELECTRICIAN,
    ),
    # 1 — exact duplicate of row 0
    record(
        "Toyota Corolla 2018",
        "البطارية بتنام مني بسرعة ومش مكملة يومين",
        "البطارية نامت وماتت خالص ومابتجمعش شحن",
        "غير البطارية بواحدة جديدة واكشف على دورة الشحن",
        ELECTRICIAN,
    ),
    # 2 — normalized duplicate of row 0 (diacritics, Alef variants, spacing)
    record(
        "Toyota  Corolla 2018 ",
        "البطاريّة بتنام مني بسرعة ومش مكملة يومين",
        "البطاريه نامت وماتت خالص ومابتجمعش شحن",
        "غير البطاريه بواحدة جديدة واكشف على دورة الشحن",
        ELECTRICIAN,
    ),
    # 3 — hard mismatch: dead battery diagnosed, brake pads repaired
    record(
        "Hyundai Elantra 2020",
        "العربية مش عايزة تدور خالص ومبتنطقش",
        "البطارية نامت وماتت خالص ومابتجمعش شحن",
        "غير تيل الفرامل وامسح الطنابير",
        ELECTRICIAN,
    ),
    # 4 — partial mismatch: low brake fluid diagnosed, pads replaced
    record(
        "Kia Cerato 2019",
        "الفرامل هربت لتحت وبقت طرية ومش ممسكة",
        "نقص حاد في زيت الفرامل (الباكم)",
        "غير تيل الفرامل ونزل معاه طنابير جديدة",
        MECHANIC,
    ),
    # 5 — consistent ignition record
    record(
        "Nissan Sunny 2017",
        "في نتشة ورعة قوية في الموتور كأن في بوجيه قطع",
        "البوجيهات اتأكلت وعايزة تتغير",
        "غير طقم بوجيهات جديد يكون نضيف ومناسب للعربية",
        MECHANIC,
    ),
    # 6 — implausible: overheating symptom diagnosed as a gearbox fault
    record(
        "BMW 320i 2021",
        "العربية بتسخن مني جامد والحرارة بترفع بسرعة",
        "تروس الفتيس اتأكلت وفيه بوش جوه الفتيس",
        "اعمل صيانة كاملة للفتيس وغير الزيت",
        MECHANIC,
    ),
    # 7 — service type disagrees with the diagnosed component
    record(
        "Fiat Tipo 2019",
        "الدينامو مش بيشحن كويس والبطارية بتخلص بسرعة",
        "الدينامو بايظ ومش بيشحن البطارية",
        "غير الدينامو واكشف على حالة البطارية",
        MECHANIC,
    ),
    # 8 — safety critical: loss of braking
    record(
        "Chevrolet Optra 2016",
        "الفرامل هربت ومابتوقفش والدواسة بتنزل للأخر",
        "ماستر الفرامل العمومي باظ وبيهرب ضغط",
        "غير ماستر الفرامل العمومي وخد هواء من دورة الفرامل",
        MECHANIC,
    ),
    # 9 — safety critical: burning smell / fire risk
    record(
        "Renault Logan 2018",
        "العربية سخنت وطلعت ريحة شياط ودخان من الكبوت",
        "ضفيرة الكهرباء أو الأسلاك فيها قفلة وتالفة",
        "راجع على ضفيرة الكهرباء وصفي السلوك السايبة",
        ELECTRICIAN,
    ),
    # 10 — comfort-only fault, should stay `normal`
    record(
        "Skoda Octavia 2020",
        "زجاج الباب مش راضي يطلع ولا ينزل خالص",
        "باظت مكنة أو موتور الإزاز الكهرباء",
        "غير موتور مكنة الإزاز الكهرباء عشان يرجع يفتح ويقفل",
        ELECTRICIAN,
    ),
    # 11 — missing + placeholder + whitespace damage
    record("  ", "مش عارف", "", "   ", MECHANIC),
]


@pytest.fixture
def synthetic_frame() -> pd.DataFrame:
    return pd.DataFrame(SYNTHETIC_ROWS)


@pytest.fixture
def synthetic_xlsx(tmp_path: Path, synthetic_frame: pd.DataFrame) -> Path:
    path = tmp_path / "synthetic_faults.xlsx"
    synthetic_frame.to_excel(path, index=False)
    return path
