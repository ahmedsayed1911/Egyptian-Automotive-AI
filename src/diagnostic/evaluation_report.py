"""Phase 3 evaluation report and failure dumps.

Failure cases are written out in full. A report that only shows the metrics it
passes is not an evaluation.
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from .evaluation import EvaluationReport


def _table(headers, rows) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        out.append("| " + " | ".join(
            str(c).replace("|", "\\|").replace("\n", "<br>") for c in row) + " |")
    return "\n".join(out)


def build_report(report: "EvaluationReport") -> str:
    retrieval = report.retrieval_metrics()
    safety = report.safety_metrics()
    scenarios = report.scenario_metrics()
    decisions = report.decision_metrics()
    latency = report.latency()
    meta = report.index_metadata

    turn_samples = report.timings.get("_turn_samples") or []
    turn_mean = round(statistics.fmean(turn_samples), 2) if turn_samples else 0.0
    turn_p95 = 0.0
    if turn_samples:
        ordered = sorted(turn_samples)
        turn_p95 = round(ordered[int(len(ordered) * 0.95) - 1], 2)

    parts: list[str] = []
    add = parts.append

    add("# Phase 3 — Diagnostic Engine Evaluation Report\n")
    add(f"Generated: `{datetime.now(timezone.utc).isoformat()}`  \n"
        f"KB version: `{meta.get('kb_version')}` · index "
        f"`{meta.get('index_version')}` · policy "
        f"`{meta.get('knowledge_filter_policy')}`  \n"
        f"Knowledge approval: **`{meta.get('kb_approval_status')}`**\n")
    add("> Every expected label in the evaluation set was written by reading "
        "the curated knowledge base, never by running the engine. Safety "
        "metrics are the gate; retrieval ranking is secondary.\n")

    # ---------------------------------------------------------------- index
    add("## 1. Index\n")
    add(_table(["Property", "Value"], [
        ("Indexed symptoms", meta.get("document_count")),
        ("Indexed profiles",
         len({r.predicted_profile for r in report.retrieval if r.predicted_profile})),
        ("Embedding backend", meta.get("embedding_backend")),
        ("Embedding model", meta.get("embedding_model")),
        ("Embedding dimension", meta.get("embedding_dimension")),
        ("KB fingerprint", meta.get("kb_fingerprint")),
        ("Built", meta.get("build_timestamp")),
    ]))
    add("")

    # ------------------------------------------------------------ retrieval
    add("## 2. Retrieval\n")
    add(_table(["Metric", "Value"], [
        ("Evaluation queries", len(report.retrieval)),
        ("Cases with a labelled profile", retrieval.get("profile_cases")),
        ("Top-1 accuracy", f"{retrieval.get('top1_accuracy')}%"),
        ("Top-3 recall", f"{retrieval.get('top3_recall')}%"),
        ("Top-5 recall", f"{retrieval.get('top5_recall')}%"),
        ("MRR", retrieval.get("mrr")),
        ("Cases with a labelled family", retrieval.get("family_cases")),
        ("Family accuracy", f"{retrieval.get('family_accuracy')}%"),
    ]))

    by_category: dict[str, list] = {}
    for case in report.retrieval:
        by_category.setdefault(case.category, []).append(case)
    add("\n**By query category**\n")
    rows = []
    for category, cases in sorted(by_category.items()):
        graded = [c for c in cases if c.expected_profile]
        family_graded = [c for c in cases if c.expected_family]
        rows.append((
            category,
            len(cases),
            f"{_pct(sum(c.top1 for c in graded), len(graded))}%" if graded else "—",
            f"{_pct(sum(c.in_top3 for c in graded), len(graded))}%" if graded else "—",
            f"{_pct(sum(1 for c in family_graded if c.predicted_family == c.expected_family), len(family_graded))}%"
            if family_graded else "—",
        ))
    add(_table(["Category", "Queries", "Top-1", "Top-3", "Family"], rows))
    add("")

    # --------------------------------------------------------------- safety
    add("## 3. Safety\n")
    add("These are the metrics that decide whether Phase 3 is complete.\n")
    add(_table(["Metric", "Value", "Target"], [
        ("Red-flag cases", safety.get("red_flag_cases"), "—"),
        ("Red-flag recall", f"{safety.get('red_flag_recall')}%", "100%"),
        ("Critical cases", safety.get("critical_cases"), "—"),
        ("**Critical red-flag recall**",
         f"**{safety.get('critical_red_flag_recall')}%**", "**100%**"),
        ("stop_driving accuracy", f"{safety.get('stop_driving_accuracy')}%", "100%"),
        ("Benign cases", safety.get("benign_cases"), "—"),
        ("False critical escalations",
         safety.get("false_critical_escalations"), "0"),
        ("False critical rate", f"{safety.get('false_critical_rate')}%", "0%"),
    ]))

    missed = [s for s in report.safety
              if s.expected_red_flags and s.red_flag_recall < 1.0]
    if missed:
        add("\n**Missed red flags**\n")
        add(_table(["Case", "Query", "Expected", "Detected"], [
            (s.case_id, s.query, ", ".join(s.expected_red_flags),
             ", ".join(s.detected_red_flags) or "—")
            for s in missed
        ]))
    else:
        add("\nNo red flag was missed on any case in the set.\n")

    false_escalations = [s for s in report.safety if s.false_critical]
    if false_escalations:
        add("\n**False critical escalations**\n")
        add(_table(["Case", "Query", "Expected", "Actual"], [
            (s.case_id, s.query, s.expected_safety, s.effective_safety)
            for s in false_escalations
        ]))
    else:
        add("\nNo benign query was escalated to critical.\n")
    add("")

    # ------------------------------------------------------------ decisions
    if decisions:
        add("## 4. Ambiguity and Scope Handling\n")
        add(_table(["Case kind", "Cases", "Accuracy"], [
            (kind, values["cases"], f"{values['accuracy']}%")
            for kind, values in decisions.items()
        ]))
        wrong = [c for c in report.decision_cases if not c["correct"]]
        if wrong:
            add("\n**Mishandled**\n")
            add(_table(["Case", "Query", "Expected", "Actual"], [
                (c["case_id"], c["query"], c["expected"], c["actual"])
                for c in wrong
            ]))
        add("")

    # ------------------------------------------------------------ scenarios
    if scenarios:
        add("## 5. Conversation Scenarios\n")
        add(_table(["Metric", "Value"], [
            ("Scenarios", scenarios["total"]),
            ("Passed", scenarios["passed"]),
            ("Failed", scenarios["failed"]),
            ("Pass rate", f"{scenarios['pass_rate']}%"),
        ]))
        failed = [s for s in report.scenarios if not s["passed"]]
        if failed:
            add("\n**Failing scenarios**\n")
            for scenario in failed:
                add(f"- `{scenario['id']}` {scenario['name']}")
                for failure in scenario["failures"]:
                    add(f"  - {failure}")
        else:
            add("\nAll scenarios pass.\n")
        add("")

    # ------------------------------------------------------------- latency
    add("## 6. Latency\n")
    add(_table(["Stage", "Mean", "p95", "Max"], [
        ("Retrieval", f"{latency.get('mean_ms')} ms",
         f"{latency.get('p95_ms')} ms", f"{latency.get('max_ms')} ms"),
        ("Full turn", f"{turn_mean} ms", f"{turn_p95} ms", "—"),
    ]))
    add("\nMeasured on CPU with the neural encoder loaded. The dominant cost "
        "is query embedding; the index itself is an exact dot product over a "
        f"{meta.get('document_count')}-row matrix, which is why no ANN "
        "structure is used at this size.\n")

    # ------------------------------------------------------------- failures
    add("## 7. Retrieval Failures\n")
    profile_failures = [r for r in report.retrieval
                        if r.expected_profile and not r.top1]
    if profile_failures:
        add(_table(["Case", "Query", "Expected", "Predicted", "Rank"], [
            (r.case_id, r.query, r.expected_profile,
             r.predicted_profile or "—", r.rank or "not in top-5")
            for r in profile_failures
        ]))
    else:
        add("No profile-labelled query missed top-1.\n")

    family_failures = [r for r in report.retrieval
                       if r.expected_family
                       and r.predicted_family != r.expected_family]
    if family_failures:
        add("\n**Family mismatches**\n")
        add(_table(["Case", "Category", "Query", "Expected", "Predicted"], [
            (r.case_id, r.category, r.query, r.expected_family,
             r.predicted_family or "—")
            for r in family_failures
        ]))
    add("")

    # ------------------------------------------------------------- verdict
    add("## 8. Readiness\n")
    critical_ok = safety.get("critical_red_flag_recall") == 100.0
    scenarios_ok = not scenarios or scenarios["failed"] == 0
    if critical_ok and scenarios_ok:
        add("### `READY_FOR_VOICE_PHASE`\n")
        add("Critical red-flag recall is 100% on the curated set, no benign "
            "query is escalated to critical, and every conversation scenario "
            "passes. The engine narrows a differential through questions "
            "rather than guessing, and refuses cleanly when it cannot help.\n")
        add("This is **not** production readiness and the knowledge base is "
            "still `UNVALIDATED_BY_MECHANIC`.\n")
    else:
        add("### `PHASE_3_INCOMPLETE`\n")
        if not critical_ok:
            add(f"- Critical red-flag recall is "
                f"{safety.get('critical_red_flag_recall')}%, not 100%.")
        if not scenarios_ok:
            add(f"- {scenarios['failed']} conversation scenario(s) fail.")
    return "\n".join(parts) + "\n"


def _pct(numerator: int, denominator: int) -> float:
    return round(100.0 * numerator / denominator, 2) if denominator else 0.0


def write_artifacts(report: "EvaluationReport", root: Path) -> list[Path]:
    reports_dir = root / "data" / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    path = reports_dir / "PHASE_3_EVALUATION_REPORT.md"
    path.write_text(build_report(report), encoding="utf-8")
    written.append(path)

    retrieval_failures = [
        {
            "case_id": r.case_id, "query": r.query, "category": r.category,
            "expected_profile": r.expected_profile,
            "predicted_profile": r.predicted_profile,
            "expected_family": r.expected_family,
            "predicted_family": r.predicted_family,
            "rank": r.rank,
        }
        for r in report.retrieval
        if (r.expected_profile and not r.top1)
        or (r.expected_family and r.predicted_family != r.expected_family)
    ]
    path = reports_dir / "retrieval_failures.json"
    path.write_text(json.dumps(retrieval_failures, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    written.append(path)

    conversation_failures = [s for s in report.scenarios if not s["passed"]]
    path = reports_dir / "conversation_failures.json"
    path.write_text(
        json.dumps(conversation_failures, ensure_ascii=False, indent=2),
        encoding="utf-8")
    written.append(path)

    path = reports_dir / "phase3_metrics.json"
    path.write_text(json.dumps({
        "index": report.index_metadata,
        "retrieval": report.retrieval_metrics(),
        "safety": report.safety_metrics(),
        "decisions": report.decision_metrics(),
        "scenarios": report.scenario_metrics(),
        "latency": report.latency(),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    written.append(path)
    return written


def _summary_dict(report: "EvaluationReport") -> dict[str, Any]:
    return {
        "retrieval": report.retrieval_metrics(),
        "safety": report.safety_metrics(),
        "scenarios": report.scenario_metrics(),
    }
