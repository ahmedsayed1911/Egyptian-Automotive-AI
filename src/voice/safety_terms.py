"""Safety-first transcript inspection before the diagnostic engine runs."""

from __future__ import annotations

from difflib import SequenceMatcher
from pathlib import Path

from src.data_quality.normalize import normalize_text
from src.knowledge.red_flags import RED_FLAG_BY_ID, detect_red_flags

from .automotive_terms import AutomotiveVocabulary
from .config import VoiceConfig
from .schemas import SafetyTermMatch, TranscriptResult, VoiceSafetyResult


class SafetyTermDetector:
    def __init__(self, config: VoiceConfig | None = None,
                 root: Path | None = None,
                 vocabulary: AutomotiveVocabulary | None = None):
        self.config = config or VoiceConfig()
        self.vocabulary = vocabulary or AutomotiveVocabulary(root)

    def detect(self, transcript: TranscriptResult) -> VoiceSafetyResult:
        representations = [
            ("raw", transcript.original_transcript),
            ("normalized", transcript.normalized_transcript),
            *[(f"alternative_{i + 1}", value)
              for i, value in enumerate(transcript.alternatives)],
        ]
        matches: list[SafetyTermMatch] = []
        seen: set[tuple[str, str]] = set()
        all_ids: list[str] = []
        for source, text in representations:
            if not text:
                continue
            for flag in detect_red_flags(text):
                key = (flag.red_flag_id, source)
                if key in seen:
                    continue
                seen.add(key)
                matches.append(SafetyTermMatch(
                    flag.red_flag_id, source, flag.severity,
                    flag.stop_driving, flag.label_ar))
                if flag.red_flag_id not in all_ids:
                    all_ids.append(flag.red_flag_id)

        # Strong safety co-occurrences can survive even when Whisper damages
        # the component name. These rules preserve a KB red flag; they do not
        # diagnose a cause. Explicit negation always blocks inference.
        inferred = self._strong_safety_inference(
            transcript.normalized_transcript)
        for flag_id in inferred:
            if flag_id in all_ids:
                continue
            flag = RED_FLAG_BY_ID[flag_id]
            all_ids.append(flag_id)
            matches.append(SafetyTermMatch(
                flag_id, "normalized_inferred", flag.severity,
                flag.stop_driving, flag.label_ar))

        uncertain_safety: list[str] = []
        for term in transcript.uncertain_terms:
            safety_candidate = term.safety_candidate or self._looks_safety_like(
                term.text, term.alternatives)
            term.safety_candidate = safety_candidate
            confidence = term.confidence
            if (safety_candidate and (confidence is None or confidence <
                                      self.config.safety_uncertainty_threshold)):
                uncertain_safety.append(term.text)

        critical = [fid for fid in all_ids
                    if RED_FLAG_BY_ID[fid].severity == "critical"]
        clarification = bool(uncertain_safety and not critical)
        message = ""
        if clarification:
            message = (
                "سمعت جزء مش واضح ومهم للسلامة. هل ذكرت ريحة بنزين، "
                "فرامل مش ماسكة، حرارة في الأحمر، لمبة الزيت، دخان أو نار؟"
            )

        engine_text = transcript.normalized_transcript
        preserved: list[str] = []
        normalized_ids = {
            flag.red_flag_id for flag in detect_red_flags(engine_text)
        }
        # If a raw form or STT alternative contained an unambiguous red flag
        # which beautification lost, append the KB's canonical alias.  This can
        # only preserve/escalate; it cannot downgrade Phase 3 safety.
        for flag_id in all_ids:
            if flag_id in normalized_ids:
                continue
            canonical = RED_FLAG_BY_ID[flag_id].aliases[0]
            engine_text = f"{engine_text} {canonical}".strip()
            preserved.append(canonical)

        return VoiceSafetyResult(
            matches=matches,
            red_flags=all_ids,
            critical_red_flags=critical,
            clarification_required=clarification,
            clarification_message_ar=message,
            uncertain_safety_terms=uncertain_safety,
            preserved_terms=preserved,
            engine_text=engine_text,
        )

    @staticmethod
    def _strong_safety_inference(text: str) -> list[str]:
        normalized = normalize_text(text, fold_teh_marbuta=True,
                                    fold_hamza_seats=True)
        tokens = normalized.split()
        negated = any(token in {"مش", "مفيش", "مافيش", "لا", "لأ"}
                      or token.startswith("ومش") for token in tokens)
        found: list[str] = []
        # "لنبت زيت الحمر نورت": the lamp word is damaged, but oil plus an
        # unambiguous lit/on verb remains a strong oil-warning concept.
        has_oil = any(token.startswith("زيت") or token == "oil"
                      for token in tokens)
        has_lit = any(token.startswith(("نورت", "منور"))
                      or token in {"on", "lit"} for token in tokens)
        if has_oil and has_lit and not negated:
            found.append("RF_OIL_PRESSURE_LAMP")

        has_lock = any(token.startswith(("قفل", "اتقفل", "قافل"))
                       or token in {"locked", "seized"} for token in tokens)
        steering_forms = ("دركسيون", "دريكسون", "دريكسيون", "steering")
        has_steering = any(
            any(SequenceMatcher(None, token, form).ratio() >= 0.72
                for form in steering_forms) for token in tokens)
        if has_lock and has_steering and not negated:
            found.append("RF_STEERING_LOCK")
        return found

    def _looks_safety_like(self, text: str,
                           alternatives: list[str]) -> bool:
        candidates = [text, *alternatives]
        safety_tokens = self.vocabulary.safety_tokens
        for candidate in candidates:
            normalized = normalize_text(candidate)
            if detect_red_flags(normalized):
                return True
            for token in normalized.split():
                if len(token) < 4:
                    continue
                if token in safety_tokens:
                    return True
                # Fuzzy matching only requests clarification; it never asserts
                # a red flag or changes stop_driving.
                if any(SequenceMatcher(None, token, known).ratio() >= 0.80
                       for known in safety_tokens):
                    return True
        return False
