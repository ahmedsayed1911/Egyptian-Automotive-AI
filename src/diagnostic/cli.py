"""Internal development CLI. Not a product surface.

    python -m src.diagnostic.cli                     interactive
    python -m src.diagnostic.cli --trace             with developer trace
    python -m src.diagnostic.cli --query "..."       single turn
    python -m src.diagnostic.cli --rebuild-index     force an index rebuild

Sessions live in memory only. Traces contain the driver's own words, so they
are printed on request and never written to disk unless ``--save-trace`` is
passed explicitly.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import DEFAULT_CONFIG, PRODUCTION_POLICY, EngineConfig
from .engine import DiagnosticEngine
from .schemas import Decision

BANNER = """
مساعد تشخيص أعطال السيارات — واجهة تطوير داخلية
اكتب المشكلة بالعامية، أو 'خروج' للخروج.
تحذير: قاعدة المعرفة لسه ماتراجعتش من فني معتمد.
"""

_EXIT = {"خروج", "exit", "quit", "q", ":q"}
_RESET = {"جديد", "reset", "new"}


def _print_decision(decision: Decision, show_trace: bool) -> None:
    print()
    print(decision.message_ar)
    if decision.type in ("SAFETY_ALERT",) and decision.service_route:
        print(f"[route: {', '.join(decision.service_route)}]")
    print()
    if show_trace and decision.trace:
        print(decision.trace.get("_render", ""))


def _summary(decision: Decision) -> dict:
    """Concise structured view — the thing worth reading in a log."""
    return {
        "type": decision.type,
        "profile": decision.profile_id or "—",
        "symptom_id": decision.symptom_id or "—",
        "effective_safety": decision.effective_safety,
        "stop_driving": decision.stop_driving,
        "red_flags": decision.red_flags,
        "match_quality": decision.match_quality,
        "match_confidence": round(decision.match_confidence, 3),
        "knowledge_status": decision.knowledge_status,
        "top_causes": [
            {"cause_id": c.cause_id, "score": c.score,
             "band": c.confidence_band}
            for c in decision.possible_causes[:3]
        ],
        "question": decision.question_id or "—",
    }


def run_single(engine: DiagnosticEngine, query: str, show_trace: bool,
               as_json: bool) -> int:
    session_id = engine.start_session()
    decision = engine.process(session_id, query)
    if as_json:
        payload = decision.to_dict(include_trace=show_trace)
        payload["summary"] = _summary(decision)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_decision(decision, show_trace)
        print(json.dumps(_summary(decision), ensure_ascii=False, indent=2))
    return 0


def run_interactive(engine: DiagnosticEngine, show_trace: bool) -> int:
    print(BANNER)
    session_id = engine.start_session()
    while True:
        try:
            text = input("انت: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text in _EXIT:
            break
        if text in _RESET:
            engine.end_session(session_id)
            session_id = engine.start_session()
            print("\n[جلسة جديدة]\n")
            continue
        decision = engine.process(session_id, text)
        _print_decision(decision, show_trace)
    engine.end_session(session_id)
    print("مع السلامة.")
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.diagnostic.cli",
        description="Internal CLI for the Phase 3 diagnostic engine.")
    parser.add_argument("--query", help="Run a single turn and exit.")
    parser.add_argument("--trace", action="store_true",
                        help="Print the developer diagnostic trace.")
    parser.add_argument("--json", action="store_true",
                        help="Emit the structured decision as JSON.")
    parser.add_argument("--rebuild-index", action="store_true",
                        help="Force a retrieval index rebuild.")
    parser.add_argument("--production-policy", action="store_true",
                        help="Refuse unreviewed knowledge (nothing will match "
                             "until a mechanic approves entries).")
    parser.add_argument("--root", type=Path, default=None,
                        help="Project root. Defaults to the current directory.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)

    config = DEFAULT_CONFIG
    if args.production_policy:
        config = EngineConfig(policy=PRODUCTION_POLICY)

    engine = DiagnosticEngine.create(
        root=args.root, config=config, force_rebuild=args.rebuild_index)

    if args.trace or args.rebuild_index:
        meta = engine.retriever.metadata
        print(f"[index] {engine.index_reason} · {meta.document_count} docs · "
              f"{meta.embedding_backend} ({meta.embedding_dimension}d) · "
              f"kb {meta.kb_version} · policy {meta.knowledge_filter_policy}",
              file=sys.stderr)

    if args.query:
        return run_single(engine, args.query, args.trace, args.json)
    return run_interactive(engine, args.trace)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
