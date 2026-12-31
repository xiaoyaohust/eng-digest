"""Render the lesson's bilingual SVG diagrams and 1200 × 630 social cards.

Run with Python and Matplotlib. The repository supplies the Noto Sans SC font.
"""

from itertools import combinations
from pathlib import Path
import re
import warnings

import matplotlib

matplotlib.use("Agg")
from matplotlib import font_manager, pyplot as plt
from matplotlib.patches import FancyBboxPatch


SITE = Path(__file__).resolve().parents[3]
OUTPUT = SITE / "public/images/ai/missing-values-outliers-and-data-cleaning"
FONT = SITE / "scripts/fonts/NotoSansSC-Regular.ttf"
PAPER, WHITE, INK, MUTED = "#edf3f6", "#ffffff", "#192b3b", "#3d5363"
GRID, OBSERVED, MISSING, FLAG = "#cddce3", "#006a68", "#594185", "#a44425"
PALE_OBSERVED, PALE_MISSING = "#e2f2ef", "#eee8f7"

warnings.filterwarnings("error", message="Glyph .* missing")
font_manager.fontManager.addfont(FONT)
plt.rcParams.update({
    "font.family": [font_manager.FontProperties(fname=FONT).get_name(), "DejaVu Sans"],
    "svg.fonttype": "path",
    "svg.hashsalt": "parcel-mass",
})


def canvas(width, height, background=PAPER, dpi=72):
    fig = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi, facecolor=background)
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(height, 0))
    ax.set_axis_off()
    return fig, ax


def label(ax, x, y, value, size, color=INK, align="left"):
    return ax.text(x, y, value, color=color, fontsize=size, ha=align, va="center")


def box(ax, x, y, width, height, fill=WHITE, radius=9, **options):
    ax.add_patch(FancyBboxPatch(
        (x, y), width, height, facecolor=fill,
        boxstyle=f"round,pad=0,rounding_size={radius}", **options,
    ))


def line(ax, xs, ys, color=GRID, width=1.2):
    ax.plot(xs, ys, color=color, lw=width, solid_capstyle="round")


def validate_labels(fig):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    labels = [(item.get_text(), item.get_window_extent(renderer)) for item in fig.axes[0].texts]
    for name, bounds in labels:
        assert 4 < bounds.x0 < bounds.x1 < fig.bbox.x1 - 4, name
        assert 4 < bounds.y0 < bounds.y1 < fig.bbox.y1 - 4, name
    for (first, a), (second, b) in combinations(labels, 2):
        assert not a.overlaps(b), (first, second)


def plot_masses(ax, left, right, y, scale, zh):
    # Both diagrams use the lesson's fixed fences and the observed held-out masses.
    def position(mass):
        return left + mass * (right - left) / 12

    upper = position(8)
    line(ax, [left, right], [y, y], GRID, 2 * scale)
    line(ax, [left, upper], [y, y], OBSERVED, 5 * scale)
    for mass in (0, 8):
        x = position(mass)
        line(ax, [x, x], [y - 12 * scale, y + 12 * scale], OBSERVED, 1.6 * scale)
    ax.scatter([position(3), upper], [y, y], s=(7 * scale) ** 2, color=OBSERVED,
               edgecolor=WHITE, linewidth=1 * scale, zorder=4)
    ax.scatter([right], [y], s=(9 * scale) ** 2, color=FLAG, marker="D", zorder=4)
    for mass, color in ((0, MUTED), (3, OBSERVED), (8, OBSERVED), (12, FLAG)):
        label(ax, position(mass), y + 28 * scale, f"{mass} kg", 12 * scale, color, "center")
    label(ax, left, y - 23 * scale, "下界" if zh else "Lower fence", 12 * scale, MUTED, "center")
    label(ax, upper, y - 23 * scale, "上界" if zh else "Upper fence", 12 * scale, MUTED, "center")
    label(ax, right, y - 23 * scale, "超界" if zh else "Flagged", 12 * scale, FLAG, "center")


