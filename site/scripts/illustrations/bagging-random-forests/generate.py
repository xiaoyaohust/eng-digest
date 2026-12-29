"""Render the bagging lesson's figures and share cards.

The script runs the Python block in the English article, so every measured value
comes from the published code. Requires NumPy and Matplotlib.

  python scripts/illustrations/bagging-random-forests/generate.py

Text is drawn as outlines from the bundled Noto Sans SC font, with DejaVu Sans
for math symbols. A missing glyph stops the run.
"""
import contextlib
import io
from pathlib import Path
import re
import warnings

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch, Rectangle
import numpy as np

SITE = Path(__file__).resolve().parents[3]
ARTICLE = SITE / "src/content/ai/bagging-and-random-forests.md"
OUTPUT = SITE / "public/images/ai/bagging-random-forests"
FONT = SITE / "scripts/fonts/NotoSansSC-Regular.ttf"
INK, MUTED, RULE, PAPER = "#18283c", "#4a6076", "#c3d8dc", "#f1f6f9"
BAG, FOREST, SINGLE = "#a5441a", "#006d86", "#6a3d9a"
BAG_BG, FOREST_BG = "#f8dccd", "#d5ebf0"
DASH = (0, (4, 2))

warnings.filterwarnings("error", message="Glyph .* missing")
font_manager.fontManager.addfont(FONT)
plt.rcParams.update({
    "font.family": [font_manager.FontProperties(fname=FONT).get_name(), "DejaVu Sans"],
    "svg.fonttype": "path", "svg.hashsalt": "bagging-random-forests",
    "text.color": INK, "axes.labelcolor": MUTED, "axes.edgecolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.unicode_minus": False,
    "axes.spines.top": False, "axes.spines.right": False,
})

lesson = {}
source = re.search(r"^~~~python\n(.*?)^~~~$", ARTICLE.read_text(), re.M | re.S).group(1)
with contextlib.redirect_stdout(io.StringIO()):
    exec(source, lesson)


def canvas(width, height):
    return plt.figure(figsize=(width / 72, height / 72), facecolor=PAPER)


def place(fig, left, top, width, height):
    """Add axes at pixel coordinates measured from the top left."""
    w, h = fig.get_size_inches() * 72
    return fig.add_axes([left / w, 1 - (top + height) / h, width / w, height / h])


def label(fig, x, y, text, **style):
    w, h = fig.get_size_inches() * 72
    return fig.text(x / w, 1 - y / h, text, **{"va": "center", **style})


def stroke(fig, x, y, color, dash="-", length=26):
    w, h = fig.get_size_inches() * 72
    fig.add_artist(plt.Line2D([x / w, (x + length) / w], [1 - y / h] * 2, color=color, ls=dash, lw=2))


def save(fig, name, lang, title, description):
    path = OUTPUT / f"{name}-{lang}.svg"
    fig.savefig(path, facecolor=fig.get_facecolor(), metadata={
        "Date": None, "Title": title, "Description": description})
    path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")
    plt.close(fig)


def variance(rho, trees):
    return rho + (1 - rho) / trees


def four_digits(value):
    return f"{value + 1e-9:.4f}"  # Rounds 0.25375 up, as the article's table does.


def log_axis(ax, ticks, size):
    ax.set_facecolor("white")
    ax.set_xscale("log")
    ax.set_xticks(ticks, [str(tick) for tick in ticks], fontsize=size)
    ax.set_xticks([], minor=True)
    ax.tick_params(length=3, pad=3)


def floor_curves(ax, zh, size):
    trees = np.geomspace(1, 200, 300)
    for rho, color, tint in ((.7, BAG, BAG_BG), (.25, FOREST, FOREST_BG)):
        ax.plot(trees, variance(rho, trees), color=color, lw=2.4, zorder=3)
        ax.axhline(rho, color=color, lw=1.5, ls=DASH, zorder=2)
        ax.fill_between(trees, rho, variance(rho, trees), color=tint, lw=0, zorder=1)
    log_axis(ax, [1, 2, 5, 10, 20, 50, 200], size)
    ax.set(xlim=(.93, 215), ylim=(0, 1.06))
    ax.set_yticks([0, .25, .5, .7, 1], ["0", "0.25", "0.5", "0.7", "1"], fontsize=size)
    ax.set_xlabel("树的数量 B（对数刻度）" if zh else "Number of trees B (log scale)", fontsize=size + 1, labelpad=3)


