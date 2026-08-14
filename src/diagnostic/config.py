"""Tunable configuration for the diagnostic engine.

Every weight, threshold and policy switch lives here so none of them is
hard-coded across the codebase. Defaults are conservative: when the engine is
unsure it says so rather than guessing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

# --------------------------------------------------------------------------
# Retrieval fusion
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class RetrievalWeights:
    """Fusion weights. They need not sum to 1 — scores are normalised after."""

    alias: float = 0.34
    lexical: float = 0.24
    semantic: float = 0.22
    family: float = 0.10
    context: float = 0.10

    def as_dict(self) -> dict[str, float]:
        return {
            "alias": self.alias,
            "lexical": self.lexical,
            "semantic": self.semantic,
            "family": self.family,
            "context": self.context,
        }


@dataclass(frozen=True)
class RetrievalThresholds:
    """Where a fused score stops being usable.

    ``high_match``   confident enough to open a differential
    ``ambiguous``    plausible, but the engine must disambiguate first
    below that       treated as low information — ask the user to say more
    """

    high_match: float = 0.55
    ambiguous: float = 0.30
    #: A top match must beat the runner-up by this much to count as decisive.
    dominance_margin: float = 0.10
    #: Candidates returned to the caller.
    top_k: int = 5
    #: Minimum characters before a query is even worth retrieving on.
    min_query_chars: int = 3
    #: Below this many content tokens the query is treated as vague.
    min_content_tokens: int = 2


# --------------------------------------------------------------------------
# Cause scoring
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class ScoringConfig:
    """Ordinal, deterministic and explicitly *not* probabilities."""

    base_common: int = 3
    base_possible: int = 2
    base_less_common: int = 1

    strongly_support: int = 3
    support: int = 2
    weaken: int = -2
    strongly_weaken: int = -3
    #: An excluded cause is pinned below every ranked cause rather than removed,
    #: so the trace still shows why it left the differential.
    exclude: int = -99

    #: Confidence bands, applied to the score gap between a cause and the top.
    band_most_likely_gap: int = 0
    band_more_likely_gap: int = 2
    band_possible_gap: int = 4

    #: A cause at or below this score is reported as ruled out.
    ruled_out_at: int = -10


# --------------------------------------------------------------------------
# Question selection
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class QuestionConfig:
    separation_weight: float = 1.0
    safety_weight: float = 3.0
    profile_disambiguation_weight: float = 1.5
    repetition_penalty: float = 100.0
    difficulty_penalty: float = 0.5

    #: Hard cap on questions per session. Three good questions narrow a
    #: differential; five turns into an interrogation the driver stops
    #: answering carefully, which makes the evidence worse, not better.
    max_questions: int = 3
    #: Stop asking once the leader is this far ahead of the runner-up.
    dominance_gap: int = 4
    #: Stop asking once this many causes remain in contention.
    min_contenders: int = 2


# --------------------------------------------------------------------------
# Knowledge policy
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class KnowledgePolicy:
    """Which KB entries the engine is allowed to use.

    The KB is ``UNVALIDATED_BY_MECHANIC``. During development unreviewed
    entries are retrievable, but every answer built on them is stamped
    ``UNVALIDATED`` — they are never silently promoted to approved.
    """

    allow_unreviewed: bool = True
    allow_approved_with_changes: bool = True
    allow_needs_specialist: bool = True
    #: Rejected knowledge is never retrievable, under any policy.
    allow_rejected: bool = False

    def allowed_states(self) -> frozenset[str]:
        states = {"APPROVED"}
        if self.allow_unreviewed:
            states.add("UNREVIEWED")
        if self.allow_approved_with_changes:
            states.add("APPROVED_WITH_CHANGES")
        if self.allow_needs_specialist:
            states.add("NEEDS_SPECIALIST")
        return frozenset(states)

    @property
    def name(self) -> str:
        return "development" if self.allow_unreviewed else "production"


PRODUCTION_POLICY = KnowledgePolicy(
    allow_unreviewed=False,
    allow_approved_with_changes=True,
    allow_needs_specialist=False,
)


# --------------------------------------------------------------------------
# Semantic backend
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class SemanticConfig:
    """Offline by default; the neural backend is opt-in.

    ``auto`` prefers a locally cached multilingual sentence encoder and falls
    back to ``hashing_lsa`` — character n-gram TF-IDF through a seeded SVD —
    when the model is not present. The fallback needs no download, runs on CPU
    in milliseconds and is byte-deterministic, so tests never touch the
    network regardless of which machine they run on.
    """

    backend: str = "auto"
    sentence_transformer_model: str = "paraphrase-multilingual-MiniLM-L12-v2"
    char_ngram_range: tuple[int, int] = (2, 4)
    word_ngram_range: tuple[int, int] = (1, 2)
    svd_components: int = 160
    random_seed: int = 20260814


# --------------------------------------------------------------------------
# Engine
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class EngineConfig:
    retrieval_weights: RetrievalWeights = field(default_factory=RetrievalWeights)
    thresholds: RetrievalThresholds = field(default_factory=RetrievalThresholds)
    scoring: ScoringConfig = field(default_factory=ScoringConfig)
    questions: QuestionConfig = field(default_factory=QuestionConfig)
    policy: KnowledgePolicy = field(default_factory=KnowledgePolicy)
    semantic: SemanticConfig = field(default_factory=SemanticConfig)

    #: Optional LLM adapter. Off by default; the engine is complete without it.
    enable_llm: bool = False
    #: Traces are developer-facing. Never persisted unless explicitly asked.
    collect_trace: bool = True
    persist_sessions: bool = False


DEFAULT_CONFIG = EngineConfig()

INDEX_VERSION = "3.0.0"
SCHEMA_VERSION = "3.0"


def index_dir(root: Path | None = None) -> Path:
    return (root or Path.cwd()) / "data" / "index"


def kb_path(root: Path | None = None) -> Path:
    return ((root or Path.cwd()) / "data" / "knowledge"
            / "automotive_diagnostic_kb.json")
