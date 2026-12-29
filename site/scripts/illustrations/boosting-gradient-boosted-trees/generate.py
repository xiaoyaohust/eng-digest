"""Draw the lesson's bilingual SVGs and share cards from its NumPy experiment.

Run with NumPy and Matplotlib installed:
    python site/scripts/illustrations/boosting-gradient-boosted-trees/generate.py
"""
import contextlib
import io
from pathlib import Path
import re
import warnings

import matplotlib

matplotlib.use("Agg")
from matplotlib import font_manager
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
import numpy as np


SITE = Path(__file__).resolve().parents[3]
ARTICLE = SITE / "src/content/ai/boosting-and-gradient-boosted-trees.md"
OUTPUT = SITE / "public/images/ai/boosting-gradient-boosted-trees"
FONT = SITE / "scripts/fonts/NotoSansSC-Regular.ttf"
INK, MUTED, GRID, PAPER = "#15273b", "#3e566a", "#d4e1e7", "#f1f7f8"
BLUE, AMBER = "#006981", "#a34b1a"
DASH = (0, (4, 2))

warnings.filterwarnings("error", message="Glyph .* missing")
font_manager.fontManager.addfont(FONT)
plt.rcParams.update({
    "font.family": [font_manager.FontProperties(fname=FONT).get_name(), "DejaVu Sans"],
    "svg.fonttype": "path",
    "svg.hashsalt": "boosting-gradient-boosted-trees",
    "text.color": INK,
    "axes.edgecolor": GRID,
    "axes.labelcolor": MUTED,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
})


def plot_area(fig, width, height, left, top, w, h):
    return fig.add_axes([left / width, 1 - (top + h) / height, w / width, h / height])


def figure(width, height):
    return plt.figure(figsize=(width / 72, height / 72), facecolor=PAPER)


def save_svg(fig, name, lang, title, record=None):
    metadata = {"Title": title, "Date": None, "Creator": None}
    if record is not None:
        metadata["Description"] = record
    path = OUTPUT / f"{name}-{lang}.svg"
    fig.savefig(path, metadata=metadata)
    path.write_text(re.sub(r"[ 	]+$", "", path.read_text(), flags=re.M))
    plt.close(fig)


def mechanism(lang):
    zh = lang == "zh"
    title = "并行平均与串行修正" if zh else "Parallel averaging and sequential correction"
    fig = figure(460, 520)
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 460), ylim=(520, 0))
    ax.set_axis_off()

    def box(x, y, w, label, fill):
        ax.add_patch(FancyBboxPatch((x, y), w, 36, boxstyle="round,pad=0,rounding_size=8",
                                    linewidth=0, facecolor=fill))
        ax.text(x + w / 2, y + 18, label, fontsize=15, ha="center", va="center")

    def arrow(start, end, bend=0):
        ax.annotate("", xy=end, xytext=start,
                    arrowprops={"arrowstyle": "-|>", "color": MUTED, "lw": 1.4,
                                "connectionstyle": f"arc3,rad={bend}", "shrinkA": 0, "shrinkB": 0})

    ax.text(22, 33, "Bagging", fontsize=20, color=AMBER)
    ax.text(438, 33, "并行训练" if zh else "Independent fits", ha="right", fontsize=14, color=MUTED)
    box(103, 48, 254, "重采样原始目标 yᵢ" if zh else "Resample original targets yᵢ", "#f5e1d4")
    box(44, 115, 148, "树 T₁" if zh else "Tree T₁", "white")
    box(268, 115, 148, "树 T₂" if zh else "Tree T₂", "white")
    box(103, 182, 254, "平均 (T₁ + T₂) / 2" if zh else "Average (T₁ + T₂) / 2", "#f5e1d4")
    for start, end in [((201, 84), (118, 113)), ((259, 84), (342, 113)),
                       ((118, 151), (201, 180)), ((342, 151), (259, 180))]:
        arrow(start, end)
    ax.plot([22, 438], [242, 242], color=GRID, lw=1.3)

    ax.text(22, 278, "梯度提升" if zh else "Gradient boosting", fontsize=20, color=BLUE)
    ax.text(438, 278, "按轮训练" if zh else "Sequential fits", ha="right", fontsize=14, color=MUTED)
    box(103, 295, 254, "初始分数 F₀" if zh else "Initial score F₀", "#d9eef0")
    box(41, 367, 177, "拟合 rᵢ₁ → h₁" if zh else "Fit rᵢ₁ → h₁", "white")
    box(242, 367, 177, "更新分数 F₁" if zh else "Update score F₁", "#d9eef0")
    box(41, 439, 177, "拟合 rᵢ₂ → h₂" if zh else "Fit rᵢ₂ → h₂", "white")
    box(242, 439, 177, "F₂ = F₀ + ν(h₁ + h₂)", "#d9eef0")
    arrow((174, 331), (130, 365))
    arrow((218, 385), (240, 385))
    arrow((330, 404), (130, 437), bend=-.08)
    arrow((218, 457), (240, 457))
    ax.text(230, 501, "rᵢₘ 为当前模型的伪残差" if zh else "rᵢₘ is the current pseudo-residual",
            ha="center", fontsize=15, color=MUTED)
    save_svg(fig, "parallel-vs-sequential", lang, title)


