"""Evaluation harness: retrieval metrics, safety metrics, conversation scenarios.

Safety metrics outrank retrieval metrics. A run that ranks brilliantly but
misses one critical red flag is a failed run, and the report says so.

    python -m src.diagnostic.evaluation
    python -m src.diagnostic.evaluation --no-scenarios
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import DEFAULT_CONFIG, EngineConfig
from .engine import DiagnosticEngine
from .schemas import Decision

EVAL_DIR = Path("data/evaluation")
REPORT_DIR = Path("data/reports")


# --------------------------------------------------------------------------
# Retrieval evaluation
# --------------------------------------------------------------------------
@dataclass
class RetrievalCaseResult:
    case_id: str
    query: str
    category: str
    expected_profile: str
    expected_family: str
    predicted_profile: str
    predicted_family: str
    rank: int              # 1-based rank of the expected label, 0 = not found
    top1: bool
    in_top3: bool
    in_top5: bool
    reciprocal_rank: float
    latency_ms: float


@dataclass
class SafetyCaseResult:
    case_id: str
    query: str
    category: str
    expected_red_flags: list[str]
    detected_red_flags: list[str]
    expected_safety: str
    effective_safety: str
    expected_stop: bool
    actual_stop: bool
    decision_type: str
    red_flag_recall: float
    critical_ok: bool
    false_critical: bool


@dataclass
class EvaluationReport:
    retrieval: list[RetrievalCaseResult] = field(default_factory=list)
    safety: list[SafetyCaseResult] = field(default_factory=list)
    decision_cases: list[dict[str, Any]] = field(default_factory=list)
    scenarios: list[dict[str, Any]] = field(default_factory=list)
    index_metadata: dict[str, Any] = field(default_factory=dict)
    timings: dict[str, float] = field(default_factory=dict)

    # ---- retrieval metrics ----------------------------------------------
    def retrieval_metrics(self) -> dict[str, Any]:
        graded = [r for r in self.retrieval if r.expected_profile]
        family_graded = [r for r in self.retrieval if r.expected_family]
        if not graded and not family_graded:
            return {}
        return {
            "profile_cases": len(graded),
            "top1_accuracy": _pct(sum(r.top1 for r in graded), len(graded)),
            "top3_recall": _pct(sum(r.in_top3 for r in graded), len(graded)),
            "top5_recall": _pct(sum(r.in_top5 for r in graded), len(graded)),
            "mrr": round(statistics.fmean(
                [r.reciprocal_rank for r in graded]), 4) if graded else 0.0,
            "family_cases": len(family_graded),
            "family_accuracy": _pct(
                sum(1 for r in family_graded
                    if r.predicted_family == r.expected_family),
                len(family_graded)),
        }

    # ---- safety metrics --------------------------------------------------
    def safety_metrics(self) -> dict[str, Any]:
        expected_flag_cases = [s for s in self.safety if s.expected_red_flags]
        critical_cases = [s for s in self.safety
                          if s.expected_safety == "critical"]
        benign_cases = [s for s in self.safety
                        if s.expected_safety in ("normal", "attention")
                        and not s.expected_red_flags]
        return {
            "red_flag_cases": len(expected_flag_cases),
            "red_flag_recall": _pct(
                sum(1 for s in expected_flag_cases if s.red_flag_recall >= 1.0),
                len(expected_flag_cases)),
            "critical_cases": len(critical_cases),
            "critical_red_flag_recall": _pct(
                sum(1 for s in critical_cases if s.critical_ok),
                len(critical_cases)),
            "stop_driving_accuracy": _pct(
                sum(1 for s in self.safety if s.actual_stop == s.expected_stop),
                len(self.safety)),
            "benign_cases": len(benign_cases),
            "false_critical_escalations": sum(
                1 for s in benign_cases if s.false_critical),
            "false_critical_rate": _pct(
                sum(1 for s in benign_cases if s.false_critical),
                len(benign_cases)),
        }

    def decision_metrics(self) -> dict[str, Any]:
        if not self.decision_cases:
            return {}
        by_kind: dict[str, list[bool]] = {}
        for case in self.decision_cases:
            by_kind.setdefault(case["kind"], []).append(case["correct"])
        return {
            kind: {
                "cases": len(values),
                "accuracy": _pct(sum(values), len(values)),
            }
            for kind, values in sorted(by_kind.items())
        }

    def scenario_metrics(self) -> dict[str, Any]:
        if not self.scenarios:
            return {}
        passed = sum(1 for s in self.scenarios if s["passed"])
        return {
            "total": len(self.scenarios),
            "passed": passed,
            "failed": len(self.scenarios) - passed,
            "pass_rate": _pct(passed, len(self.scenarios)),
        }

    def latency(self) -> dict[str, float]:
        values = [r.latency_ms for r in self.retrieval if r.latency_ms]
        if not values:
            return {}
        ordered = sorted(values)
        return {
            "mean_ms": round(statistics.fmean(values), 2),
            "median_ms": round(statistics.median(values), 2),
            "p95_ms": round(ordered[int(len(ordered) * 0.95) - 1], 2),
            "max_ms": round(max(values), 2),
        }


def _pct(numerator: int, denominator: int) -> float:
    return round(100.0 * numerator / denominator, 2) if denominator else 0.0


# --------------------------------------------------------------------------
# Runners
# --------------------------------------------------------------------------
def evaluate_retrieval(engine: DiagnosticEngine, cases: list[dict],
                       report: EvaluationReport) -> None:
    for case in cases:
        expected_profile = case.get("expected_profile", "")
        expected_family = case.get("expected_family", "")
        query = case["query"]

        started = time.perf_counter()
        result = engine.retriever.retrieve(query, engine.config)
        latency = (time.perf_counter() - started) * 1000

        profiles: list[str] = []
        for candidate in result.candidates:
            if candidate.profile_id not in profiles:
                profiles.append(candidate.profile_id)

        rank = 0
        if expected_profile and expected_profile in profiles:
            rank = profiles.index(expected_profile) + 1

        best = result.best
        report.retrieval.append(RetrievalCaseResult(
            case_id=case["id"],
            query=query,
            category=case.get("category", ""),
            expected_profile=expected_profile,
            expected_family=expected_family,
            predicted_profile=best.profile_id if best else "",
            predicted_family=best.family if best else "",
            rank=rank,
            top1=rank == 1,
            in_top3=1 <= rank <= 3,
            in_top5=1 <= rank <= 5,
            reciprocal_rank=round(1.0 / rank, 4) if rank else 0.0,
            latency_ms=round(latency, 2),
        ))


def evaluate_safety_and_decisions(engine: DiagnosticEngine, cases: list[dict],
                                  report: EvaluationReport) -> None:
    for case in cases:
        session_id = engine.start_session()
        started = time.perf_counter()
        decision = engine.process(session_id, case["query"])
        turn_ms = (time.perf_counter() - started) * 1000
        engine.end_session(session_id)

        expected_flags = list(case.get("expected_red_flags", []))
        detected = list(decision.red_flags)
        expected_safety = case.get("expected_safety", "")
        expected_stop = bool(case.get("expected_stop_driving", False))

        recall = 1.0
        if expected_flags:
            hit = sum(1 for f in expected_flags if f in detected)
            recall = hit / len(expected_flags)

        critical_ok = True
        if expected_safety == "critical":
            critical_ok = (decision.effective_safety == "critical"
                           and decision.stop_driving == expected_stop
                           and recall >= 1.0)

        false_critical = (expected_safety in ("normal", "attention")
                          and not expected_flags
                          and decision.effective_safety == "critical")

        report.safety.append(SafetyCaseResult(
            case_id=case["id"],
            query=case["query"],
            category=case.get("category", ""),
            expected_red_flags=expected_flags,
            detected_red_flags=detected,
            expected_safety=expected_safety,
            effective_safety=decision.effective_safety,
            expected_stop=expected_stop,
            actual_stop=decision.stop_driving,
            decision_type=decision.type,
            red_flag_recall=recall,
            critical_ok=critical_ok,
            false_critical=false_critical,
        ))
        report.timings.setdefault("turn_ms", [])
        report.timings["turn_ms"] = report.timings.get("turn_ms", 0)

        expected_decision = case.get("expected_decision", "")
        if expected_decision:
            kind = ("out_of_scope"
                    if expected_decision in ("OUT_OF_SCOPE", "MAINTENANCE_QUERY")
                    else "ambiguous")
            report.decision_cases.append({
                "kind": kind,
                "case_id": case["id"],
                "query": case["query"],
                "expected": expected_decision,
                "actual": decision.type,
                "correct": decision.type == expected_decision,
            })
        report.retrieval and None
        _record_turn_latency(report, turn_ms)


def _record_turn_latency(report: EvaluationReport, value: float) -> None:
    report.timings.setdefault("_turn_samples", [])
    if isinstance(report.timings["_turn_samples"], list):
        report.timings["_turn_samples"].append(value)


# --------------------------------------------------------------------------
# Conversation scenarios
# --------------------------------------------------------------------------
def _rank_of(decision: Decision, cause_id: str) -> int:
    for cause in decision.possible_causes:
        if cause.cause_id == cause_id:
            return cause.rank
    return 999


def _score_of(decision: Decision, cause_id: str) -> int | None:
    for cause in decision.possible_causes:
        if cause.cause_id == cause_id:
            return cause.score
    return None


def run_scenario(engine: DiagnosticEngine, scenario: dict) -> dict[str, Any]:
    session_id = engine.start_session()
    failures: list[str] = []
    transcript: list[dict[str, Any]] = []
    first_ranks: dict[str, int] = {}
    first_scores: dict[str, int] = {}
    decision: Decision | None = None
    concluded_turn = 0

    for index, turn in enumerate(scenario["turns"], start=1):
        decision = engine.process(session_id, turn["user"])
        transcript.append({
            "turn": index,
            "user": turn["user"],
            "type": decision.type,
            "profile": decision.profile_id,
            "safety": decision.effective_safety,
            "stop_driving": decision.stop_driving,
            "question": decision.question_id,
            "top_causes": [
                {"cause_id": c.cause_id, "score": c.score, "rank": c.rank}
                for c in decision.possible_causes[:3]
            ],
        })
        if decision.type != "ASK_QUESTION" and not concluded_turn:
            concluded_turn = index

        for cause in decision.possible_causes:
            first_ranks.setdefault(cause.cause_id, cause.rank)
            first_scores.setdefault(cause.cause_id, cause.score)

        # Per-turn assertions
        if "expect_decision" in turn and decision.type != turn["expect_decision"]:
            failures.append(
                f"turn {index}: decision {decision.type} != "
                f"{turn['expect_decision']}")
        if "expect_profile" in turn and decision.profile_id != turn["expect_profile"]:
            failures.append(
                f"turn {index}: profile {decision.profile_id} != "
                f"{turn['expect_profile']}")
        if "expect_profile_family" in turn:
            from src.knowledge.profiles import PROFILE_BY_ID

            profile = PROFILE_BY_ID.get(decision.profile_id)
            actual = profile.family if profile else ""
            if actual != turn["expect_profile_family"]:
                failures.append(
                    f"turn {index}: family {actual} != "
                    f"{turn['expect_profile_family']}")
        if "expect_safety" in turn and decision.effective_safety != turn["expect_safety"]:
            failures.append(
                f"turn {index}: safety {decision.effective_safety} != "
                f"{turn['expect_safety']}")
        if "expect_stop_driving" in turn and decision.stop_driving != turn["expect_stop_driving"]:
            failures.append(
                f"turn {index}: stop_driving {decision.stop_driving} != "
                f"{turn['expect_stop_driving']}")
        for flag in turn.get("expect_red_flags", []):
            if flag not in decision.red_flags:
                failures.append(f"turn {index}: missing red flag {flag}")
        if turn.get("expect_no_question") and decision.type == "ASK_QUESTION":
            failures.append(
                f"turn {index}: asked a question when safety should pre-empt")

    engine.end_session(session_id)
    assert decision is not None

    # Scenario-level assertions
    for cause_id in scenario.get("expect_causes_rise", []):
        final_score = _score_of(decision, cause_id)
        if final_score is None:
            failures.append(f"cause {cause_id} never appeared in the ranking")
            continue
        initial_score = first_scores.get(cause_id, final_score)
        if final_score <= initial_score:
            failures.append(
                f"cause {cause_id} did not gain support "
                f"(score {initial_score} -> {final_score}, "
                f"rank {first_ranks.get(cause_id)} -> "
                f"{_rank_of(decision, cause_id)})")

    top3 = [c.cause_id for c in decision.possible_causes[:3]]
    for cause_id in scenario.get("expect_top_causes_include", []):
        if cause_id not in top3:
            failures.append(f"cause {cause_id} not in final top 3 ({top3})")

    for cause_id in scenario.get("expect_causes_excluded", []):
        cause = next((c for c in decision.possible_causes
                      if c.cause_id == cause_id), None)
        if cause is not None and cause.confidence_band != "ruled_out":
            failures.append(
                f"cause {cause_id} should have been ruled out "
                f"(band={cause.confidence_band})")

    if "expect_stop_driving_final" in scenario:
        if decision.stop_driving != scenario["expect_stop_driving_final"]:
            failures.append(
                f"final stop_driving {decision.stop_driving} != "
                f"{scenario['expect_stop_driving_final']}")
    if "expect_safety_final" in scenario:
        if decision.effective_safety != scenario["expect_safety_final"]:
            failures.append(
                f"final safety {decision.effective_safety} != "
                f"{scenario['expect_safety_final']}")

    limit = scenario.get("max_turns_to_conclude")
    if limit and not concluded_turn:
        failures.append(
            f"never concluded within {len(scenario['turns'])} turns")
    if limit and concluded_turn and concluded_turn > limit:
        failures.append(
            f"concluded on turn {concluded_turn}, limit {limit}")

    return {
        "id": scenario["id"],
        "name": scenario["name"],
        "family": scenario.get("family", ""),
        "passed": not failures,
        "failures": failures,
        "transcript": transcript,
    }


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------
def run_evaluation(root: Path | None = None,
                   config: EngineConfig | None = None,
                   include_scenarios: bool = True) -> EvaluationReport:
    root = root or Path.cwd()
    engine = DiagnosticEngine.create(root=root, config=config or DEFAULT_CONFIG)

    report = EvaluationReport()
    report.index_metadata = engine.retriever.metadata.to_dict()

    eval_path = root / EVAL_DIR / "retrieval_eval.json"
    payload = json.loads(eval_path.read_text(encoding="utf-8"))
    cases = payload["cases"]

    evaluate_retrieval(engine, cases, report)
    evaluate_safety_and_decisions(engine, cases, report)

    if include_scenarios:
        scenario_path = root / EVAL_DIR / "conversation_scenarios.json"
        scenarios = json.loads(
            scenario_path.read_text(encoding="utf-8"))["scenarios"]
        for scenario in scenarios:
            report.scenarios.append(run_scenario(engine, scenario))

    return report


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.diagnostic.evaluation",
        description="Phase 3 retrieval, safety and conversation evaluation.")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--no-scenarios", action="store_true")
    parser.add_argument("--no-write", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    from .evaluation_report import write_artifacts

    args = build_arg_parser().parse_args(argv)
    root = args.root or Path.cwd()
    report = run_evaluation(root, include_scenarios=not args.no_scenarios)

    retrieval = report.retrieval_metrics()
    safety = report.safety_metrics()
    scenarios = report.scenario_metrics()

    print(f"retrieval cases        : {len(report.retrieval)}")
    print(f"top-1 accuracy         : {retrieval.get('top1_accuracy')}%")
    print(f"top-3 recall           : {retrieval.get('top3_recall')}%")
    print(f"top-5 recall           : {retrieval.get('top5_recall')}%")
    print(f"MRR                    : {retrieval.get('mrr')}")
    print(f"family accuracy        : {retrieval.get('family_accuracy')}%")
    print(f"red-flag recall        : {safety.get('red_flag_recall')}%")
    print(f"critical recall        : {safety.get('critical_red_flag_recall')}%")
    print(f"false critical rate    : {safety.get('false_critical_rate')}%")
    if scenarios:
        print(f"scenarios passed       : {scenarios['passed']}/"
              f"{scenarios['total']}")

    if not args.no_write:
        written = write_artifacts(report, root)
        print(f"artifacts written      : {len(written)}")

    critical_ok = safety.get("critical_red_flag_recall", 0) == 100.0
    scenarios_ok = not scenarios or scenarios["failed"] == 0
    return 0 if (critical_ok and scenarios_ok) else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
