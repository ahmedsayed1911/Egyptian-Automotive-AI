"""Conservative Arabic / mixed Arabic-English text normalization.

Two levels are provided on purpose:

``normalize_text``
    The *stored* normalized form (``*_normalized`` columns). Safe for display
    and for downstream retrieval preparation. It removes noise (diacritics,
    tatweel, whitespace, orthographic Alef variants) but keeps the dialect
    intact.

``comparison_key``
    A strictly-internal, more aggressive key used only for duplicate and
    conflict detection. It additionally folds ``ة/ه`` and ``ه/ة`` style
    orthographic wobble and strips punctuation entirely.

Hard rule: Egyptian Arabic must **not** be rewritten into MSA. Negation
variants such as ``مابتسحبش`` / ``ما بتسحبش`` / ``مش بتسحب`` carry different
surface forms and are only merged by the explicit, opt-in
``NEGATION_EQUIVALENCE`` rule (off by default) — never silently.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable

# --------------------------------------------------------------------------
# Character classes
# --------------------------------------------------------------------------
ARABIC_LETTERS = r"ء-غف-يٱ-ۓ"

#: Harakat, tanween, superscript alef, Quranic annotation marks.
_DIACRITICS_RE = re.compile(
    r"[ؐ-ًؚ-ٰٟۖ-ۭ࣓-ࣣ࣡-ࣿ]"
)
_TATWEEL = "ـ"

#: Joiners and the soft hyphen: dropped outright, they sit *inside* words.
_JOINER_RE = re.compile(r"[­‌‍]")
#: Bidi marks / embeddings / isolates and the BOM. These sit *between* runs of
#: text, so they are replaced by a space — deleting them would weld two words
#: together (e.g. "في‏صوت" -> "فيصوت").
_INVISIBLE_RE = re.compile(
    r"[​‎‏‪-‮⁠-⁤⁪-⁯﻿]"
)

#: C0/C1 control characters, excluding tab and newline.
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

_ALEF_VARIANTS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا"})
_ALEF_MAKSURA = str.maketrans({"ى": "ي"})
_TEH_MARBUTA = str.maketrans({"ة": "ه"})
_HAMZA_SEATS = str.maketrans({"ؤ": "و", "ئ": "ي"})

#: Arabic-Indic and Extended Arabic-Indic digits -> ASCII digits.
_DIGITS = str.maketrans(
    {
        **{chr(0x0660 + i): str(i) for i in range(10)},
        **{chr(0x06F0 + i): str(i) for i in range(10)},
    }
)

_PUNCT_MAP = str.maketrans(
    {
        "،": ",",   # ،
        "؛": ";",   # ؛
        "؟": "?",   # ؟
        "٪": "%",   # ٪
        "٫": ".",   # ٫
        "٬": ",",   # ٬
        "٭": "*",   # ٭
        "«": '"',
        "»": '"',
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "–": "-",
        "—": "-",
        "…": ".",
        " ": " ",
    }
)

_REPEATED_PUNCT_RE = re.compile(r"([!?.,;:\-_*=~/\\])\1{1,}")
_SPACE_RE = re.compile(r"\s+")
#: Space wedged between an Arabic letter and a Latin letter/digit.
_ARABIC_LATIN_BOUNDARY = re.compile(
    rf"(?<=[{ARABIC_LETTERS}])(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])(?=[{ARABIC_LETTERS}])"
)
_PUNCT_STRIP_RE = re.compile(r"[^\w\s؀-ۿ]", flags=re.UNICODE)

#: Mojibake signatures: UTF-8 Arabic bytes decoded as latin-1/cp1252.
_MOJIBAKE_RE = re.compile(r"(?:Ø[-ÿ\x80-\xbf]|Ù[-ÿ\x80-\xbf]|Ã[-¿]|â€)")
_REPLACEMENT_CHAR = "�"

#: Values that look like data but carry no information.
PLACEHOLDER_VALUES = {
    "",
    "-",
    "--",
    "---",
    "n/a",
    "na",
    "nan",
    "none",
    "null",
    "nil",
    "unknown",
    "test",
    "tbd",
    "todo",
    "xxx",
    "xx",
    "??",
    "?",
    ".",
    "0",
    "no",
    "لا",
    "لا يوجد",
    "لايوجد",
    "غير معروف",
    "غير معلوم",
    "مش معروف",
    "مجهول",
    "بدون",
    "اختبار",
    "تجربة",
}

#: Opt-in, *controlled* Egyptian negation folding. NOT applied by default.
#: Used only when a caller explicitly asks for dialect-negation equivalence.
NEGATION_EQUIVALENCE: tuple[tuple[str, str], ...] = (
    (r"\bما\s*(?=[ء-ي])", "ما"),   # "ما بتسحبش" -> "مابتسحبش"
    (r"\bمش\s+", "مش "),
)


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------
def strip_invisible(text: str) -> str:
    """Remove zero-width joiners; turn bidi/control characters into spaces."""
    text = _JOINER_RE.sub("", text)
    text = _INVISIBLE_RE.sub(" ", text)
    return _CONTROL_RE.sub(" ", text)


def collapse_whitespace(text: str) -> str:
    """Trim and collapse every whitespace run into a single space."""
    return _SPACE_RE.sub(" ", text).strip()


def normalize_whitespace_only(value: object) -> str:
    """Minimal cleanup applied *before* any statistic is computed.

    Converts non-strings to ``""`` and collapses whitespace. This is the only
    transformation applied to the "as-loaded" view of the data, so that
    whitespace-only cells do not masquerade as content.
    """
    if value is None:
        return ""
    if not isinstance(value, str):
        # NaN / NaT / numbers coming out of Excel.
        if value != value:  # NaN check without importing numpy
            return ""
        value = str(value)
    return collapse_whitespace(strip_invisible(value))


def normalize_text(
    value: object,
    *,
    fold_alef: bool = True,
    fold_alef_maksura: bool = True,
    fold_teh_marbuta: bool = False,
    fold_hamza_seats: bool = False,
    normalize_digits: bool = True,
    lowercase_latin: bool = True,
    apply_negation_equivalence: bool = False,
) -> str:
    """Conservative normalization used for the stored ``*_normalized`` columns.

    Defaults deliberately keep ``ة`` and hamza seats intact: they can be
    meaningful in Egyptian Arabic and folding them is only needed for
    comparison keys.
    """
    text = normalize_whitespace_only(value)
    if not text:
        return ""

    text = unicodedata.normalize("NFKC", text)
    text = text.replace(_TATWEEL, "")
    text = _DIACRITICS_RE.sub("", text)

    if fold_alef:
        text = text.translate(_ALEF_VARIANTS)
    if fold_alef_maksura:
        text = text.translate(_ALEF_MAKSURA)
    if fold_teh_marbuta:
        text = text.translate(_TEH_MARBUTA)
    if fold_hamza_seats:
        text = text.translate(_HAMZA_SEATS)
    if normalize_digits:
        text = text.translate(_DIGITS)

    text = text.translate(_PUNCT_MAP)
    text = _REPEATED_PUNCT_RE.sub(r"\1", text)

    if lowercase_latin:
        # Only Latin is lowercased; Arabic has no case so this is a no-op there.
        text = "".join(c.lower() if "A" <= c <= "Z" else c for c in text)

    if apply_negation_equivalence:
        for pattern, repl in NEGATION_EQUIVALENCE:
            text = re.sub(pattern, repl, text)

    # Insert a space at Arabic<->Latin boundaries so "checkالعربية" tokenizes.
    text = _ARABIC_LATIN_BOUNDARY.sub(" ", text)
    return collapse_whitespace(text)


def comparison_key(value: object, *, apply_negation_equivalence: bool = False) -> str:
    """Aggressive internal key for duplicate / conflict detection only.

    Never stored as user-visible text.
    """
    text = normalize_text(
        value,
        fold_teh_marbuta=True,
        fold_hamza_seats=True,
        apply_negation_equivalence=apply_negation_equivalence,
    )
    if not text:
        return ""
    text = _PUNCT_STRIP_RE.sub(" ", text)
    return collapse_whitespace(text)


def tokenize(text: str) -> list[str]:
    """Whitespace tokenization over an already-normalized string."""
    return [t for t in comparison_key(text).split(" ") if t]


def token_set(text: str) -> frozenset[str]:
    return frozenset(tokenize(text))


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    """Jaccard similarity between two token collections (0.0 when both empty)."""
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return 0.0
    union = sa | sb
    if not union:
        return 0.0
    return len(sa & sb) / len(union)


# --------------------------------------------------------------------------
# Text-health probes (feed the quality score, never mutate the text)
# --------------------------------------------------------------------------
def has_corrupted_characters(value: object) -> bool:
    """True when the raw cell shows encoding damage or control-character noise."""
    if not isinstance(value, str) or not value:
        return False
    if _REPLACEMENT_CHAR in value:
        return True
    if _MOJIBAKE_RE.search(value):
        return True
    if _CONTROL_RE.search(value):
        return True
    return False


def is_placeholder(value: object) -> bool:
    """True when the cell is empty or a well-known no-information filler."""
    text = normalize_whitespace_only(value)
    if not text:
        return True
    key = comparison_key(text)
    if key in PLACEHOLDER_VALUES:
        return True
    if text.strip().lower() in PLACEHOLDER_VALUES:
        return True
    # "....", "----", "؟؟؟؟"
    if re.fullmatch(r"[\W_]+", text, flags=re.UNICODE):
        return True
    return False


def is_whitespace_only(value: object) -> bool:
    """True when the raw cell is a non-empty string made only of whitespace."""
    return isinstance(value, str) and value != "" and value.strip() == ""


def arabic_ratio(text: str) -> float:
    """Share of letter characters that are Arabic (0.0 when no letters)."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    arabic = sum(1 for c in letters if "؀" <= c <= "ۿ")
    return arabic / len(letters)