def plot_grid(ax):
    ax.set_facecolor("white")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, linewidth=.8)
    ax.tick_params(length=3, labelsize=13)


def stagewise(lang, lesson):
    zh = lang == "zh"
    title = "同一曲线上的四次预测" if zh else "Four predictions on the same curve"
    fig = figure(460, 500)
    fig.text(22 / 460, 1 - 32 / 500, title, fontsize=19)
    fig.text(22 / 460, 1 - 61 / 500, "目标曲线" if zh else "True curve", color=MUTED, fontsize=14)
    fig.text(157 / 460, 1 - 61 / 500, "树桩之和" if zh else "Stump ensemble", color=BLUE, fontsize=14)
    fig.text(331 / 460, 1 - 61 / 500, "阴影为误差" if zh else "Shaded error", color=MUTED, fontsize=14)
    grid, truth, stages = [lesson[key] for key in ("grid", "truth", "stages")]
    record = []
    for position, m in enumerate((0, 1, 5, 20)):
        left, top = 48 + (position % 2) * 205, 104 + (position // 2) * 186
        error = np.sqrt(np.mean((truth - stages[m]) ** 2))
        record.append(f"{m} {error:.4f}")
        ax = plot_area(fig, 460, 500, left, top, 177, 137)
        plot_grid(ax)
        boundaries = np.r_[grid[0, 0], (grid[:-1, 0] + grid[1:, 0]) / 2, grid[-1, 0]]
        xs = np.repeat(boundaries, 2)[1:-1]
        steps = np.repeat(stages[m], 2)
        ax.fill_between(xs, np.interp(xs, grid[:, 0], truth), steps, fc="#abd5d9", alpha=.56)
        ax.plot(grid[:, 0], truth, color=MUTED, lw=1.4, ls=DASH)
        ax.plot(xs, steps, color=BLUE, lw=2)
        ax.set(xlim=(-1, 1), ylim=(-1.95, 1.95))
        ax.set_xticks([-1, 0, 1])
        ax.set_yticks([-1, 0, 1], labels=["−1", "0", "1"] if position % 2 == 0 else ["", "", ""])
        heading = f"第 {m} 轮" if zh else f"Round {m}"
        ax.set_title(f"{heading} · RMS {error:.4f}", fontsize=14, loc="left", pad=7)
    fig.text(.52, 1 - 478 / 500, "输入 x" if zh else "Input x",
             ha="center", color=MUTED, fontsize=14)
    save_svg(fig, "stagewise-fit", lang, title, " · ".join(record))


def draw_validation(ax, lesson, rate, zh, compact=False):
    train, val = lesson["curves"][rate, 3]
    best = val.argmin()
    rounds = np.arange(1, len(train))
    plot_grid(ax)
    ax.set_xscale("log")
    ax.minorticks_off()
    ax.plot(rounds, train[1:], color=BLUE, lw=2)
    ax.plot(rounds, val[1:], color=AMBER, lw=2, ls=DASH)
    ax.scatter([best], [val[best]], s=43, fc=AMBER, ec="white", lw=1, zorder=4)
    ax.set(xlim=(1, 300), ylim=(0, 2.25))
    ax.set_xticks([1, 5, 27, 100, 300], labels=["1", "5", "27", "100", "300"])
    ax.set_yticks([0, .5, 1, 1.5, 2])
    annotation = f"第 {best} 轮" if zh else f"Round {best}"
    ax.annotate(f"{annotation} · {val[best]:.4f}", (best, val[best]),
                xytext=(best * 2.4, .57),
                ha="center", va="center",
                fontsize=14 if compact else 12.5, color=AMBER,
                arrowprops={"arrowstyle": "-", "color": AMBER, "lw": .8})
    return f"{rate:.1f} {best} {val[best]:.4f} {val[-1]:.4f}"


def validation(lang, lesson):
    zh = lang == "zh"
    title = "随轮次变化的实测误差" if zh else "Measured error by round"
    fig = figure(460, 500)
    fig.text(22 / 460, 1 - 32 / 500, title, fontsize=19)
    fig.text(22 / 460, 1 - 60 / 500, "训练 MSE（实线）" if zh else "Train MSE (solid)", color=BLUE, fontsize=14)
    fig.text(220 / 460, 1 - 60 / 500, "验证 MSE（虚线）" if zh else "Validation MSE (dashed)", color=AMBER, fontsize=14)
    record = []
    for rate, top in ((.5, 105), (.1, 295)):
        ax = plot_area(fig, 460, 500, 55, top, 370, 141)
        ax.set_title(f"学习率 ν = {rate}" if zh else f"Learning rate ν = {rate}", fontsize=15, loc="left", pad=7)
        record.append(draw_validation(ax, lesson, rate, zh))
    fig.text(.52, 1 - 486 / 500, "轮数（对数刻度）" if zh else "Round (log scale)",
             ha="center", color=MUTED, fontsize=14)
    save_svg(fig, "validation-curves", lang, title, " · ".join(record))


def social(lang, lesson):
    zh = lang == "zh"
    fig = plt.figure(figsize=(12, 6.3), facecolor="#0c1b2a")

    def label(x, y, value, size, color):
        return fig.text(x / 1200, 1 - y / 630, value, fontsize=size * .72, color=color, va="center")

    label(56, 91, "人工智能基础" if zh else "AI Foundations", 25, "#5ce1cf")
    fig.add_artist(Rectangle((56 / 1200, 1 - 120 / 630), 54 / 1200, 6 / 630, fc="#5ce1cf", lw=0))
    lines = ["Boosting", "与梯度提升树"] if zh else ["Boosting and", "Gradient", "Boosted Trees"]
    titles = [label(54, (238 if zh else 205) + index * 102, line, 77 if zh else 75, "#f5f8fc")
              for index, line in enumerate(lines)]
    fig.add_artist(plt.Line2D([56 / 1200, 1144 / 1200], [1 - 550 / 630] * 2, color="#38536b", lw=.8))
    label(56, 586, "决策树与集成学习" if zh else "Decision Trees and Ensemble Learning", 23, "#c3d1de")
    fig.add_artist(FancyBboxPatch((630 / 1200, 1 - 508 / 630), 514 / 1200, 438 / 630,
                                  transform=fig.transFigure, boxstyle="round,pad=0,rounding_size=.015",
                                  mutation_aspect=1200 / 630, fc=PAPER, lw=0, zorder=-1))
    label(660, 112, "迭代与验证误差" if zh else "Validation error by round", 26, INK)
    label(660, 149, "训练 MSE" if zh else "Train MSE", 20, BLUE)
    label(842, 149, "验证 MSE" if zh else "Validation MSE", 20, AMBER)
    ax = plot_area(fig, 1200, 630, 707, 174, 392, 263)
    draw_validation(ax, lesson, .1, zh, compact=True)
    label(818, 483, "轮数（对数刻度）" if zh else "Round (log scale)", 20, MUTED)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    assert all(title.get_window_extent(renderer).x1 < fig.bbox.width * (605 / 1200) for title in titles)
    fig.savefig(OUTPUT / f"social-{lang}.png", dpi=100, metadata={"Software": None})
    plt.close(fig)


if __name__ == "__main__":
    source = re.search(r"^~~~python\n(.*?)^~~~$", ARTICLE.read_text(), re.M | re.S).group(1)
    lesson = {}
    with contextlib.redirect_stdout(io.StringIO()) as results:
        exec(source, lesson)
    print(results.getvalue(), end="")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for lang in ("en", "zh"):
        mechanism(lang)
        stagewise(lang, lesson)
        validation(lang, lesson)
        social(lang, lesson)
