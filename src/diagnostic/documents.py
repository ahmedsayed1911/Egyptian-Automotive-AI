"""Retrieval documents built from curated knowledge.

The raw KB JSON is not what gets indexed. A retrieval document is a purpose-
built text view of an entry: the symptom, the Egyptian phrasings that mean the
same thing, the family, and the component vocabulary a driver might use instead
of the symptom itself ("البوجيهات" for a misfire).

Two hard rules:

* Only curated Phase 2 knowledge is indexed. The original 10,000 Diagnosis /
  Solution rows are never a retrieval target — Phase 1 proved they are randomly
  paired.
* The document text is internal. It is never shown to a user; it exists so the
  matcher has something rich to match against.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.knowledge.cause_ontology import CAUSE_BY_ID
from src.knowledge.families import FAMILY_BY_KEY
from src.knowledge.profiles import PROFILE_BY_ID
from src.knowledge.symptom_ontology import CONCEPT_BY_KEY

from .knowledge_policy import KnowledgeBaseView, KnowledgeEntry
from .normalizer import normalize_user_input


@dataclass
class RetrievalDocument:
    symptom_id: str
    profile_id: str
    family: str
    secondary_family: str
    approval_status: str

    symptom: str
    aliases: list[str] = field(default_factory=list)
    concepts: list[str] = field(default_factory=list)
    component_terms: list[str] = field(default_factory=list)
    cause_names: list[str] = field(default_factory=list)
    question_vocabulary: list[str] = field(default_factory=list)

    safety_level: str = "normal"
    stop_driving: bool = False

    #: Dense text used by the semantic backend.
    text: str = ""
    #: Whitespace-normalized token bag used by the lexical backend.
    tokens: tuple[str, ...] = ()
    #: Exact-match alias surface forms, normalized.
    alias_keys: tuple[str, ...] = ()

    def to_metadata(self) -> dict[str, Any]:
        return {
            "symptom_id": self.symptom_id,
            "profile_id": self.profile_id,
            "family": self.family,
            "secondary_family": self.secondary_family,
            "approval_status": self.approval_status,
            "symptom": self.symptom,
            "safety_level": self.safety_level,
            "stop_driving": self.stop_driving,
        }


def _component_terms(entry: KnowledgeEntry) -> list[str]:
    """Egyptian names of the parts this symptom implicates.

    A driver often names the part instead of the behaviour — "أظن البوجيهات" —
    so the components in the differential belong in the searchable text.
    """
    terms: list[str] = []
    for cause in entry.raw.get("possible_causes", []):
        cause_obj = CAUSE_BY_ID.get(str(cause.get("cause_id", "")))
        if cause_obj is None:
            continue
        terms.extend(cause_obj.aliases)
    return list(dict.fromkeys(terms))


def _cause_names(entry: KnowledgeEntry) -> list[str]:
    names: list[str] = []
    for cause in entry.raw.get("possible_causes", []):
        cause_obj = CAUSE_BY_ID.get(str(cause.get("cause_id", "")))
        if cause_obj is not None:
            names.append(cause_obj.canonical_name_ar)
            names.append(cause_obj.canonical_name_en)
    return list(dict.fromkeys(names))


def _concept_aliases(entry: KnowledgeEntry) -> tuple[list[str], list[str]]:
    """Alias phrases contributed by the symptom concepts on this entry."""
    concepts = [str(c) for c in entry.raw.get("concepts", [])]
    aliases: list[str] = []
    for key in concepts:
        concept = CONCEPT_BY_KEY.get(key)
        if concept:
            aliases.extend(concept.phrases)
    return concepts, list(dict.fromkeys(aliases))


def build_document(entry: KnowledgeEntry) -> RetrievalDocument:
    concepts, concept_aliases = _concept_aliases(entry)
    profile = PROFILE_BY_ID.get(entry.profile_id)

    # Cues on the matched profile are the wording the classifier keys on, so
    # they are exactly the phrases a similar driver would use.
    profile_cues = list(profile.cues) if profile else []
    aliases = list(dict.fromkeys(
        [str(a) for a in entry.raw.get("aliases", [])]
        + concept_aliases + profile_cues))

    components = _component_terms(entry)
    causes = _cause_names(entry)
    questions = [str(q.get("question_ar", ""))
                 for q in entry.raw.get("follow_up_questions", [])]

    family = entry.family
    family_obj = FAMILY_BY_KEY.get(family)
    family_words = [family, family_obj.label_ar if family_obj else ""]

    parts = [
        entry.symptom,
        " ".join(aliases),
        " ".join(family_words),
        " ".join(components),
        " ".join(causes),
    ]
    text = " \n ".join(p for p in parts if p.strip())

    normalized_text = normalize_user_input(text)
    alias_keys = tuple(dict.fromkeys(
        normalize_user_input(a).comparison_text for a in aliases if a.strip()))

    return RetrievalDocument(
        symptom_id=entry.symptom_id,
        profile_id=entry.profile_id,
        family=family,
        secondary_family=str(entry.raw.get("secondary_family", "")),
        approval_status=entry.approval_status,
        symptom=entry.symptom,
        aliases=aliases,
        concepts=concepts,
        component_terms=components,
        cause_names=causes,
        question_vocabulary=questions,
        safety_level=entry.safety_level,
        stop_driving=entry.stop_driving,
        text=text,
        tokens=tuple(normalized_text.tokens),
        alias_keys=alias_keys,
    )


def build_documents(view: KnowledgeBaseView) -> list[RetrievalDocument]:
    """One document per allowed KB entry, ordered by symptom_id."""
    return [build_document(e)
            for e in sorted(view.entries, key=lambda e: e.symptom_id)]


def render_document(doc: RetrievalDocument, max_aliases: int = 12) -> str:
    """Human-readable form, for the developer trace and for documentation."""
    lines = [
        doc.symptom_id,
        "",
        "Primary symptom:",
        doc.symptom,
        "",
        "Aliases:",
        *doc.aliases[:max_aliases],
        "",
        "Family:",
        doc.family,
        "",
        "Potential components:",
        *doc.component_terms[:max_aliases],
    ]
    return "\n".join(lines)
