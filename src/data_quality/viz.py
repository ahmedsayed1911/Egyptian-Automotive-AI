"""Charts for the audit report.

Only charts that answer a question a reader would otherwise have to compute by
hand are produced. Arabic labels are reshaped and bidi-reordered so they render
as connected right-to-left text; if the optional shaping libraries or an
Arabic-capable font are missing, labels fall back to short codes and the chart
still renders (with a note).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .config import (  # noqa: E402
    COL_DIAGNOSIS,
    COL_PROBLEM,
    COL_SERVICE,
    COL_SOLUTION,
    QUALITY_GOOD,
    QUALITY_HIGH_RISK,
    QUALITY_REVIEW,
)

try:  # pragma: no cover - optional presentation dependency
    import arabic_reshaper
    from bidi.algorithm import get_display

    _SHAPING = True
except Exception:  # pragma: no cover
    _SHAPING = False

#: Fonts with Arabic coverage, in preference order.
_ARABIC_FONTS = ["Segoe UI", "Tahoma", "Arial", "Noto Naskh Arabic", "Amiri",
                 "DejaVu Sans"]

PALETTE = {
    "primary": "#2f6f9f",
    "secondary": "#8fb8d6",
    "warn": "#d9822b",
    "bad": "#c0392b",
    "good": "#3d8b5f",
    "grid": "#d9dee3",
    "text": "#22303c",
}


def _configure() -> None:
    import matplotlib.font_manager as fm

    available = {f.name for f in fm.fontManager.ttflist}
    chosen = [f for f in _ARABIC_FONTS if f in available] or ["DejaVu Sans"]
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": chosen,
            "axes.edgecolor": PALETTE["grid"],
            "axes.labelcolor": PALETTE["text"],
            "text.color": PALETTE["text"],
            "xtick.color": PALETTE["text"],
            "ytick.color": PALETTE["text"],
            "axes.grid": True,
            "grid.color": PALETTE["grid"],
            "grid.linewidth": 0.6,
            "figure.dpi": 130,
            "savefig.bbox": "tight",
        }
    )


def ar(text: object, max_chars: int = 58) -> str:
    """Render an Arabic/mixed label for matplotlib."""
    s = str(text)
    if len(s) > max_chars:
        s = s[: max_chars - 1] + "…"
    if not _SHAPING:
        return s
    try:
        return get_display(arabic_reshaper.reshape(s))
    except Exception:  # pragma: no cover
        return s


def _barh(ax, labels, values, color, xlabel):
    y = np.arange(len(labels))
    ax.barh(y, values, color=color, height=0.72)
    ax.set_yticks(y)
    ax.set_yticklabels([ar(l) for l in labels], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel(xlabel, fontsize=9)
    ax.grid(axis="y", visible=False)
    span = max(values) if len(values) else 1
    for yi, v in zip(y, values):
        ax.text(v + span * 0.01, yi, f"{v:,}", va="center", fontsize=7.5)
    ax.set_xlim(0, span * 1.12)


def plot_diagnosis_distribution(frame: pd.DataFrame, out: Path, top: int = 25) -> Path:
    _configure()
    counts = frame[COL_DIAGNOSIS].value_counts().head(top)
    fig, ax = plt.subplots(figsize=(9.5, max(3.5, 0.32 * len(counts))))
    _barh(ax, counts.index, counts.to_numpy(), PALETTE["primary"], "records")
    ax.set_title(
        f"Diagnosis distribution — {frame[COL_DIAGNOSIS].nunique()} distinct "
        f"values across {len(frame):,} rows",
        fontsize=11,
    )
    fig.savefig(out)
    plt.close(fig)
    return out


def plot_solution_distribution(frame: pd.DataFrame, out: Path, top: int = 25) -> Path:
    _configure()
    counts = frame[COL_SOLUTION].value_counts().head(top)
    fig, ax = plt.subplots(figsize=(9.5, max(3.5, 0.32 * len(counts))))
    _barh(ax, counts.index, counts.to_numpy(), PALETTE["secondary"], "records")
    ax.set_title(
        f"Solution distribution — {frame[COL_SOLUTION].nunique()} distinct values",
        fontsize=11,
    )
    fig.savefig(out)
    plt.close(fig)
    return out


def plot_service_type_distribution(frame: pd.DataFrame, out: Path) -> Path:
    _configure()
    counts = frame[COL_SERVICE].value_counts()
    fig, ax = plt.subplots(figsize=(7, max(2.4, 0.5 * len(counts) + 1.2)))
    _barh(ax, counts.index, counts.to_numpy(), PALETTE["primary"], "records")
    ax.set_title("Service Type distribution", fontsize=11)
    fig.savefig(out)
    plt.close(fig)
    return out


def plot_top_problems(frame: pd.DataFrame, out: Path, top: int = 20) -> Path:
    _configure()
    counts = frame[COL_PROBLEM].value_counts().head(top)
    fig, ax = plt.subplots(figsize=(10.5, max(3.5, 0.34 * len(counts))))
    _barh(ax, counts.index, counts.to_numpy(), PALETTE["primary"], "records")
    ax.set_title(
        f"Top {top} problem descriptions "
        f"({frame[COL_PROBLEM].nunique()} distinct in total)",
        fontsize=11,
    )
    fig.savefig(out)
    plt.close(fig)
    return out


def plot_quality_score_distribution(scored: pd.DataFrame, out: Path) -> Path:
    _configure()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 3.8), width_ratios=[2, 1])
    ax1.hist(
        scored["quality_score"],
        bins=np.arange(0, 105, 5),
        color=PALETTE["primary"],
        edgecolor="white",
    )
    ax1.set_xlabel("quality_score")
    ax1.set_ylabel("records")
    ax1.set_title("Quality score distribution", fontsize=11)

    order = [QUALITY_GOOD, QUALITY_REVIEW, QUALITY_HIGH_RISK]
    colors = [PALETTE["good"], PALETTE["warn"], PALETTE["bad"]]
    counts = [int((scored["quality_status"] == s).sum()) for s in order]
    ax2.bar(order, counts, color=colors)
    ax2.set_title("quality_status", fontsize=11)
    ax2.grid(axis="x", visible=False)
    total = max(sum(counts), 1)
    for i, c in enumerate(counts):
        ax2.text(i, c, f"{c:,}\n{c / total:.0%}", ha="center", va="bottom", fontsize=8)
    ax2.set_ylim(0, max(counts) * 1.25 if max(counts) else 1)
    fig.savefig(out)
    plt.close(fig)
    return out


def plot_diagnosis_solution_heatmap(frame: pd.DataFrame, out: Path,
                                    top: int = 22) -> Path:
    """Pair-count matrix. A flat, evenly-filled block means random pairing."""
    _configure()
    diags = frame[COL_DIAGNOSIS].value_counts().head(top).index
    sols = frame[COL_SOLUTION].value_counts().head(top).index
    table = (
        pd.crosstab(frame[COL_DIAGNOSIS], frame[COL_SOLUTION])
        .reindex(index=diags, columns=sols)
        .fillna(0)
    )
    fig, ax = plt.subplots(figsize=(13, 10))
    im = ax.imshow(table.to_numpy(), cmap="YlOrRd", aspect="auto")
    ax.set_xticks(np.arange(len(sols)))
    ax.set_xticklabels([ar(s, 40) for s in sols], rotation=45, ha="right", fontsize=6.5)
    ax.set_yticks(np.arange(len(diags)))
    ax.set_yticklabels([ar(d, 40) for d in diags], fontsize=6.5)
    ax.set_xlabel("How to Fix the Problem")
    ax.set_ylabel("Diagnosis")
    ax.set_title(
        "Diagnosis x Solution co-occurrence counts\n"
        "(a dense, uniform block indicates independent random pairing)",
        fontsize=11,
    )
    ax.grid(False)
    fig.colorbar(im, ax=ax, shrink=0.7, label="records")
    fig.savefig(out)
    plt.close(fig)
    return out


def plot_consistency_breakdown(enriched: pd.DataFrame, out: Path) -> Path:
    _configure()
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.6))
    specs = [
        ("diagnosis_solution_consistency", "Diagnosis ↔ Solution"),
        ("problem_diagnosis_plausibility", "Problem ↔ Diagnosis"),
        ("service_type_consistency", "Service Type"),
    ]
    for ax, (col, title) in zip(axes, specs):
        counts = enriched[col].value_counts()
        color = [
            PALETTE["good"]
            if k in ("CONSISTENT", "PLAUSIBLE", "SERVICE_TYPE_OK")
            else PALETTE["bad"]
            if k in ("MISMATCH", "IMPLAUSIBLE", "SERVICE_TYPE_SUSPICIOUS")
            else PALETTE["warn"]
            for k in counts.index
        ]
        ax.bar(range(len(counts)), counts.to_numpy(), color=color)
        ax.set_xticks(range(len(counts)))
        ax.set_xticklabels(counts.index, rotation=25, ha="right", fontsize=7)
        ax.set_title(title, fontsize=10)
        ax.grid(axis="x", visible=False)
        for i, v in enumerate(counts.to_numpy()):
            ax.text(i, v, f"{v:,}", ha="center", va="bottom", fontsize=7)
        ax.set_ylim(0, counts.max() * 1.2)
    fig.suptitle("Automated consistency verdicts", fontsize=11)
    fig.savefig(out)
    plt.close(fig)
    return out


def plot_safety_distribution(enriched: pd.DataFrame, out: Path) -> Path:
    _configure()
    order = ["critical", "attention", "normal", "unknown"]
    counts = [int((enriched["safety_level"] == s).sum()) for s in order]
    colors = [PALETTE["bad"], PALETTE["warn"], PALETTE["good"], PALETTE["grid"]]
    fig, ax = plt.subplots(figsize=(6.5, 3.4))
    ax.bar(order, counts, color=colors)
    ax.set_ylabel("records")
    ax.set_title("Provisional safety_level distribution", fontsize=11)
    ax.grid(axis="x", visible=False)
    total = max(sum(counts), 1)
    for i, c in enumerate(counts):
        ax.text(i, c, f"{c:,}\n{c / total:.0%}", ha="center", va="bottom", fontsize=8)
    ax.set_ylim(0, max(counts) * 1.25 if max(counts) else 1)
    fig.savefig(out)
    plt.close(fig)
    return out


def generate_all(
    frame: pd.DataFrame,
    enriched: pd.DataFrame,
    figures_dir: Path,
) -> dict[str, Path]:
    figures_dir.mkdir(parents=True, exist_ok=True)
    return {
        "diagnosis_distribution": plot_diagnosis_distribution(
            frame, figures_dir / "diagnosis_distribution.png"
        ),
        "solution_distribution": plot_solution_distribution(
            frame, figures_dir / "solution_distribution.png"
        ),
        "service_type_distribution": plot_service_type_distribution(
            frame, figures_dir / "service_type_distribution.png"
        ),
        "top_problem_descriptions": plot_top_problems(
            frame, figures_dir / "top_problem_descriptions.png"
        ),
        "quality_score_distribution": plot_quality_score_distribution(
            enriched, figures_dir / "quality_score_distribution.png"
        ),
        "diagnosis_solution_heatmap": plot_diagnosis_solution_heatmap(
            frame, figures_dir / "diagnosis_solution_heatmap.png"
        ),
        "consistency_breakdown": plot_consistency_breakdown(
            enriched, figures_dir / "consistency_breakdown.png"
        ),
        "safety_distribution": plot_safety_distribution(
            enriched, figures_dir / "safety_distribution.png"
        ),
    }
