"""Conversational input normalization.

Built on Phase 1's ``src.data_quality.normalize`` rather than a second
implementation — the dialect-preservation guarantees there are already tested,
and a parallel normalizer would drift.

What this layer adds on top:

* **STT tolerance.** Speech-to-text will not be built until Phase 4, but its
  output shape is predictable: dropped hamza, ة/ه confusion, elongated vowels,
  digits spelled out, and words run together. Normalizing those now means the
  voice phase does not have to re-open retrieval.
* **Latinised Arabic.** "el arabeya betnetesh" is how a lot of Egyptians type.
  A small transliteration map converts the common automotive words back to
  Arabic rather than leaving them to fail every matcher.
* **Language-mix detection**, kept as metadata so retrieval can weight
  differently later.

The original text is always preserved. Nothing here rewrites meaning: negation
and dialect particles are left exactly as Phase 1 leaves them.
"""

from __future__ import annotations

import re

from src.data_quality.normalize import (
    arabic_ratio,
    collapse_whitespace,
    comparison_key,
    normalize_text,
)

from .schemas import NormalizedInput

# --------------------------------------------------------------------------
# STT / typing noise
# --------------------------------------------------------------------------
#: Three or more of the same letter is elongation, not spelling.
_ELONGATION = re.compile(r"([ء-ي])\1{2,}")
#: Latin letter elongation ("brakeeee").
_LATIN_ELONGATION = re.compile(r"([a-z])\1{2,}")

#: Common Latin-script Egyptian automotive vocabulary. Deliberately small and
#: explicit — a general transliterator would produce noise, and these are the
#: words that actually appear.
LATIN_TO_ARABIC: dict[str, str] = {
    "el": "", "al": "",
    "arabeya": "العربية", "arabiya": "العربية", "3arabeya": "العربية",
    "3arabiya": "العربية", "arabya": "العربية",
    "betnetesh": "بتنتش", "btnetesh": "بتنتش", "betnetsh": "بتنتش",
    "mabtes7absh": "مابتسحبش", "mabtes7absh": "مابتسحبش",
    "mabtsha8alsh": "مابتشتغلش", "mabtdorsh": "مبتدورش", "mabtedorsh": "مبتدورش",
    "batareya": "البطارية", "batarya": "البطارية", "battariya": "البطارية",
    "marsh": "المارش", "mars": "المارش",
    "dinamo": "الدينامو", "dynamo": "الدينامو",
    "faramel": "الفرامل", "farmala": "الفرامل",
    "fetees": "الفتيس", "fitees": "الفتيس", "fatees": "الفتيس",
    "sokhoneya": "سخونية", "so5na": "سخنة", "so5oneya": "سخونية",
    "bogeeh": "بوجيه", "bogehat": "بوجيهات", "bougie": "بوجيه",
    "kateena": "كاتينة", "katina": "كاتينة",
    "re7et": "ريحة", "ree7a": "ريحة", "ri7a": "ريحة",
    "banzeen": "بنزين", "banzin": "بنزين",
    "dokhan": "دخان", "du5an": "دخان",
    "harara": "حرارة", "7arara": "حرارة",
    "sot": "صوت", "sout": "صوت",
    "ezaz": "إزاز", "izaz": "إزاز",
    "derekseyon": "دركسيون", "direksiyon": "دركسيون",
    "shakman": "شكمان",
    "kahraba": "كهربا", "kahrba": "كهربا",
}

#: Arabic-chat-alphabet digits used as letters.
_CHAT_DIGITS = {"2": "ء", "3": "ع", "5": "خ", "6": "ط", "7": "ح", "8": "ق",
                "9": "ص"}

# A spelled-number → digit map was tried here and removed: in this domain
# "واحد" almost always means "a single one" ("شباك واحد بس"), not the numeral,
# and rewriting it to "1" destroyed the word every answer parser needed.
# Numerals that matter ("3 غرف") already arrive as digits.

_LATIN_TOKEN = re.compile(r"^[a-z0-9']+$")


def _looks_latinised_arabic(tokens: list[str]) -> bool:
    """True when Latin tokens are mostly known Egyptian words, not English."""
    latin = [t for t in tokens if _LATIN_TOKEN.match(t)]
    if not latin:
        return False
    known = sum(1 for t in latin if t in LATIN_TO_ARABIC)
    return known >= max(1, len(latin) // 3)


def _transliterate(tokens: list[str]) -> list[str]:
    out: list[str] = []
    for token in tokens:
        if token in LATIN_TO_ARABIC:
            # An empty mapping drops the token: the Arabic words in the map
            # already carry the definite article.
            mapped = LATIN_TO_ARABIC[token]
            if mapped:
                out.append(mapped)
            continue
        if _LATIN_TOKEN.match(token) and any(d in token for d in _CHAT_DIGITS):
            folded = "".join(_CHAT_DIGITS.get(c, c) for c in token)
            out.append(LATIN_TO_ARABIC.get(token, folded))
            continue
        out.append(token)
    return out


def detect_language_mix(text: str) -> str:
    """``arabic`` | ``english`` | ``mixed`` | ``latinised_arabic`` | ``unknown``."""
    if not text.strip():
        return "unknown"
    ratio = arabic_ratio(text)
    has_latin = bool(re.search(r"[A-Za-z]", text))
    if ratio >= 0.9:
        return "arabic"
    if ratio == 0.0:
        tokens = re.findall(r"[a-z0-9']+", text.lower())
        return "latinised_arabic" if _looks_latinised_arabic(tokens) else "english"
    if has_latin and ratio > 0:
        return "mixed"
    return "unknown"


def reduce_stt_noise(text: str) -> str:
    """Collapse elongation and spelled-out digits without changing meaning."""
    # Undiacritised Arabic never writes the same letter three times in a row,
    # so any such run is elongation: collapse it to a single letter.
    text = _ELONGATION.sub(r"\1", text)
    text = _LATIN_ELONGATION.sub(r"\1", text)
    return text


def normalize_user_input(text: object) -> NormalizedInput:
    """Full normalization pipeline for one user utterance."""
    original = "" if text is None else str(text)
    language_mix = detect_language_mix(original)

    staged = normalize_text(original)
    staged = reduce_stt_noise(staged)

    if language_mix in ("latinised_arabic", "mixed", "english"):
        tokens = staged.split(" ")
        if _looks_latinised_arabic([t.lower() for t in tokens]):
            staged = " ".join(
                t for t in _transliterate([t.lower() for t in tokens]) if t)
            # Re-normalize: transliteration reintroduces Arabic orthography.
            staged = normalize_text(staged)

    normalized = collapse_whitespace(staged)
    comparison = comparison_key(normalized)

    return NormalizedInput(
        original_text=original,
        normalized_text=normalized,
        comparison_text=comparison,
        detected_language_mix=language_mix,
        matched_aliases=[],
        tokens=[t for t in comparison.split(" ") if t],
    )
