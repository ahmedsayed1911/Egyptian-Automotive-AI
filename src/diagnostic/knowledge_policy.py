"""Approval-aware access to the knowledge base.

The KB ships ``UNVALIDATED_BY_MECHANIC``. This module is the single place that
decides which entries the engine may use and what approval stamp any answer
built on them must carry.

Two rules hold under every configuration:

* ``REJECTED`` knowledge is never retrievable.
* An answer derived from unreviewed knowledge is stamped ``UNVALIDATED``. It is
  never silently promoted just because the engine found it useful.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .config import KnowledgePolicy

#: Approval states that mean "a human looked at this and accepted it".
_VALIDATED_STATES = frozenset({"APPROVED", "APPROVED_WITH_CHANGES"})


@dataclass(frozen=True)
class KnowledgeEntry:
    """A KB entry plus the approval metadata the engine must preserve."""

    symptom_id: str
    profile_id: str
    approval_status: str
    raw: dict[str, Any]

    @property
    def symptom(self) -> str:
        return str(self.raw.get("symptom", ""))

    @property
    def family(self) -> str:
        return str(self.raw.get("family", ""))

    @property
    def safety_level(self) -> str:
        return str(self.raw.get("safety_level", "normal"))

    @property
    def stop_driving(self) -> bool:
        return bool(self.raw.get("stop_driving", False))

    @property
    def is_validated(self) -> bool:
        return self.approval_status in _VALIDATED_STATES


@dataclass
class KnowledgeBaseView:
    """A policy-filtered view over the KB, with its provenance attached."""

    entries: list[KnowledgeEntry]
    kb_version: str
    schema_version: str
    kb_approval_status: str
    policy: KnowledgePolicy
    excluded: dict[str, int]
    safety_messages: dict[str, dict[str, Any]]

    def by_symptom_id(self, symptom_id: str) -> KnowledgeEntry | None:
        for entry in self.entries:
            if entry.symptom_id == symptom_id:
                return entry
        return None

    def by_profile_id(self, profile_id: str) -> list[KnowledgeEntry]:
        return [e for e in self.entries if e.profile_id == profile_id]

    @property
    def knowledge_status(self) -> str:
        """The stamp any answer built on this view must carry."""
        if not self.entries:
            return "UNVALIDATED"
        validated = sum(1 for e in self.entries if e.is_validated)
        if validated == len(self.entries):
            return "VALIDATED"
        if validated == 0:
            return "UNVALIDATED"
        return "PARTIALLY_VALIDATED"

    def status_for(self, symptom_ids: Iterable[str]) -> str:
        """Approval stamp for an answer that used exactly these entries."""
        ids = list(symptom_ids)
        if not ids:
            return "UNVALIDATED"
        states = []
        for sid in ids:
            entry = self.by_symptom_id(sid)
            states.append(bool(entry and entry.is_validated))
        if all(states):
            return "VALIDATED"
        if not any(states):
            return "UNVALIDATED"
        return "PARTIALLY_VALIDATED"

    def fingerprint(self) -> str:
        """Stable identity of the *content* this view exposes.

        Used to decide whether a persisted index is still valid.
        """
        import hashlib

        digest = hashlib.sha256()
        digest.update(self.kb_version.encode("utf-8"))
        digest.update(self.schema_version.encode("utf-8"))
        digest.update(self.policy.name.encode("utf-8"))
        for entry in sorted(self.entries, key=lambda e: e.symptom_id):
            digest.update(entry.symptom_id.encode("utf-8"))
            digest.update(entry.profile_id.encode("utf-8"))
            digest.update(entry.symptom.encode("utf-8"))
            digest.update(entry.approval_status.encode("utf-8"))
        return digest.hexdigest()[:16]


def _approval_status(raw: dict[str, Any], review_index: dict[str, str]) -> str:
    """Where an entry's approval state comes from.

    Entries do not carry it inline — Phase 2.5 keeps review decisions in a
    separate artefact precisely so the KB cannot self-certify.
    """
    explicit = raw.get("approval_status")
    if isinstance(explicit, str) and explicit:
        return explicit
    return review_index.get(str(raw.get("symptom_id", "")), "UNREVIEWED")


def load_knowledge(
    kb_path: Path,
    policy: KnowledgePolicy | None = None,
    review_path: Path | None = None,
) -> KnowledgeBaseView:
    """Load the KB, apply the approval policy and record what was excluded."""
    policy = policy or KnowledgePolicy()
    payload = json.loads(Path(kb_path).read_text(encoding="utf-8"))

    review_index: dict[str, str] = {}
    if review_path is None:
        review_path = Path(kb_path).parent / "automated_review.json"
    if Path(review_path).exists():
        review = json.loads(Path(review_path).read_text(encoding="utf-8"))
        for decision in review.get("decisions", []):
            review_index[str(decision.get("symptom_id", ""))] = str(
                decision.get("approval_status", "UNREVIEWED"))

    allowed = policy.allowed_states()
    entries: list[KnowledgeEntry] = []
    excluded: dict[str, int] = {}

    for raw in payload.get("entries", []):
        status = _approval_status(raw, review_index)
        if status == "REJECTED" or status not in allowed:
            excluded[status] = excluded.get(status, 0) + 1
            continue
        entries.append(KnowledgeEntry(
            symptom_id=str(raw.get("symptom_id", "")),
            profile_id=str(raw.get("profile_id", "")),
            approval_status=status,
            raw=raw,
        ))

    source = payload.get("source", {})
    return KnowledgeBaseView(
        entries=entries,
        kb_version=str(payload.get("version", "")),
        schema_version=str(source.get("schema_version", "")),
        kb_approval_status=str(source.get("approval_status",
                                          "UNVALIDATED_BY_MECHANIC")),
        policy=policy,
        excluded=excluded,
        safety_messages={
            str(m.get("safety_code", "")): m
            for m in payload.get("safety_messages", [])
        },
    )
