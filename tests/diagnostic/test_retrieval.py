"""Hybrid retrieval, fusion, knowledge policy and index versioning."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.diagnostic.config import (
    DEFAULT_CONFIG,
    PRODUCTION_POLICY,
    EngineConfig,
    KnowledgePolicy,
    RetrievalWeights,
    SemanticConfig,
)
from src.diagnostic.documents import build_documents, render_document
from src.diagnostic.fusion import FusionInput, family_scores, fuse
from src.diagnostic.knowledge_policy import load_knowledge
from src.diagnostic.lexical_retrieval import LexicalIndex
from src.diagnostic.retrieval import HybridRetriever, IndexMetadata
from src.diagnostic.semantic_retrieval import SemanticIndex
from src.diagnostic.symptom_matcher import extract_symptoms

from .conftest import KB_PATH


class TestKnowledgePolicy:
    def test_development_policy_admits_unreviewed(self, knowledge_view):
        assert knowledge_view.entries
        assert knowledge_view.policy.allow_unreviewed is True

    def test_answers_built_on_unreviewed_knowledge_are_stamped(
            self, knowledge_view):
        assert knowledge_view.knowledge_status == "UNVALIDATED"
        assert knowledge_view.kb_approval_status == "UNVALIDATED_BY_MECHANIC"

    def test_production_policy_excludes_unreviewed(self):
        view = load_knowledge(KB_PATH, PRODUCTION_POLICY)
        assert view.entries == []
        assert view.excluded.get("UNREVIEWED", 0) > 0

    def test_rejected_is_never_allowed(self):
        for policy in (KnowledgePolicy(), PRODUCTION_POLICY):
            assert "REJECTED" not in policy.allowed_states()

    def test_status_for_a_specific_answer(self, knowledge_view):
        entry = knowledge_view.entries[0]
        assert knowledge_view.status_for([entry.symptom_id]) == "UNVALIDATED"
        assert knowledge_view.status_for([]) == "UNVALIDATED"

    def test_fingerprint_is_stable_and_content_sensitive(self, knowledge_view):
        assert knowledge_view.fingerprint() == knowledge_view.fingerprint()
        other = load_knowledge(KB_PATH, PRODUCTION_POLICY)
        assert knowledge_view.fingerprint() != other.fingerprint()


class TestDocuments:
    def test_one_document_per_allowed_entry(self, knowledge_view):
        documents = build_documents(knowledge_view)
        assert len(documents) == len(knowledge_view.entries)

    def test_documents_carry_aliases_and_components(self, knowledge_view):
        documents = build_documents(knowledge_view)
        assert any(d.aliases for d in documents)
        assert any(d.component_terms for d in documents)

    def test_document_text_is_not_raw_json(self, knowledge_view):
        documents = build_documents(knowledge_view)
        assert "{" not in documents[0].text
        assert "symptom_id" not in documents[0].text

    def test_render_is_human_readable(self, knowledge_view):
        rendered = render_document(build_documents(knowledge_view)[0])
        assert "Primary symptom:" in rendered
        assert "Family:" in rendered

    def test_order_is_deterministic(self, knowledge_view):
        first = [d.symptom_id for d in build_documents(knowledge_view)]
        assert first == sorted(first)


class TestLexical:
    def test_exact_alias_outranks_a_vague_neighbour(self, engine):
        """"البطارية نامت" must go to the battery, not to whatever embeds near."""
        scores = engine.retriever.lexical.alias_scores("البطارية نامت")
        assert scores
        best = max(scores, key=scores.get)
        assert engine.retriever.documents[best].family in (
            "battery_charging", "starting")

    def test_alias_score_is_bounded(self, engine):
        for score in engine.retriever.lexical.alias_scores(
                "الفرامل بتصفر").values():
            assert 0.0 <= score <= 1.0

    def test_lexical_scores_are_normalised(self, engine):
        scores = engine.retriever.lexical.lexical_scores("العربية بتنتش")
        assert scores
        assert max(scores.values()) == pytest.approx(1.0)

    def test_empty_query_scores_nothing(self, engine):
        assert engine.retriever.lexical.lexical_scores("") == {}
        assert engine.retriever.lexical.alias_scores("") == {}


class TestFusion:
    def test_weights_are_configurable_not_hardcoded(self, engine):
        documents = engine.retriever.documents
        data = FusionInput(
            alias={0: 1.0}, lexical={}, semantic={}, documents=documents,
            detected_symptoms=[])
        alias_heavy = fuse(data, RetrievalWeights(alias=1.0, lexical=0.0,
                                                  semantic=0.0, family=0.0,
                                                  context=0.0))
        alias_light = fuse(data, RetrievalWeights(alias=0.1, lexical=0.9,
                                                  semantic=0.0, family=0.0,
                                                  context=0.0))
        assert alias_heavy[0][1] > alias_light[0][1]

    def test_family_signal_follows_detected_concepts(self, engine):
        documents = engine.retriever.documents
        detected = extract_symptoms("الفرامل بتصفر")
        scores = family_scores(documents, detected)
        assert scores
        best = max(scores, key=scores.get)
        assert documents[best].family == "brakes"

    def test_fusion_is_deterministic(self, engine):
        documents = engine.retriever.documents
        data = FusionInput(alias={1: 0.5}, lexical={1: 0.5, 2: 0.5},
                           semantic={}, documents=documents,
                           detected_symptoms=[])
        assert fuse(data, DEFAULT_CONFIG.retrieval_weights) == \
            fuse(data, DEFAULT_CONFIG.retrieval_weights)


class TestRetrievalQuality:
    @pytest.mark.parametrize(
        "query,family",
        [
            ("العربية بتنتش ومش بتسحب", "engine_performance"),
            ("البطارية نامت", "battery_charging"),
            ("الفرامل بتصفر", "brakes"),
            ("العربية بتسخن", "overheating"),
            ("الفتيس بيزحلق", "transmission"),
            ("الشبابيك مش شغالة", "windows_accessories"),
        ],
    )
    def test_family_routing(self, engine, query, family):
        result = engine.retriever.retrieve(query, engine.config)
        assert result.best is not None
        assert result.best.family == family

    def test_offline_backend_also_routes(self, offline_engine):
        """The fallback encoder must work without any downloaded model."""
        result = offline_engine.retriever.retrieve("الفرامل بتصفر",
                                                   offline_engine.config)
        assert result.best is not None
        assert result.best.family == "brakes"
        assert offline_engine.retriever.metadata.embedding_backend == \
            "hashing_lsa"

    def test_vague_query_is_not_a_high_match(self, engine):
        result = engine.retriever.retrieve("العربية فيها صوت", engine.config)
        assert result.match_quality in ("ambiguous", "low_information")

    def test_candidates_carry_signal_breakdown(self, engine):
        result = engine.retriever.retrieve("البطارية نامت", engine.config)
        signals = result.best.signals.to_dict()
        assert set(signals) == {"alias", "lexical", "semantic", "family",
                                "context"}

    def test_candidates_carry_approval_metadata(self, engine):
        result = engine.retriever.retrieve("الفرامل بتصفر", engine.config)
        for candidate in result.candidates:
            assert candidate.approval_status == "UNREVIEWED"
            assert candidate.knowledge_status == "UNVALIDATED"

    def test_retrieval_is_deterministic(self, engine):
        first = engine.retriever.retrieve("العربية بتنتش", engine.config)
        second = engine.retriever.retrieve("العربية بتنتش", engine.config)
        assert [c.symptom_id for c in first.candidates] == \
            [c.symptom_id for c in second.candidates]

    def test_top_k_is_respected(self, engine):
        result = engine.retriever.retrieve("العربية بتسخن", engine.config)
        assert len(result.candidates) <= engine.config.thresholds.top_k


class TestIndexVersioning:
    def test_metadata_records_everything_that_invalidates_it(self, engine):
        meta = engine.retriever.metadata
        for field in ("index_version", "schema_version", "kb_version",
                      "kb_fingerprint", "knowledge_filter_policy",
                      "embedding_backend", "embedding_model",
                      "build_timestamp", "document_count"):
            assert getattr(meta, field) not in (None, "")

    def test_incompatible_index_is_not_reused(self, engine):
        meta = engine.retriever.metadata
        stale = IndexMetadata(**{**meta.to_dict(),
                                 "kb_fingerprint": "0000000000000000"})
        compatible, reason = meta.compatible_with(stale)
        assert compatible is False
        assert "kb_fingerprint" in reason

    def test_a_different_embedding_backend_invalidates(self, engine):
        meta = engine.retriever.metadata
        other = IndexMetadata(**{**meta.to_dict(),
                                 "embedding_backend": "something_else"})
        assert meta.compatible_with(other)[0] is False

    def test_identical_metadata_is_compatible(self, engine):
        meta = engine.retriever.metadata
        assert meta.compatible_with(
            IndexMetadata(**meta.to_dict()))[0] is True

    def test_index_round_trips(self, knowledge_view, tmp_path: Path):
        config = EngineConfig(semantic=SemanticConfig(backend="hashing_lsa"))
        retriever = HybridRetriever.build(knowledge_view, config)
        retriever.save(tmp_path)
        assert (tmp_path / "index_metadata.json").exists()
        assert (tmp_path / "vectors.npz").exists()
        stored = json.loads(
            (tmp_path / "index_metadata.json").read_text(encoding="utf-8"))
        assert stored["document_count"] == len(knowledge_view.entries)

        _, reason = HybridRetriever.load_or_build(knowledge_view, config,
                                                  tmp_path)
        assert reason == "loaded persisted index"

    def test_missing_index_triggers_a_build(self, knowledge_view,
                                            tmp_path: Path):
        config = EngineConfig(semantic=SemanticConfig(backend="hashing_lsa"))
        _, reason = HybridRetriever.load_or_build(
            knowledge_view, config, tmp_path / "absent")
        assert reason == "no persisted index"

    def test_policy_change_invalidates_the_index(self, knowledge_view,
                                                 tmp_path: Path):
        config = EngineConfig(semantic=SemanticConfig(backend="hashing_lsa"))
        HybridRetriever.load_or_build(knowledge_view, config, tmp_path)
        production = load_knowledge(KB_PATH, PRODUCTION_POLICY)
        _, reason = HybridRetriever.load_or_build(
            production,
            EngineConfig(policy=PRODUCTION_POLICY,
                         semantic=SemanticConfig(backend="hashing_lsa")),
            tmp_path)
        assert "stale" in reason


class TestSemanticBackend:
    def test_offline_encoder_is_deterministic(self, knowledge_view):
        config = SemanticConfig(backend="hashing_lsa")
        documents = build_documents(knowledge_view)[:40]
        first = SemanticIndex.build(documents, config)
        second = SemanticIndex.build(documents, config)
        assert first.vectors.shape == second.vectors.shape
        assert first.semantic_scores("الفرامل بتصفر") == \
            second.semantic_scores("الفرامل بتصفر")

    def test_offline_encoder_needs_no_network(self, knowledge_view):
        index = SemanticIndex.build(build_documents(knowledge_view)[:20],
                                    SemanticConfig(backend="hashing_lsa"))
        assert index.backend == "hashing_lsa"
        assert index.dimension > 0

    def test_scores_are_bounded(self, engine):
        for score in engine.retriever.semantic.semantic_scores(
                "العربية بتسخن").values():
            assert 0.0 <= score <= 1.0