def variance_floor(lang):
    zh = lang == "zh"
    title = "相关性决定方差下限" if zh else "Correlation sets the variance floor"
    fig = canvas(460, 400)
    label(fig, 20, 25, title, fontsize=16)
    stroke(fig, 50, 54, INK)
    label(fig, 84, 54, "集成方差" if zh else "Ensemble variance", fontsize=12.5)
    stroke(fig, 250, 54, INK, DASH)
    label(fig, 284, 54, "下限 ρσ²" if zh else "Floor ρσ²", fontsize=12.5)
    ax = place(fig, 50, 74, 390, 256)
    floor_curves(ax, zh, 12)
    for rho, color, y in ((.7, BAG, .8), (.25, FOREST, .37)):
        ax.text(200, y, f"ρ = {rho}", fontsize=14, ha="right", va="center", color=color)
        ax.text(200, rho - .055, f"B = 200: {four_digits(variance(rho, 200))}", fontsize=12.5, ha="right", va="center", color=color)
    label(fig, 50, 385, "公式计算值，单棵树的方差 σ² = 1" if zh else "Formula values, single-tree variance σ² = 1", fontsize=12, color=MUTED)
    save(fig, "variance-floor", lang, title, " · ".join(four_digits(variance(r, 200)) for r in (.7, .25)))


def comparison(lang):
    zh = lang == "zh"
    title = "Bagging 与随机森林的流程" if zh else "How bagging and random forests grow trees"
    fig = canvas(460, 632)
    label(fig, 20, 25, title, fontsize=16)
    ax = place(fig, 0, 0, 460, 632)
    ax.set(xlim=(0, 460), ylim=(632, 0))
    ax.axis("off")

    def chip(x, y, text, face, edge, dash="-", size=22):
        ax.add_patch(FancyBboxPatch((x - size / 2, y - size / 2), size, size, boxstyle="round,pad=0,rounding_size=4",
                                    fc=face, ec=edge, lw=1.2, ls=dash))
        ax.text(x, y, text, fontsize=12.5, ha="center", va="center", color=INK)

    def panel(top, height):
        ax.add_patch(FancyBboxPatch((12, top), 436, height, boxstyle="round,pad=0,rounding_size=7",
                                    fc="white", ec=RULE, lw=1, zorder=0))

    # Bootstrap samples, taken from trees 1, 3, and 4 of the hand example.
    ax.text(20, 62, "训练集" if zh else "Training set", fontsize=12.5, va="center")
    for i in range(6):
        chip(163 + i * 27, 62, str(i + 1), "white", MUTED)
    panel(86, 150)
    ax.text(163 - 11, 104, "有放回抽取 6 次" if zh else "6 draws with replacement", fontsize=12, va="center", color=MUTED)
    ax.text(342, 104, "袋外（OOB）" if zh else "Out-of-bag", fontsize=12, va="center", color=MUTED)
    record = []
    for row, tree in enumerate((0, 2, 3)):
        y = 131 + row * 30
        ax.text(24, y, f"样本 D{'₁₂₃'[row]}" if zh else f"Sample D{'₁₂₃'[row]}", fontsize=12.5, va="center")
        drawn = lesson["draws"][tree] + 1
        for i, pack in enumerate(drawn):
            chip(163 + i * 27, y, str(pack), FOREST_BG, FOREST)
        missing = [pack for pack in range(1, 7) if pack not in drawn]
        for i, pack in enumerate(missing):
            chip(353 + i * 27, y, str(pack), "white", BAG, DASH)
        record.append("".join(map(str, drawn)) + "/" + "".join(map(str, missing)))
    ax.text(24, 221, "n 较大时：63.2% 的不同样本在袋内，36.8% 在袋外" if zh else "Large n: 63.2% of distinct samples in-bag, 36.8% OOB",
            fontsize=12, va="center")

    def node(x, y, pool, chosen, color):
        side, gap = 14, 16
        ax.add_patch(FancyBboxPatch((x - 57, y - 14), 114, 28, boxstyle="round,pad=0,rounding_size=6", fc=PAPER, ec=MUTED, lw=1, zorder=2))
        for f in range(1, 7):
            left = x - 47 + (f - 1) * gap - .5
            ax.add_patch(Rectangle((left, y - side / 2), side, side, fc=color if f in pool else "white",
                                   ec=INK if f == chosen else color if f in pool else RULE, lw=2.6 if f == chosen else .8,
                                   zorder=4 if f == chosen else 3))

    def method(top, name, note, nodes, color, tint):
        panel(top, 158)
        ax.text(24, top + 20, name, fontsize=14, va="center", color=color)
        ax.text(436, top + 20, note, fontsize=12, va="center", ha="right")
        root, left, right = (230, top + 54), (130, top + 104), (330, top + 104)
        for child in (left, right):
            ax.plot([root[0], child[0]], [root[1], child[1]], color=MUTED, lw=1.2, zorder=1)
            for dx in (-28, 28):
                ax.plot([child[0], child[0] + dx], [child[1], child[1] + 34], color=MUTED, lw=1.2, zorder=1)
                ax.add_patch(FancyBboxPatch((child[0] + dx - 13, child[1] + 30), 26, 14, boxstyle="round,pad=0,rounding_size=4",
                                            fc=tint, ec=color, lw=1, zorder=2))
        for spot, (pool, chosen) in zip((root, left, right), nodes):
            node(*spot, pool, chosen, color)

    every = range(1, 7)
    method(246, "Bagging", "每个节点搜索全部 p = 6 个特征" if zh else "Every node searches all p = 6 features",
           [(every, 1), (every, 3), (every, 1)], BAG, BAG_BG)
    method(414, "随机森林" if zh else "Random forest", "每个节点重新抽取 m = 2 个特征" if zh else "Every node draws a new m = 2",
           [((2, 5), 2), ((1, 4), 1), ((3, 6), 6)], FOREST, FOREST_BG)
    ax.text(230, 594, "对 B 棵树取平均（回归）或投票（分类）" if zh else "Combine B trees: average, or vote for classes",
            fontsize=13, ha="center", va="center")
    ax.text(230, 616, "方格为特征 1 至 6：实心为候选，粗框为选中" if zh else "Squares: features 1–6. Filled: candidate. Outlined: chosen.",
            fontsize=11.5, ha="center", va="center", color=MUTED)
    save(fig, "bagging-vs-forest", lang, title, " · ".join(record))