def diagram(lang):
    zh = lang == "zh"
    fig, ax = canvas(460, 350)
    title = "包裹质量 · 合成数据" if zh else "Parcel mass · Synthetic data"
    label(ax, 16, 27, title, 21)
    box(ax, 16, 54, 428, 137, edgecolor="none")
    label(ax, 30, 76, "训练记录（kg）" if zh else "Training readings (kg)", 15)
    for index, (name, values) in enumerate((("A", (2, 3, 4)), ("B", (5, 6, None, None)))):
        y = 99 + 42 * index
        label(ax, 32, y + 16, f"{name} 线路" if zh else f"Line {name}", 13)
        for column, value in enumerate(values):
            x = 109 + 53 * column
            if value is None:
                box(ax, x, y, 45, 30, PALE_MISSING, 4,
                    edgecolor=MISSING, linestyle="--", linewidth=1)
            else:
                box(ax, x, y, 45, 30, PALE_OBSERVED, 4, edgecolor="none")
            label(ax, x + 22.5, y + 15, "–" if value is None else str(value), 13,
                  MISSING if value is None else OBSERVED, "center")
        missing_count = values.count(None)
        count = f"{missing_count}/{len(values)}"
        label(ax, 428, y + 15, f"缺失 {count}" if zh else f"{count} missing", 12, MUTED, "right")

    box(ax, 16, 202, 428, 132, edgecolor="none")
    label(ax, 30, 225, "留出质量与训练界限" if zh else "Held-out masses and training fences", 15)
    plot_masses(ax, 74, 393, 284, 1, zh)

    validate_labels(fig)
    path = OUTPUT / f"parcel-mass-{lang}.svg"
    fig.savefig(path, metadata={"Title": title, "Date": None, "Creator": None})
    path.write_text(re.sub(r"[ \t]+$", "", path.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")
    plt.close(fig)


def social(lang):
    zh = lang == "zh"
    fig, ax = canvas(1200, 630, background="#10232d", dpi=100)
    accent, light = "#7ee2cf", "#f4f8fb"
    label(ax, 54, 84, "人工智能基础" if zh else "AI Foundations", 22, accent)
    line(ax, [54, 109], [116, 116], accent, 4)
    title = ("缺失值、异常值", "与数据清洗") if zh else ("Missing Values,", "Outliers, and", "Data Cleaning")
    titles = [label(ax, 52, (254 if zh else 218) + 83 * i, text, 47 if zh else 41, light)
              for i, text in enumerate(title)]
    line(ax, [54, 1146], [548, 548], "#57717e")
    topic = "无监督学习与特征工程" if zh else "Unsupervised Learning and Feature Engineering"
    label(ax, 54, 585, topic, 18, "#c0d2dc")

    box(ax, 642, 63, 504, 450, PAPER, 20, edgecolor="none")
    label(ax, 894, 112, "包裹质量 · 合成数据" if zh else "Parcel mass · Synthetic data", 21, align="center")
    for x, count, name, pale, color in (
        (672, "0/3", "A 线路缺失" if zh else "Missing on line A", PALE_OBSERVED, OBSERVED),
        (901, "2/4", "B 线路缺失" if zh else "Missing on line B", PALE_MISSING, MISSING),
    ):
        box(ax, x, 150, 215, 125, pale, 11, edgecolor="none")
        label(ax, x + 107.5, 192, count, 25, color, "center")
        label(ax, x + 107.5, 239, name, 14, color, "center")
    box(ax, 672, 290, 444, 189, WHITE, 11, edgecolor="none")
    label(ax, 894, 323, "留出质量与训练界限" if zh else "Held-out masses and training fences", 16, align="center")
    plot_masses(ax, 739, 1041, 406, 1.05, zh)

    validate_labels(fig)
    renderer = fig.canvas.get_renderer()
    assert max(item.get_window_extent(renderer).x1 for item in titles) < 620
    fig.savefig(OUTPUT / f"social-{lang}.png", dpi=100, metadata={"Software": None})
    plt.close(fig)


if __name__ == "__main__":
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for lang in ("en", "zh"):
        diagram(lang)
        social(lang)
