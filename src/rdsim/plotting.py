"""Shared chart style for static report figures (matplotlib).

Colours follow a validated palette: categorical slots in fixed order (validated for up to
three series in any arrangement), a single-hue blue ramp for ordered levels and maps, and
neutral inks for text, grid and axes. Text never takes a series colour.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt

SURFACE = "#ffffff"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
CONTEXT = "#9c9c9c"  # neutral line for context series
NO_DATA = "#efefef"

# categorical slots, in this order only
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"

# ordinal ramp for AMPDS levels A (lightest) … E (darkest); validated with --ordinal
LEVEL_COLORS = dict(
    zip("ABCDE", ["#84b9f3", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"], strict=True)
)

# sequential ramp for maps (light = low)
SEQ_BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

SOURCE = "Source: Berliner Feuerwehr Open Data (CC BY 4.0)"


def apply_style() -> None:
    mpl.rcParams.update(
        {
            "figure.facecolor": SURFACE,
            "axes.facecolor": SURFACE,
            "savefig.facecolor": SURFACE,
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "text.color": INK,
            "axes.labelcolor": INK_2,
            "axes.edgecolor": AXIS,
            "axes.linewidth": 0.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "axes.grid": True,
            "axes.grid.axis": "y",
            "axes.axisbelow": True,
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "grid.linestyle": "-",
            "xtick.color": INK_2,
            "ytick.color": INK_2,
            "xtick.major.size": 0,
            "ytick.major.size": 0,
            "lines.linewidth": 2,
            "lines.solid_capstyle": "round",
            "legend.frameon": False,
            "legend.fontsize": 9,
        }
    )


def new_figure(title: str, subtitle: str | None = None, size=(8, 4.5), **kwargs):
    fig, ax = plt.subplots(figsize=size, **kwargs)
    fig.subplots_adjust(top=0.80 if subtitle else 0.86, bottom=0.16, left=0.08, right=0.97)
    fig.text(0.02, 0.95, title, fontsize=13, fontweight="bold", color=INK, va="top")
    if subtitle:
        fig.text(0.02, 0.885, subtitle, fontsize=9.5, color=INK_2, va="top")
    return fig, ax


def footnote(fig, text: str = SOURCE) -> None:
    fig.text(0.02, 0.02, text, fontsize=8, color=INK_2, va="bottom")


def save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