def measured(lang):
    zh = lang == "zh"
    title = "20 个合成训练集上的实测结果" if zh else "Measured on 20 synthetic training sets"
    fig = canvas(460, 640)
    label(fig, 20, 25, title, fontsize=16)
    for x, color, dash, name in ((50, INK, "-", "测试 MSE" if zh else "Test MSE"), (200, INK, DASH, "OOB MSE")):
        stroke(fig, x, 54, color, dash)
        label(fig, x + 34, 54, name, fontsize=12.5)
    ax = place(fig, 50, 76, 390, 276)
    trees = np.arange(1, lesson["TREES"] + 1)
    single = np.mean(lesson["single"])
    record = [f"{single:.2f}"]
    ax.axhline(single, color=SINGLE, lw=1.8, ls=(0, (1, 1.5)))
    ax.text(100, single + .5, f"单棵树 {single:.2f}" if zh else f"Single tree {single:.2f}", fontsize=12.5, ha="right", va="center", color=SINGLE)
    for m, color, y, name in ((18, BAG, 15.7, "Bagging, m = 18"), (6, FOREST, 14.1, "随机森林, m = 6" if zh else "Random forest, m = 6")):
        test, oob = (np.mean(lesson[key][m], axis=0) for key in ("tests", "oobs"))
        ax.plot(trees, test, color=color, lw=2.2)
        ax.plot(trees, oob, color=color, lw=1.8, ls=DASH)
        ax.text(100, y, name, fontsize=13, ha="right", va="center", color=color)
        ax.text(100, y - .68, (f"测试 {test[-1]:.2f}，OOB {oob[-1]:.2f}" if zh else f"test {test[-1]:.2f}, OOB {oob[-1]:.2f}"),
                fontsize=12, ha="right", va="center", color=color)
        record += [f"{test[-1]:.2f}", f"{oob[-1]:.2f}"]
    log_axis(ax, [1, 2, 5, 10, 20, 50, 100], 12)
    ax.set(xlim=(.95, 107), ylim=(10, 21))
    ax.set_yticks([10, 12, 14, 16, 18, 20], ["10", "12", "14", "16", "18", "20"], fontsize=12)
    ax.set_xlabel("树的数量 B（对数刻度）" if zh else "Number of trees B (log scale)", fontsize=13, labelpad=3)
    label(fig, 20, 412, "估计的树间相关性" if zh else "Estimated correlation between trees", fontsize=14)
    ax = place(fig, 50, 432, 390, 150)
    ax.set_facecolor("white")
    sizes = lesson["SIZES"]
    rho = [lesson["summary"][m][1] for m in sizes]
    ax.plot(range(len(sizes)), rho, color=MUTED, lw=1.6, zorder=2)
    for i, (m, value) in enumerate(zip(sizes, rho)):
        color = {6: FOREST, 18: BAG}.get(m, MUTED)
        ax.scatter([i], [value], s=64, color=color, zorder=3)
        ax.text(i, value + .018, f"{value:.3f}", fontsize=12.5, ha="center", va="center", color=color)
        record.append(f"{value:.3f}")
    ax.set(xlim=(-.4, len(sizes) - .6), ylim=(0, .15))
    ax.set_xticks(range(len(sizes)), [str(m) for m in sizes], fontsize=12)
    ax.set_yticks([0, .05, .1, .15], ["0", "0.05", "0.10", "0.15"], fontsize=12)
    ax.tick_params(length=3, pad=3)
    ax.set_xlabel("每个节点的候选特征数 m" if zh else "Candidate features per node, m", fontsize=13, labelpad=3)
    save(fig, "measured-errors", lang, title, " · ".join(record))


