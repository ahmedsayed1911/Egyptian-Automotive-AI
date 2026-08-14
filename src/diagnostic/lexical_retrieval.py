"""Lexical and alias retrieval.

Two separate signals, both exact-ish and both cheap:

``alias``    the driver used a phrase the KB already knows verbatim. This is
             the strongest evidence available and it deliberately outranks a
             vague semantic neighbour — "البطارية نامت" must go to the battery,
             not to whatever embeds nearby.
``lexical``  BM25-style token overlap for everything else, so partial and
             reordered phrasings still land.

Both operate on Phase 1's comparison keys, so Egyptian orthographic variation
is already folded and dialect negation is still preserved.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

from src.data_quality.ontology import _synonym_pattern  # noqa: PLC2701

from .documents import RetrievalDocument
from .normalizer import normalize_user_input

#: Words that carry no diagnostic signal. Kept small: over-pruning Egyptian
#: Arabic removes the negation particles that distinguish symptoms.
STOPWORDS: frozenset[str] = frozenset({
    "العربيه", "العربية", "عربيتي", "في", "من", "على", "علي", "الي", "إلى",
    "مع", "عن", "ان", "إن", "انا", "أنا", "و", "او", "أو", "لما", "لو",
    "كل", "ما", "بس", "ده", "دي", "اللي", "بقى", "بقي", "خالص", "اوي",
    "أوي", "جدا", "جداً", "the", "a", "is", "it", "my", "and", "or", "of",
    "car", "to", "in", "on", "with",
})

# BM25 parameters. Standard values; documents here are short and uniform so the
# engine is not sensitive to them.
_K1 = 1.5
_B = 0.6


@dataclass
class LexicalIndex:
    documents: list[RetrievalDocument]
    doc_tokens: list[list[str]] = field(default_factory=list)
    doc_freq: Counter = field(default_factory=Counter)
    avg_len: float = 1.0
    alias_lookup: dict[str, list[int]] = field(default_factory=dict)
    alias_patterns: list[tuple[int, str, re.Pattern[str]]] = field(
        default_factory=list)

    @classmethod
    def build(cls, documents: list[RetrievalDocument]) -> "LexicalIndex":
        index = cls(documents=documents)
        for doc in documents:
            tokens = [t for t in doc.tokens if t not in STOPWORDS]
            index.doc_tokens.append(tokens)
            for token in set(tokens):
                index.doc_freq[token] += 1
        lengths = [len(t) for t in index.doc_tokens] or [1]
        index.avg_len = sum(lengths) / len(lengths)

        for position, doc in enumerate(documents):
            for key in doc.alias_keys:
                if key:
                    index.alias_lookup.setdefault(key, []).append(position)
            # Compiled once so alias containment is a scan, not a rebuild.
            for alias in doc.aliases:
                normalized = normalize_user_input(alias).comparison_text
                if len(normalized) >= 4:
                    index.alias_patterns.append(
                        (position, normalized,
                         re.compile(_synonym_pattern(normalized))))
        # Longest aliases first so the most specific phrase scores highest.
        index.alias_patterns.sort(key=lambda item: -len(item[1]))
        return index

    # ---- scoring ---------------------------------------------------------
    def alias_scores(self, query: str) -> dict[int, float]:
        """1.0 for a whole-query alias hit, scaled by coverage otherwise."""
        key = normalize_user_input(query).comparison_text
        if not key:
            return {}

        scores: dict[int, float] = {}
        for position in self.alias_lookup.get(key, []):
            scores[position] = 1.0

        query_length = max(len(key), 1)
        for position, alias, pattern in self.alias_patterns:
            if pattern.search(key):
                # How much of what the driver said this alias explains.
                coverage = min(1.0, len(alias) / query_length)
                # A long alias inside a longer sentence is still strong
                # evidence, so coverage is floored rather than used raw.
                score = 0.55 + 0.45 * coverage
                if score > scores.get(position, 0.0):
                    scores[position] = round(score, 4)
        return scores

    def lexical_scores(self, query: str) -> dict[int, float]:
        """BM25 over content tokens, normalized to 0..1 by the best hit."""
        tokens = [t for t in normalize_user_input(query).tokens
                  if t not in STOPWORDS]
        if not tokens:
            return {}

        total_docs = max(len(self.doc_tokens), 1)
        raw: dict[int, float] = {}
        for position, doc_tokens in enumerate(self.doc_tokens):
            if not doc_tokens:
                continue
            counts = Counter(doc_tokens)
            length = len(doc_tokens)
            score = 0.0
            for token in tokens:
                freq = counts.get(token, 0)
                if not freq:
                    continue
                df = self.doc_freq.get(token, 0)
                idf = math.log(1 + (total_docs - df + 0.5) / (df + 0.5))
                denominator = freq + _K1 * (
                    1 - _B + _B * length / max(self.avg_len, 1e-9))
                score += idf * (freq * (_K1 + 1)) / denominator
            if score > 0:
                raw[position] = score

        if not raw:
            return {}
        best = max(raw.values())
        return {p: round(s / best, 4) for p, s in raw.items()}
