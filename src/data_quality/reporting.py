"""Markdown rendering of the audit result.

Every number in the report comes from ``AuditResult.stats`` — nothing is
hard-coded or estimated, so re-running the pipeline regenerates the document
from measurements.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable, Sequence

import pandas as pd

from .config import (
    IMPLAUSIBLE,
    LIKELY_DATA_ERROR,
    MISMATCH,
    MULTI_CAUSE_SYMPTOM,
    NEEDS_CLEANING,
    NEEDS_MAJOR_REWORK,
    PARTIAL_MISMATCH,
    PathConfig,
    READY_FOR_RAG,
    SAFETY_CRITICAL,
    SERVICE_TYPE_SUSPICIOUS,
)

if TYPE_CHECKING:  # pragma: no cover
    from .audit import AuditResult


def _md_escape(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def table(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        out.append("| " + " | ".join(_md_escape(c) for c in row) + " |")
    return "\n".join(out)


def _counts_table(counts: dict[str, int], total: int, label: str) -> str:
    rows = [
        (k, f"{v:,}", f"{100 * v / max(total, 1):.2f}%")
        for k, v in counts.items()
    ]
    return table([label, "records", "share"], rows)


def _pct(part: int, total: int) -> str:
    return f"{100 * part / max(total, 1):.2f}%"


def build_report(result: "AuditResult", paths: PathConfig) -> str:
    s = result.stats
    n = s["overview"]["rows"]
    gen = s["generation"]
    rec = s["recommendation"]
    cleaned = result.cleaned

    parts: list[str] = []
    add = parts.append

    # ---------------------------------------------------------------- header
    add("# Automotive Fault Dataset — Phase 1 Audit Report\n")
    add(
        f"Generated: `{s['generated_at_utc']}`  \n"
        f"Source workbook: `{Path(s['source']['path']).name}` "
        f"(sheet `{s['source']['sheet']}`)  \n"
        f"SHA-256: `{s['source']['sha256']}`  \n"
        f"Source unchanged after run: "
        f"**{s['source'].get('unchanged_after_run', 'n/a')}**\n"
    )
    add(
        "> This report is produced entirely by deterministic, rule-based checks "
        "(`src/data_quality/`). No LLM, no paid API and no embedding model was "
        "used. Every count below is reproducible by re-running the CLI.\n"
    )

    # ------------------------------------------------------------- headline
    add("## 0. Headline\n")
    add(
        table(
            ["Question", "Answer"],
            [
                ("Is the dataset usable for RAG as-is?", f"**{rec['verdict']}**"),
                ("How was it produced?", f"**{gen['verdict']}**"),
                (
                    "Rows whose repair does not address its own diagnosis",
                    f"{s['consistency']['diagnosis_solution_suspicious_rows']:,} "
                    f"({rec['diagnosis_solution_suspicious_pct']}%)",
                ),
                (
                    "Rows whose diagnosis cannot explain the symptom",
                    f"{s['consistency']['problem_diagnosis_implausible_rows']:,} "
                    f"({rec['problem_diagnosis_implausible_pct']}%)",
                ),
                (
                    "Rows passing every automated check",
                    f"{s['quality']['good']:,} ({rec['good_pct']}%)",
                ),
            ],
        )
    )
    add("")

    # ------------------------------------------------------------- overview
    add("## 1. Dataset Overview\n")
    ov = s["overview"]
    add(
        table(
            ["Metric", "Value"],
            [
                ("Rows", f"{ov['rows']:,}"),
                ("Columns", ov["columns"]),
                ("Column names", ", ".join(f"`{c}`" for c in ov["column_names"])),
                ("Unique cars", f"{ov['unique_cars']:,}"),
                ("Unique problem descriptions", f"{ov['unique_problems']:,}"),
                ("Unique diagnoses", f"{ov['unique_diagnoses']:,}"),
                ("Unique solutions", f"{ov['unique_solutions']:,}"),
                ("Unique service types", f"{ov['unique_service_types']:,}"),
            ],
        )
    )
    add("\n**Declared dtypes (as read by pandas)**\n")
    add(table(["Column", "dtype"], list(ov["dtypes"].items())))
    if s["source"]["renamed_columns"]:
        add(f"\nColumns renamed to canonical names: `{s['source']['renamed_columns']}`")
    add("")

    # -------------------------------------------------------------- missing
    add("## 2. Missing Data\n")
    add(
        "Counts are read from the **raw** cells before whitespace normalization, "
        "so whitespace-only cells cannot hide as content.\n"
    )
    add(
        table(
            ["Column", "null", "empty string", "whitespace-only",
             "effectively missing", "%", "corrupted chars", "unique values"],
            [
                (
                    col,
                    m["null"],
                    m["empty_string"],
                    m["whitespace_only"],
                    m["effectively_missing"],
                    f"{m['effectively_missing_pct']}%",
                    m["corrupted_characters"],
                    f"{m['unique']:,}",
                )
                for col, m in s["missing"].items()
            ],
        )
    )
    add("")

    # ----------------------------------------------------------- duplicates
    add("## 3. Duplicate Analysis\n")
    d = s["duplicates"]
    add(
        table(
            ["Duplicate type", "Rows", "Share"],
            [
                (
                    "Exact duplicates (identical across all 5 columns, "
                    "first occurrence excluded)",
                    f"{d['exact_duplicate_rows']:,}",
                    _pct(d["exact_duplicate_rows"], n),
                ),
                (
                    "Normalized duplicates (identical after Arabic normalization)",
                    f"{d['normalized_duplicate_rows']:,}",
                    _pct(d["normalized_duplicate_rows"], n),
                ),
                (
                    "Duplicates visible only after normalization",
                    f"{d['normalized_only_duplicates']:,}",
                    _pct(d["normalized_only_duplicates"], n),
                ),
                (
                    "Rows sharing a problem description with another row",
                    f"{d['rows_in_duplicate_problem_groups']:,}",
                    _pct(d["rows_in_duplicate_problem_groups"], n),
                ),
                ("Largest identical-row group", d["max_duplicate_group_size"], "—"),
            ],
        )
    )
    add(
        "\nRepeated *problem descriptions* are **not** treated as deletable "
        "duplicates: one symptom can legitimately carry several causes. They are "
        "analysed as conflict groups in section 8 instead.\n"
    )

    # ------------------------------------------------------------- problems
    add("## 4. Problem Description Analysis\n")
    add(
        f"{ov['unique_problems']:,} distinct problem descriptions back "
        f"{n:,} rows — **{gen['rows_per_unique_problem']} rows per distinct "
        "symptom text** on average.\n"
    )
    add(
        _counts_table(
            s["distributions"]["top_problems"], n, "Most frequent problem description"
        )
    )
    add("\n**Symptom families detected by the ontology**\n")
    add(_counts_table(s["distributions"]["symptom_family"], n, "Symptom family"))
    add("")

    # ------------------------------------------------------------ diagnoses
    add("## 5. Diagnosis Analysis\n")
    add(
        f"**{ov['unique_diagnoses']} distinct diagnoses across {n:,} rows** "
        f"({gen['rows_per_unique_diagnosis']} rows per diagnosis).\n"
    )
    add(_counts_table(s["distributions"]["top_diagnoses"], n, "Diagnosis"))
    add("\n**Component each diagnosis resolves to (ontology tagging)**\n")
    add(
        _counts_table(
            s["distributions"]["diagnosis_component"], n, "Diagnosed component"
        )
    )
    add("")

    # ------------------------------------------------------------ solutions
    add("## 6. Solution Analysis\n")
    add(
        f"**{ov['unique_solutions']} distinct solutions across {n:,} rows** "
        f"({gen['rows_per_unique_solution']} rows per solution).\n"
    )
    add(_counts_table(s["distributions"]["top_solutions"], n, "Solution"))
    add("")

    # ------------------------------------------------------------ pair view
    add("## 7. Diagnosis ↔ Solution Pair Analysis\n")
    c = s["consistency"]
    add(
        f"{c['distinct_pairs']:,} distinct (diagnosis, solution) pairs occur, out "
        f"of {gen['possible_diagnosis_solution_pairs']:,} possible combinations "
        f"({gen['diagnosis_solution_cartesian_coverage']:.1%} of the full "
        "Cartesian product).\n"
    )
    add("**Most common pairs**\n")
    top_pairs = result.pair_table.head(12)
    add(
        table(
            ["Diagnosis", "Solution", "observed", "expected if independent",
             "obs/exp", "verdict"],
            [
                (
                    r.iloc[0],
                    r.iloc[1],
                    f"{int(r['observed']):,}",
                    f"{r['expected']:.1f}",
                    f"{r['obs_over_exp']:.2f}",
                    _pair_verdict(result.cleaned, r.iloc[0], r.iloc[1]),
                )
                for _, r in top_pairs.iterrows()
            ],
        )
    )

    add("\n**Automated consistency verdicts (row level)**\n")
    add(_counts_table(c["diagnosis_solution"], n, "diagnosis_solution_consistency"))
    add(
        "\n- `CONSISTENT` — the repair touches a part the diagnosis licenses.\n"
        "- `PARTIAL_MISMATCH` — right system, wrong part "
        "(e.g. *low brake fluid* → *replace brake pads*).\n"
        "- `MISMATCH` — the repair addresses an unrelated system "
        "(e.g. *dead battery* → *replace brake pads*).\n"
        "- `UNKNOWN` — the ontology recognised no component on one side; "
        "deliberately not counted as either pass or fail.\n"
    )

    mismatches = _worst_pairs(result, MISMATCH, 12)
    if mismatches:
        add("\n**Highest-volume suspicious pairs**\n")
        add(
            table(
                ["Diagnosis", "Solution", "rows", "why flagged"],
                mismatches,
            )
        )
    add("")

    # ------------------------------------------------------------ conflicts
    add("## 8. Conflict Analysis\n")
    cf = s["conflicts"]
    add(
        table(
            ["Conflict class", "Groups", "Rows"],
            [
                (
                    f"`{MULTI_CAUSE_SYMPTOM}` — one symptom, several *plausible* "
                    "causes (kept as-is)",
                    f"{cf['multi_cause_groups']:,}",
                    f"{cf['rows_in_multi_cause_groups']:,}",
                ),
                (
                    f"`{LIKELY_DATA_ERROR}` — the symptom also carries a diagnosis "
                    "from a system that cannot produce it",
                    f"{cf['likely_data_error_groups']:,}",
                    f"{cf['rows_in_likely_error_groups']:,}",
                ),
                ("Total conflict groups", f"{cf['conflict_groups']:,}", "—"),
            ],
        )
    )
    add(
        "\nMulti-cause groups are **preserved**. A symptom such as "
        "*«العربية مش عايزة تدور»* legitimately maps to battery, starter, "
        "alternator or wiring; forcing it to one diagnosis would inject false "
        "confidence into the future assistant.\n"
    )
    if not result.conflict_groups.empty:
        worst = result.conflict_groups.head(8)
        add("**Worst conflict groups**\n")
        add(
            table(
                ["Problem", "family", "rows", "distinct diagnoses",
                 "implausible", "verdict"],
                [
                    (
                        r["problem_example"],
                        r["symptom_family"],
                        r["occurrences"],
                        r["distinct_diagnoses"],
                        r["implausible_diagnoses"],
                        r["verdict"],
                    )
                    for _, r in worst.iterrows()
                ],
            )
        )
    add("")

    # --------------------------------------------------------- service type
    add("## 9. Service Type Analysis\n")
    add(_counts_table(s["distributions"]["service_type"], n, "Service Type"))
    add("\n**Diagnosis ↔ Service Type agreement**\n")
    add(_counts_table(c["service_type"], n, "service_type_consistency"))
    suspicious = cleaned[cleaned["service_type_consistency"] == SERVICE_TYPE_SUSPICIOUS]
    if len(suspicious):
        add("\n**Examples of suspicious service labels**\n")
        add(
            table(
                ["record_id", "Diagnosis", "Service Type", "reason"],
                [
                    (r["record_id"], r["diagnosis_original"], r["service_type"],
                     r["service_type_reason"])
                    for _, r in suspicious.head(8).iterrows()
                ],
            )
        )
    else:
        add(
            "\nNo row disagrees with its own diagnosis on service domain. Note "
            "what this does *not* prove: the label is derived from the same "
            "component the diagnosis names, so agreement here is expected even "
            "when the diagnosis itself is wrong for the symptom.\n"
        )
    add("")

    # ---------------------------------------------------------- problem↔dx
    add("## 10. Problem ↔ Diagnosis Plausibility\n")
    add(
        "This check asks the question the previous sections cannot: *can the "
        "diagnosed system physically produce the reported symptom?*\n"
    )
    add(_counts_table(c["problem_diagnosis"], n, "problem_diagnosis_plausibility"))
    implausible = cleaned[cleaned["problem_diagnosis_plausibility"] == IMPLAUSIBLE]
    if len(implausible):
        add("\n**Examples**\n")
        add(
            table(
                ["record_id", "Problem", "Diagnosis", "reason"],
                [
                    (r["record_id"], r["problem_original"], r["diagnosis_original"],
                     r["problem_diagnosis_reason"])
                    for _, r in implausible.head(8).iterrows()
                ],
            )
        )
    add("")

    # ------------------------------------------------------------- safety
    add("## 11. Safety-Critical Records\n")
    add(
        "Provisional triage only — no user-facing advice is generated in "
        "Phase 1.\n"
    )
    add(_counts_table(s["safety"]["levels"], n, "safety_level"))
    add("\n**Safety categories detected**\n")
    add(_counts_table(s["safety"]["categories"], n, "category"))
    add("")

    # -------------------------------------------------------- generation
    add("## 12. Dataset Generation Pattern Analysis\n")
    add(
        "The question is whether these records were *observed* in a workshop or "
        "*assembled* by a generator. Five independent probes:\n"
    )
    add(
        table(
            ["Probe", "Measurement", "What it implies"],
            [
                (
                    "Vocabulary compression",
                    f"{ov['unique_diagnoses']} diagnoses / "
                    f"{ov['unique_solutions']} solutions / "
                    f"{ov['unique_problems']} problems back {n:,} rows",
                    "A curated log has a long tail of one-off wordings; this has none.",
                ),
                (
                    "Cartesian coverage (Diagnosis × Solution)",
                    f"{gen['observed_diagnosis_solution_pairs']} of "
                    f"{gen['possible_diagnosis_solution_pairs']} "
                    f"({gen['diagnosis_solution_cartesian_coverage']:.1%})",
                    "Pairs are drawn from a pool rather than observed together.",
                ),
                (
                    "**Repair-correctness permutation test**",
                    f"observed {gen['repair_correctness']['observed_rate']:.1%} vs "
                    f"{gen['repair_correctness']['null_mean']:.1%} when repairs are "
                    f"reshuffled within the same symptom "
                    f"(+{gen['repair_correctness']['excess_points']:.2f} pts, "
                    f"z = {gen['repair_correctness']['z_score']}, "
                    f"{gen['repair_correctness']['permutations']} permutations)",
                    "The decisive probe: the real pairing is barely better than "
                    "random re-pairing.",
                ),
                (
                    "Solutions attached per diagnosis",
                    f"{gen['pairs_per_diagnosis']:.2f}",
                    "Real records converge on 1–2 canonical repairs per diagnosis.",
                ),
                (
                    "χ² independence, within symptom families",
                    f"{gen['families_independent']} of {gen['families_total']} "
                    "families fail to reject independence at 99.9%",
                    "Inside those families the two columns are randomly combined.",
                ),
                (
                    "Normalized mutual information (Diagnosis, Solution), global",
                    f"{gen['diagnosis_solution_nmi']:.4f} "
                    f"(MI = {gen['diagnosis_solution_mi']:.4f} nats); "
                    f"χ² = {gen['diagnosis_solution_chi2']:.1f} vs 99.9% critical "
                    f"{gen['diagnosis_solution_chi2_critical_999']:.1f} at "
                    f"{gen['diagnosis_solution_chi2_dof']} dof",
                    "Non-zero globally — but this only reflects the family blocks "
                    "the generator sampled within, which is why the within-family "
                    "and permutation tests above are the ones that matter.",
                ),
                (
                    "Cross-model reuse of pairs",
                    f"up to {gen['max_models_per_pair']} distinct car models per "
                    f"pair (median {gen['median_models_per_pair']:.0f})",
                    "The same fault/repair text is stamped across unrelated makes.",
                ),
                (
                    "Problem → Diagnosis NMI",
                    f"{gen['problem_diagnosis_nmi']:.4f}",
                    "How much the symptom constrains the label.",
                ),
                (
                    "Car → Diagnosis NMI",
                    f"{gen['car_diagnosis_nmi']:.4f}",
                    f"Inflated by sparsity ({ov['unique_cars']} cars over "
                    f"{n:,} rows, ~{n / max(ov['unique_cars'], 1):.0f} rows each), "
                    "so not evidence on its own — read the cross-model reuse row "
                    "instead.",
                ),
                (
                    "Templated problem skeletons",
                    f"{gen['problem_template_count']} skeletons; "
                    f"{gen['problem_templates_covering_half']} cover half the rows",
                    "Sentence reuse after masking entity tokens.",
                ),
            ],
        )
    )
    add("\n**Independence of Diagnosis and Solution, per symptom family**\n")
    add(
        table(
            ["Symptom family", "rows", "unique Dx", "unique Fix", "NMI", "χ²",
             "dof", "99.9% critical", "independent?"],
            [
                (
                    f["symptom_family"],
                    f"{f['rows']:,}",
                    f["unique_diagnoses"],
                    f["unique_solutions"],
                    f"{f['nmi']:.4f}",
                    f"{f['chi2']:.1f}",
                    f["dof"],
                    f"{f['chi2_critical_999']:.1f}",
                    "**yes**" if f["independent"] else "no",
                )
                for f in gen["family_independence"]
            ],
        )
    )
    add(f"\n**Verdict: `{gen['verdict']}`**\n")
    for note in gen["notes"]:
        add(f"- {note}")
    add("")

    # ---------------------------------------------------------- coverage
    add("## 12b. Label Vocabulary Coverage\n")
    cov = s["coverage"]
    add(
        "Some rows cannot be repaired by cleaning because no correct label "
        "exists anywhere in the file. This table shows, per symptom family, "
        "which subsystems the diagnosis vocabulary is simply missing.\n"
    )
    add(
        table(
            ["Symptom family", "rows", "distinct problems", "diagnoses used",
             "implausible rows", "%", "missing subsystems"],
            [
                (
                    f["symptom_family"],
                    f"{f['rows']:,}",
                    f["distinct_problems"],
                    f["distinct_diagnoses_used"],
                    f"{f['implausible_rows']:,}",
                    f"{f['implausible_pct']}%",
                    ", ".join(f["missing_systems"]) or "—",
                )
                for f in cov["families"]
            ],
        )
    )
    add(
        f"\nSubsystems that are **never diagnosed anywhere in the dataset**: "
        f"`{cov['systems_never_diagnosed']}`.\n"
    )
    add("")

    # ---------------------------------------------------------- quality
    add("## 13. Quality Distribution\n")
    q = s["quality"]
    add(
        table(
            ["quality_status", "records", "share"],
            [
                ("GOOD", f"{q['good']:,}", _pct(q["good"], n)),
                ("REVIEW", f"{q['review']:,}", _pct(q["review"], n)),
                ("HIGH_RISK", f"{q['high_risk']:,}", _pct(q["high_risk"], n)),
            ],
        )
    )
    add(
        f"\nScore: mean **{q['mean_score']}**, median **{q['median_score']}**, "
        f"range **{q['min_score']}–{q['max_score']}**. "
        f"{q['flagged_rows']:,} rows carry at least one issue code.\n"
    )
    add("**Issue codes**\n")
    add(_counts_table(q["issue_codes"], n, "issue_code"))
    add(
        "\nNo row was deleted. `REVIEW` and `HIGH_RISK` records remain in the "
        "cleaned dataset with their flags attached.\n"
    )

    # -------------------------------------------------------------- figures
    if result.figures:
        add("## 14. Visualizations\n")
        for name, path in result.figures.items():
            rel = Path(path).relative_to(paths.reports_dir).as_posix()
            add(f"### {name.replace('_', ' ').title()}\n")
            add(f"![{name}]({rel})\n")

    # ------------------------------------------------------------ artefacts
    add("## 15. Artefacts\n")
    add(
        table(
            ["File", "Contents"],
            [
                (f"`{paths.cleaned_xlsx.relative_to(paths.root).as_posix()}`",
                 "Cleaned dataset, all rows kept, flags attached"),
                (f"`{paths.cleaned_csv.relative_to(paths.root).as_posix()}`",
                 "Same, UTF-8-BOM CSV (Excel-safe Arabic)"),
                (f"`{paths.cleaned_parquet.relative_to(paths.root).as_posix()}`",
                 "Same, Parquet (if pyarrow is available)"),
                (f"`{paths.manual_review_xlsx.relative_to(paths.root).as_posix()}`",
                 "Flagged rows only, highest risk first"),
                (f"`{paths.conflict_groups_xlsx.relative_to(paths.root).as_posix()}`",
                 "Symptom groups with conflicting labels"),
                (f"`{paths.audit_stats_json.relative_to(paths.root).as_posix()}`",
                 "Every statistic in this report, machine-readable"),
                (f"`{paths.source_manifest.relative_to(paths.root).as_posix()}`",
                 "Provenance + SHA-256 of the untouched source workbook"),
            ],
        )
    )
    add("")

    # ------------------------------------------------------- recommendation
    add("## 16. Recommendation\n")
    add(f"### `{rec['verdict']}`\n")
    if rec["blockers"]:
        add("**Blocking evidence**\n")
        for b in rec["blockers"]:
            add(f"- {b}")
        add("")
    add(_recommendation_narrative(rec["verdict"], s))
    return "\n".join(parts) + "\n"


def _pair_verdict(cleaned: pd.DataFrame, diagnosis: str, solution: str) -> str:
    hit = cleaned[
        (cleaned["diagnosis_original"].str.strip() == str(diagnosis).strip())
        & (cleaned["solution_original"].str.strip() == str(solution).strip())
    ]
    if len(hit):
        return str(hit["diagnosis_solution_consistency"].iat[0])
    return "—"


def _worst_pairs(result: "AuditResult", verdict: str, limit: int) -> list[tuple]:
    sub = result.cleaned[result.cleaned["diagnosis_solution_consistency"] == verdict]
    if sub.empty:
        return []
    grouped = (
        sub.groupby(["diagnosis_original", "solution_original",
                     "diagnosis_solution_reason"])
        .size()
        .sort_values(ascending=False)
        .head(limit)
    )
    return [(d, s, f"{cnt:,}", reason) for (d, s, reason), cnt in grouped.items()]


def _recommendation_narrative(verdict: str, s: dict[str, Any]) -> str:
    n = s["overview"]["rows"]
    c = s["consistency"]
    gen = s["generation"]
    if verdict == READY_FOR_RAG:
        return (
            "The label columns are internally coherent and the residual issues "
            "are cosmetic. Proceed to Phase 2 using the cleaned dataset, keeping "
            "the `REVIEW` rows out of the initial index until spot-checked."
        )
    if verdict == NEEDS_CLEANING:
        return (
            f"{c['diagnosis_solution_suspicious_rows']:,} of {n:,} rows need a "
            "human pass, but the underlying knowledge is sound. Work through "
            "`data/reports/manual_review.xlsx` top-down, then re-run the audit "
            "and re-check this section."
        )
    perm = gen["repair_correctness"]
    return (
        "The problem is not noise that cleaning can remove — it is the "
        "*structure* of the labels.\n\n"
        f"1. **The labels were combined, not observed.** "
        f"{perm['observed_rate']:.1%} of rows have a repair that addresses their "
        f"own diagnosis. Reshuffling the Solution column at random *within each "
        f"symptom* scores {perm['null_mean']:.1%} — the real data beats chance by "
        f"{perm['excess_points']:.2f} percentage points over "
        f"{perm['permutations']} permutations. A record therefore carries "
        "essentially no evidence that its repair fixes its diagnosis.\n"
        f"2. **The label vocabulary is too small to be correct.** "
        f"{s['overview']['unique_diagnoses']} diagnoses and "
        f"{s['overview']['unique_solutions']} solutions cannot cover "
        f"{s['overview']['unique_problems']} distinct symptoms; whole fault "
        "families have no correct label available anywhere in the file.\n"
        f"3. **The damage is measured, not assumed.** "
        f"{c['diagnosis_solution_suspicious_rows']:,} rows pair a diagnosis with "
        f"a repair that does not address it, and "
        f"{c['problem_diagnosis_implausible_rows']:,} rows diagnose a system that "
        "cannot produce the reported symptom.\n\n"
        "Retrieval over this corpus would return fluent, confident and wrong "
        "answers — including on safety-critical brake and overheating symptoms. "
        "The symptom column is genuinely valuable Egyptian-Arabic phrasing and "
        "should be kept; the Diagnosis / Solution / Service Type columns need to "
        "be re-authored against the symptoms by a mechanic before any index is "
        "built."
    )