def social(lang):
    zh = lang == "zh"
    fig = plt.figure(figsize=(12, 6.3), facecolor="#0c1b2a")
    text = lambda x, y, value, size, color: fig.text(x / 1200, 1 - y / 630, value, fontsize=size * .72, color=color, va="center")
    text(56, 91, "人工智能基础" if zh else "AI Foundations", 24, "#5ce1cf")
    fig.add_artist(Rectangle((56 / 1200, 1 - 120 / 630), 56 / 1200, 6 / 630, fc="#5ce1cf", lw=0))
    lines, size, step = (["Bagging", "与随机森林"], 80, 112) if zh else (["Bagging and", "Random", "Forests"], 74, 94)
    for index, line in enumerate(lines):
        text(54, 238 + index * step, line, size, "#f5f8fc")
    fig.add_artist(plt.Line2D([56 / 1200, 1144 / 1200], [1 - 550 / 630] * 2, color="#38536b", lw=.8))
    text(56, 586, "决策树与集成学习" if zh else "Decision Trees and Ensemble Learning", 23, "#c3d1de")
    fig.add_artist(FancyBboxPatch((632 / 1200, 1 - 512 / 630), 512 / 1200, 442 / 630, transform=fig.transFigure,
                                  boxstyle="round,pad=0,rounding_size=.014", mutation_aspect=1200 / 630, fc=PAPER, lw=0, zorder=-1))
    ax = fig.add_axes([700 / 1200, 1 - 442 / 630, 418 / 1200, 344 / 630])
    floor_curves(ax, zh, 15)
    ax.text(195, .8, "相关性高" if zh else "High correlation", fontsize=17, ha="right", va="center", color=BAG)
    ax.text(195, .37, "相关性低" if zh else "Low correlation", fontsize=17, ha="right", va="center", color=FOREST)
    fig.savefig(OUTPUT / f"social-{lang}.png", dpi=100, facecolor=fig.get_facecolor(), metadata={"Software": None})
    plt.close(fig)


for lang in ("en", "zh"):
    for paint in (variance_floor, comparison, measured, social):
        paint(lang)
        print(paint.__name__, lang)
