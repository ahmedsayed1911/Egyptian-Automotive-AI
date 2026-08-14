"""Hybrid retrieval orchestrator with a versioned, persisted index.

Rebuilding the semantic index takes ~20s with the neural backend, so it is
persisted under ``data/index/`` and reused. The metadata records everything
that could invalidate it — KB fingerprint, schema, embedding backend, policy —
and a mismatch triggers a rebuild rather than a silent wrong answer.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from .config import (
    INDEX_VERSION,
    SCHEMA_VERSION,
    EngineConfig,
    RetrievalThresholds,
    index_dir,
)
from .documents import RetrievalDocument, build_documents
from .fusion import FusionInput, fuse
from .knowledge_policy import KnowledgeBaseView
from .lexical_retrieval import LexicalIndex
from .schemas import (
    DetectedSymptom,
    RetrievalCandidate,
    RetrievalResult,
)
from .semantic_retrieval import SemanticIndex
from .symptom_matcher import extract_symptoms


@dataclass
class IndexMetadata:
    index_version: str
    schema_version: str
    kb_version: str
    kb_schema_version: str
    kb_fingerprint: str
    kb_approval_status: str
    knowledge_filter_policy: str
    embedding_backend: str
    embedding_model: str
    embedding_dimension: int
    document_count: int
    build_timestamp: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def compatible_with(self, other: "IndexMetadata") -> tuple[bool, str]:
        """A persisted index is only reusable if nothing meaningful changed."""
        for field_name in ("index_version", "schema_version", "kb_fingerprint",
                           "knowledge_filter_policy", "embedding_backend",
                           "embedding_model"):
            mine = getattr(self, field_name)
            theirs = getattr(other, field_name)
            if mine != theirs:
                return False, f"{field_name}: {theirs!r} -> {mine!r}"
        return True, ""


@dataclass
class HybridRetriever:
    documents: list[RetrievalDocument]
    lexical: LexicalIndex
    semantic: SemanticIndex
    metadata: IndexMetadata
    thresholds: RetrievalThresholds = field(default_factory=RetrievalThresholds)
    last_build_seconds: float = 0.0

    # ---- construction ----------------------------------------------------
    @classmethod
    def build(cls, view: KnowledgeBaseView, config: EngineConfig
              ) -> "HybridRetriever":
        started = time.perf_counter()
        documents = build_documents(view)
        lexical = LexicalIndex.build(documents)
        semantic = SemanticIndex.build(documents, config.semantic)
        metadata = IndexMetadata(
            index_version=INDEX_VERSION,
            schema_version=SCHEMA_VERSION,
            kb_version=view.kb_version,
            kb_schema_version=view.schema_version,
            kb_fingerprint=view.fingerprint(),
            kb_approval_status=view.kb_approval_status,
            knowledge_filter_policy=config.policy.name,
            embedding_backend=semantic.backend,
            embedding_model=(config.semantic.sentence_transformer_model
                             if semantic.backend == "sentence_transformers"
                             else "char_ngram_tfidf_svd"),
            embedding_dimension=semantic.dimension,
            document_count=len(documents),
            build_timestamp=datetime.now(timezone.utc).isoformat(),
        )
        retriever = cls(documents, lexical, semantic, metadata,
                        config.thresholds)
        retriever.last_build_seconds = time.perf_counter() - started
        return retriever

    # ---- persistence -----------------------------------------------------
    def save(self, directory: Path) -> Path:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(directory / "vectors.npz",
                            vectors=self.semantic.vectors)
        (directory / "index_metadata.json").write_text(
            json.dumps(self.metadata.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8")
        (directory / "documents.json").write_text(
            json.dumps([d.to_metadata() for d in self.documents],
                       ensure_ascii=False, indent=2),
            encoding="utf-8")
        return directory

    @classmethod
    def load_or_build(cls, view: KnowledgeBaseView, config: EngineConfig,
                      directory: Path | None = None,
                      force_rebuild: bool = False
                      ) -> tuple["HybridRetriever", str]:
        """Return ``(retriever, reason)`` where reason explains any rebuild."""
        directory = Path(directory or index_dir())
        meta_path = directory / "index_metadata.json"
        vectors_path = directory / "vectors.npz"

        if force_rebuild:
            retriever = cls.build(view, config)
            retriever.save(directory)
            return retriever, "forced rebuild"
        if not (meta_path.exists() and vectors_path.exists()):
            retriever = cls.build(view, config)
            retriever.save(directory)
            return retriever, "no persisted index"

        stored = IndexMetadata(**json.loads(
            meta_path.read_text(encoding="utf-8")))
        # The encoder itself is cheap to reconstruct but its *fitted state* is
        # not serialisable across backends, so the vectors are the artefact and
        # a metadata mismatch forces a full rebuild.
        documents = build_documents(view)
        probe = cls._probe_metadata(view, config, documents)
        compatible, reason = probe.compatible_with(stored)
        if not compatible:
            retriever = cls.build(view, config)
            retriever.save(directory)
            return retriever, f"index stale ({reason})"

        # Compatible: rebuild the encoder but reuse the stored vectors so the
        # expensive document pass is skipped.
        semantic = SemanticIndex.build(documents, config.semantic)
        stored_vectors = np.load(vectors_path)["vectors"]
        if stored_vectors.shape == semantic.vectors.shape:
            semantic.vectors = stored_vectors
        retriever = cls(documents, LexicalIndex.build(documents), semantic,
                        stored, config.thresholds)
        return retriever, "loaded persisted index"

    @staticmethod
    def _probe_metadata(view: KnowledgeBaseView, config: EngineConfig,
                        documents: list[RetrievalDocument]) -> IndexMetadata:
        """Metadata the current inputs *would* produce, without embedding."""
        from .semantic_retrieval import (
            BACKEND_HASHING_LSA,
            BACKEND_SENTENCE_TRANSFORMERS,
            sentence_transformers_available,
        )

        backend = BACKEND_HASHING_LSA
        if config.semantic.backend in ("auto", BACKEND_SENTENCE_TRANSFORMERS):
            if sentence_transformers_available(
                    config.semantic.sentence_transformer_model):
                backend = BACKEND_SENTENCE_TRANSFORMERS
        return IndexMetadata(
            index_version=INDEX_VERSION,
            schema_version=SCHEMA_VERSION,
            kb_version=view.kb_version,
            kb_schema_version=view.schema_version,
            kb_fingerprint=view.fingerprint(),
            kb_approval_status=view.kb_approval_status,
            knowledge_filter_policy=config.policy.name,
            embedding_backend=backend,
            embedding_model=(config.semantic.sentence_transformer_model
                             if backend == BACKEND_SENTENCE_TRANSFORMERS
                             else "char_ngram_tfidf_svd"),
            embedding_dimension=0,
            document_count=len(documents),
            build_timestamp="",
        )

    # ---- querying --------------------------------------------------------
    def retrieve(self, query: str, config: EngineConfig,
                 detected_symptoms: list[DetectedSymptom] | None = None,
                 context_families: tuple[str, ...] = (),
                 context_profiles: tuple[str, ...] = ()) -> RetrievalResult:
        detected = (detected_symptoms if detected_symptoms is not None
                    else extract_symptoms(query))

        if len(query.strip()) < self.thresholds.min_query_chars:
            return RetrievalResult(match_quality="low_information")

        fused = fuse(
            FusionInput(
                alias=self.lexical.alias_scores(query),
                lexical=self.lexical.lexical_scores(query),
                semantic=self.semantic.semantic_scores(query),
                documents=self.documents,
                detected_symptoms=detected,
                context_families=context_families,
                context_profiles=context_profiles,
            ),
            config.retrieval_weights,
        )
        if not fused:
            return RetrievalResult(match_quality="no_match")

        top = fused[: self.thresholds.top_k]
        candidates = [
            RetrievalCandidate(
                symptom_id=self.documents[position].symptom_id,
                profile_id=self.documents[position].profile_id,
                family=self.documents[position].family,
                symptom=self.documents[position].symptom,
                score=score,
                signals=signals,
                approval_status=self.documents[position].approval_status,
                knowledge_status=(
                    "VALIDATED"
                    if self.documents[position].approval_status in
                    ("APPROVED", "APPROVED_WITH_CHANGES") else "UNVALIDATED"),
            )
            for position, score, signals in top
        ]

        top_score = candidates[0].score
        top_profile = candidates[0].profile_id

        # The unit of selection is the *profile*, not the symptom string. Three
        # phrasings of the same fault ranking 1-2-3 is agreement, not a tie, so
        # the margin is measured against the best genuinely different profile.
        rival = next((c.score for c in candidates
                      if c.profile_id != top_profile), 0.0)
        margin = round(top_score - rival, 6)

        # A candidate only competes if it is close in both absolute and
        # relative terms — at low scores a 0.07 gap is a large difference.
        def competes(candidate) -> bool:
            return (candidate.score >= top_score - self.thresholds.dominance_margin
                    and candidate.score >= top_score * 0.85)

        competing: list[str] = []
        for candidate in candidates:
            if competes(candidate) and candidate.family not in competing:
                competing.append(candidate.family)

        # Every top candidate pointing at one profile is strong evidence even
        # when no single phrasing scored highly.
        head = candidates[: min(3, len(candidates))]
        unanimous = len({c.profile_id for c in head}) == 1

        if top_score >= self.thresholds.high_match and len(competing) == 1:
            quality = "high_match"
        elif top_score >= self.thresholds.high_match:
            quality = ("high_match" if margin >= self.thresholds.dominance_margin
                       else "ambiguous")
        elif (unanimous and len(competing) == 1
                and top_score >= self.thresholds.ambiguous):
            quality = "high_match"
        elif top_score >= self.thresholds.ambiguous:
            quality = "ambiguous"
        else:
            quality = "low_information"

        return RetrievalResult(
            candidates=candidates,
            match_quality=quality,
            top_score=top_score,
            margin=margin,
            competing_families=competing,
        )
