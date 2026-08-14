"""Automotive vocabulary derived from the existing ontology and aliases."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from src.data_quality.normalize import comparison_key, normalize_text
from src.data_quality.ontology import _synonym_pattern  # noqa: PLC2701
from src.knowledge.red_flags import RED_FLAGS

from .schemas import TranscriptCorrection


@dataclass(frozen=True)
class CorrectionRule:
    source: str
    target: str
    reason: str = "known automotive alias"
    context_required: bool = False


# Only deterministic, domain-specific corrections belong here.  No edit-
# distance autocorrect is applied to the transcript itself.
CORRECTION_RULES: tuple[CorrectionRule, ...] = (
    CorrectionRule("الفرامل مشماسكة", "الفرامل مش ماسكة",
                   reason="safety-critical STT word boundary"),
    CorrectionRule("الفرامل مشماسكه", "الفرامل مش ماسكة",
                   reason="safety-critical STT word boundary"),
    CorrectionRule("راحة بنزين", "ريحة بنزين",
                   reason="safety-critical STT variant"),
    CorrectionRule("رايحة بنزين", "ريحة بنزين",
                   reason="safety-critical STT variant"),
    CorrectionRule("سير كتينة", "سير كاتينة"),
    CorrectionRule("سير الكتينة", "سير الكاتينة"),
    CorrectionRule("الكتينة", "الكاتينة"),
    CorrectionRule("الدينمو", "الدينامو"),
    CorrectionRule("دينمو", "دينامو"),
    CorrectionRule("كتينة", "كاتينة"),
    CorrectionRule("كويلز", "كويلات"),
    CorrectionRule("الكويلز", "الكويلات"),
    CorrectionRule("اي بي اس", "ABS"),
    CorrectionRule("إي بي إس", "ABS"),
    CorrectionRule("ار بي ام", "RPM"),
    CorrectionRule("آر بي إم", "RPM"),
    CorrectionRule("تشيك انجن", "Check Engine"),
    CorrectionRule("شيك انجن", "Check Engine"),
    CorrectionRule("تشيك إنجن", "Check Engine"),
    CorrectionRule("check engine", "Check Engine"),
    CorrectionRule("rpm", "RPM"),
    CorrectionRule("abs", "ABS"),
    CorrectionRule("maf", "MAF", context_required=True),
    CorrectionRule("map", "MAP", context_required=True),
    CorrectionRule("اشبك ومش بيتحرك", "الشباك مش بيتحرك"),
    CorrectionRule("اشبك ومش بيتحرت", "الشباك مش بيتحرك"),
    CorrectionRule("اشبك ومش بي تحرث", "الشباك مش بيتحرك"),
    CorrectionRule("ماف", "MAF", context_required=True),
    CorrectionRule("ماب", "MAP", context_required=True),
)

_AUTOMOTIVE_CONTEXT = re.compile(
    r"(?:العربي[هة]|الموتور|المحرك|حساس|لمب[هة]|engine|sensor|car|rpm|abs)",
    re.IGNORECASE,
)
_NEGATION_TOKENS = frozenset({"مش", "مفيش", "مافيش", "ما", "لا", "لأ", "لاء"})

# Recognition-only expansions for the high-value Phase 4 vocabulary.  They map
# into existing ontology concept IDs and never create a parallel diagnosis
# vocabulary or alter the transcript.
HIGH_VALUE_CONCEPT_ALIASES: dict[str, tuple[str, ...]] = {
    "part:timing_belt": ("كاتينة", "كتينة", "سير كاتينة", "سير كتينة"),
    "part:thermostat": ("ثرموستات", "ترموستات"),
    "part:fuel_pump": ("طلمبة بنزين", "طرمبة بنزين"),
    "part:oxygen_sensor": ("حساس اكسجين", "حساس أكسجين"),
    "part:window_motor": ("موتور الشباك", "مكنة الشباك"),
    "part:ignition_coil": ("كويل", "كويلات", "كويلز", "coil"),
    "part:spark_plugs": ("بوجيه", "بوجيهات", "بوجيهات"),
    "window_dead": ("الشباك مش بيتحرك", "الازاز مش بيتحرك"),
}


class AutomotiveVocabulary:
    def __init__(self, root: Path | None = None):
        self.root = root or Path.cwd()
        self.groups = self._load_groups()
        # Safety aliases are ontology assets too and improve term reporting.
        self.safety_groups = {
            flag.red_flag_id: list(flag.aliases) for flag in RED_FLAGS
        }

    def _load_groups(self) -> dict[str, list[str]]:
        path = self.root / "data" / "knowledge" / "symptom_aliases.json"
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            groups = payload.get("groups", {})
            return {str(k): [str(x) for x in v]
                    for k, v in groups.items() if isinstance(v, list)}
        except (OSError, ValueError, TypeError):
            return {}

    def normalize(self, text: str) -> tuple[str, list[TranscriptCorrection]]:
        normalized = normalize_text(text)
        corrections: list[TranscriptCorrection] = []
        context = bool(_AUTOMOTIVE_CONTEXT.search(normalized))
        before_negators = self._negators(normalized)
        # Whisper sometimes separates the Egyptian circumfix "ما...ش". Join
        # only this unambiguous grammatical form; its meaning and negation are
        # unchanged ("ما بتدورش" -> "مابتدورش").
        separated_negation = re.compile(
            r"(?<![\u0600-\u06ff])ما\s+(ب[\u0600-\u06ff]{2,}ش)"
            r"(?![\u0600-\u06ff])")
        for match in list(separated_negation.finditer(normalized)):
            corrections.append(TranscriptCorrection(
                source=match.group(0), target=f"ما{match.group(1)}",
                reason="Egyptian negation spacing from STT"))
        normalized = separated_negation.sub(r"ما\1", normalized)
        for rule in sorted(CORRECTION_RULES,
                           key=lambda item: len(item.source), reverse=True):
            if rule.context_required and not context:
                continue
            source = normalize_text(rule.source)
            pattern = re.compile(
                rf"(?<![\u0600-\u06ffA-Za-z0-9]){re.escape(source)}"
                rf"(?![\u0600-\u06ffA-Za-z0-9])", re.IGNORECASE)
            if not pattern.search(normalized):
                continue
            normalized, count = pattern.subn(rule.target, normalized)
            for _ in range(count):
                corrections.append(TranscriptCorrection(
                    source=rule.source, target=rule.target,
                    reason=rule.reason))
        # A correction is forbidden if it changes the negation inventory.
        if self._negators(normalized) != before_negators:
            return normalize_text(text), []
        normalized = " ".join(normalized.split())
        return normalized, corrections

    @staticmethod
    def _negators(text: str) -> list[str]:
        result: list[str] = []
        for token in text.split():
            if token in _NEGATION_TOKENS or (
                    token.startswith("ما") and token.endswith("ش")
                    and len(token) > 4) or token.startswith(
                        ("مش", "ومش", "فمش")):
                result.append("NEG")
        return result

    def detect(self, *representations: str) -> tuple[list[str], list[str]]:
        """Return unique surface terms and ontology concept identifiers."""
        texts = [comparison_key(t) for t in representations if t]
        terms: list[str] = []
        concepts: list[str] = []
        for concept, aliases in {**self.groups, **self.safety_groups}.items():
            for alias in sorted(aliases, key=len, reverse=True):
                pattern = re.compile(_synonym_pattern(alias), re.IGNORECASE)
                if any(pattern.search(text) for text in texts):
                    canonical = aliases[0] if aliases else alias
                    if canonical not in terms:
                        terms.append(canonical)
                    if concept not in concepts:
                        concepts.append(concept)
                    break
        for concept, aliases in HIGH_VALUE_CONCEPT_ALIASES.items():
            if concept in concepts:
                continue
            if any(any(re.search(_synonym_pattern(alias), text,
                                 re.IGNORECASE) for text in texts)
                   for alias in aliases):
                concepts.append(concept)
                canonical = aliases[0]
                if canonical not in terms:
                    terms.append(canonical)
        # Report high-value canonical terms even if the ontology group names
        # predate them.
        for term in ("ABS", "RPM", "Check Engine", "MAF", "MAP", "دينامو",
                     "كاتينة", "كويلات", "بوجيهات"):
            if any(re.search(_synonym_pattern(term), t, re.IGNORECASE)
                   for t in texts) and term not in terms:
                terms.append(term)
        combined = " ".join(texts)
        transmission_context = bool(re.search(
            r"(?:فتيس|نقلات|ناقل الحركه|gearbox|transmission|shift)", combined))
        engine_context = bool(re.search(
            r"(?:موتور|محرك|engine|كرنك)", combined))
        if ("engine_knock" in concepts and transmission_context
                and not engine_context):
            concepts.remove("engine_knock")
        return terms, concepts

    @property
    def safety_tokens(self) -> frozenset[str]:
        tokens: set[str] = set()
        non_distinctive = {
            "العربيه", "السياره", "لمبه", "علامه", "منوره", "نورت",
            "احمر", "الحمرا", "شغال", "شغاله", "موجود", "موجوده",
            "light", "lamp", "warning", "working", "present",
        }
        for aliases in self.safety_groups.values():
            for alias in aliases:
                for token in comparison_key(alias).split():
                    if (len(token) >= 4 and token not in _NEGATION_TOKENS
                            and token not in non_distinctive):
                        tokens.add(token)
        return frozenset(tokens)
