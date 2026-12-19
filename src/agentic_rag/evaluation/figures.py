"""Figures for the evaluation report (stage 8.2), written to docs/results/figures/.

Colours follow the dataviz rules: the confusion matrix is one hue from light to dark (magnitude);
the latency breakdown groups the 13 graph nodes into 5 stages (no more than 8 categorical colours),
in a fixed order validated for colour-vision deficiency, with a 2 px surface gap between segments,
a legend, and the total written at the end of every bar (three colours are under 3:1 on white).
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # files only, never a window
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

SURFACE = "#fcfcfb"
INK = "#1f1f1e"
MUTED = "#6b6b68"
GRID = "#e6e6e3"
SEQUENTIAL_BLUE = ["#f2f7fd", "#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]

# Graph nodes grouped into the stages of the pipeline; colours in fixed categorical order.
STAGES = {
    "routing": (["router", "make_clarifying_question", "ask_user", "solution_gate"], "#2a78d6"),
    "retrieval": (["retrieve", "grade_docs", "rewrite"], "#eb6834"),
    "generation": (["generate", "baseline_generate", "chat"], "#1baf7a"),  # chat writes the reply
    "checks": (["check_code", "grade_answer"], "#eda100"),
    "review & delivery": (["review", "deliver"], "#e87ba4"),
}


def _style(axes) -> None:
    axes.set_facecolor(SURFACE)
    for side in ("top", "right"):
        axes.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        axes.spines[side].set_color(GRID)
    axes.tick_params(colors=MUTED, labelsize=9)


def confusion_matrix_png(confusion: dict, path: str | Path, title: str = "Router: gold route vs predicted") -> Path:
    """Counts in each cell, rows = gold route, columns = predicted route.

    The colour is the cell's share of its gold row, so a small route that is always right looks as
    strong as the large retrieve row (the routes are unbalanced: 8-10 rows against 32).
    """
    labels = [label.replace("_", " ") for label in confusion["labels"]]
    matrix = confusion["matrix"]
    shares = [[value / (sum(row) or 1) for value in row] for row in matrix]
    figure, axes = plt.subplots(figsize=(5.2, 4.4), facecolor=SURFACE)
    cmap = LinearSegmentedColormap.from_list("blues", SEQUENTIAL_BLUE)
    axes.imshow(shares, cmap=cmap, vmin=0, vmax=1)
    for i, row in enumerate(matrix):
        for j, value in enumerate(row):
            dark_cell = shares[i][j] > 0.55
            axes.text(j, i, str(value), ha="center", va="center", fontsize=11,
                      color="white" if dark_cell else INK, fontweight="bold" if i == j else "normal")
    axes.set_xticks(range(len(labels)), labels)
    axes.set_yticks(range(len(labels)), labels)
    axes.set_xlabel("predicted", color=MUTED, fontsize=9)
    axes.set_ylabel("gold", color=MUTED, fontsize=9)
    axes.set_title(title, loc="left", color=INK, fontsize=11, pad=22)
    axes.text(0, 1.02, "count in each cell · colour = share of the gold row", transform=axes.transAxes,
              fontsize=8, color=MUTED)
    axes.tick_params(colors=MUTED, labelsize=9, length=0)
    for spine in axes.spines.values():
        spine.set_visible(False)
    figure.tight_layout()
    return _save(figure, path)


def stage_of(node: str) -> str:
    for stage, (nodes, _) in STAGES.items():
        if node in nodes:
            return stage
    return "review & delivery"


def latency_breakdown_png(paths: dict, path: str | Path, title: str = "Mean latency per path, by stage") -> Path:
    """One horizontal stacked bar per path (e.g. hint, explain), segments = pipeline stages, in seconds."""
    names = list(paths)
    figure, axes = plt.subplots(figsize=(7.5, 0.55 * max(len(names), 2) + 1.4), facecolor=SURFACE)
    _style(axes)
    left = [0.0] * len(names)
    for stage, (_, colour) in STAGES.items():
        widths = []
        for name in names:
            node_means = paths[name].get("node_mean_ms", {})
            widths.append(sum(ms for node, ms in node_means.items() if stage_of(node) == stage) / 1000)
        if any(widths):
            axes.barh(names, widths, left=left, height=0.55, color=colour, label=stage,
                      edgecolor=SURFACE, linewidth=2)
            left = [a + b for a, b in zip(left, widths)]
    for row, total in enumerate(left):
        axes.text(total, row, f"  {total:.1f} s", va="center", fontsize=9, color=INK)
    axes.invert_yaxis()  # first path on top
    axes.set_xlabel("seconds (pauses auto-resumed, no human time)", color=MUTED, fontsize=9)
    axes.set_xlim(0, max(left + [0.1]) * 1.18)
    axes.xaxis.grid(True, color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    axes.set_title(title, loc="left", color=INK, fontsize=11, pad=24)
    axes.legend(ncol=5, loc="lower left", bbox_to_anchor=(0, 1.0), frameon=False, fontsize=8, handlelength=1.2)
    figure.tight_layout()
    return _save(figure, path)


def _save(figure, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=160, facecolor=SURFACE)
    plt.close(figure)
    return path
