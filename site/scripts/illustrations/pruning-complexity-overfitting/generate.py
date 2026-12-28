"""Render the pruning lesson's figures and share cards.

The script runs the Python block in the English article, so every plotted error
and penalty comes from the published code. Requires NumPy and Matplotlib.

  python scripts/illustrations/pruning-complexity-overfitting/generate.py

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
ARTICLE = SITE / "src/content/ai/pruning-complexity-and-overfitting.md"
OUTPUT = SITE / "public/images/ai/pruning-complexity-overfitting"
FONT = SITE / "scripts/fonts/NotoSansSC-Regular.ttf"
INK, MUTED, RULE, PAPER = "#18283c", "#4a6076", "#c3d8dc", "#f1f6f9"
TRAIN, TEST, CHOICE = "#006d86", "#a5441a", "#6a3d9a"
LEAF_BG, WEAK_BG, BAND = "#d5ebf0", "#f8dccd", "#e6def0"

warnings.filterwarnings("error", message="Glyph .* missing")
font_manager.fontManager.addfont(FONT)
plt.rcParams.update({
    "font.family": [font_manager.FontProperties(fname=FONT).get_name(), "DejaVu Sans"],
    "svg.fonttype": "path", "svg.hashsalt": "pruning-complexity-overfitting",
    "text.color": INK, "axes.labelcolor": MUTED, "axes.edgecolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.unicode_minus": False,
    "axes.spines.top": False, "axes.spines.right": False,
})

lesson = {}
source = re.search(r"^~~~python\n(.*?)^~~~$", ARTICLE.read_text(), re.M | re.S).group(1)
source, _, _ = source.partition("\nrepeats = ")
with contextlib.redirect_stdout(io.StringIO()):
    exec(source, lesson)
curve = lesson["curve"]
grid, cv, se, best, simple = (curve[key] for key in ("grid", "cv", "se", "best", "simple"))
sizes = np.array([lesson["leaves"](curve["full"], a) for a in grid])
train, test = (np.array([
    lesson["mse"](curve[y], lesson["predict"](curve["full"], curve[X], a)) for a in grid
]) for X, y in (("X", "y"), ("X_test", "y_test")))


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


def error_curves(ax, zh, size, ticks):
    low = int(test.argmin())
    ax.set_facecolor("white")
    ax.set_xscale("log")
    ax.axvspan(.85, 4.4, color="#e4eef6", lw=0, zorder=0)
    ax.axvspan(12.5, 290, color="#faeae0", lw=0, zorder=0)
    ax.plot(sizes, train, color=TRAIN, lw=2.2, ls=(0, (6, 2)))
    ax.plot(sizes, test, color=TEST, lw=2.2)
    ax.scatter([sizes[low]], [test[low]], s=size * 4, c="white", ec=TEST, lw=2, zorder=5)
    ax.set(xlim=(.85, 290), ylim=(-.35, 14.6))
    ax.set_xticks(ticks, [str(tick) for tick in ticks], fontsize=size)
    ax.set_xticks([], minor=True)
    ax.set_yticks([0, 4, 8, 12], ["0", "4", "8", "12"], fontsize=size)
    ax.tick_params(length=3, pad=3)
    ax.set_xlabel("叶节点数（对数刻度）" if zh else "Leaves (log scale)", fontsize=size + 1, labelpad=3)
    return low


def complexity(lang):
    zh = lang == "zh"
    title = "误差随树的规模变化" if zh else "Error against tree size"
    fig = canvas(460, 420)
    label(fig, 20, 25, title, fontsize=16)
    stroke(fig, 50, 56, TRAIN, (0, (6, 2)))
    label(fig, 84, 56, "训练 MSE" if zh else "Training MSE", fontsize=12.5)
    stroke(fig, 210, 56, TEST)
    label(fig, 244, 56, "测试 MSE" if zh else "Test MSE", fontsize=12.5)
    ax = place(fig, 50, 76, 390, 270)
    low = error_curves(ax, zh, 12, [1, 2, 5, 10, 20, 50, 100, 240])
    for x, text in [(1.93, "欠拟合" if zh else "Underfitting"), (60, "过拟合" if zh else "Overfitting")]:
        ax.text(x, 13.7, text, fontsize=13, ha="center", va="center", color=INK)
    note = f"最低：{sizes[low]} 个叶节点\n测试 MSE {test[low]:.3f}" if zh else f"Lowest: {sizes[low]} leaves\ntest MSE {test[low]:.3f}"
    ax.annotate(note, (sizes[low], test[low] + .3), (14.5, 8.6), fontsize=12.5, va="center", linespacing=1.4,
                arrowprops={"arrowstyle": "-", "color": MUTED, "lw": 1.1, "shrinkA": 2, "shrinkB": 3})
    ax.text(225, test[0] + .95, f"{test[0]:.3f}", fontsize=12.5, ha="right", va="center", color=TEST)
    ax.text(225, .95, "0", fontsize=12.5, ha="right", va="center", color=TRAIN)
    label(fig, 50, 404, "同一棵满树的剪枝路径，种子 42" if zh else "Pruning path of one full tree, seed 42", fontsize=12, color=MUTED)
    save(fig, "complexity-curve", lang, title, f"{sizes[low]} · {test[low]:.3f} · {test[0]:.3f}")


def small_tree():
    return lesson["grow"](lesson["temps"], lesson["loss"], min_leaf=2)


def weakest(lang):
    zh = lang == "zh"
    title = "最弱环节剪枝的前两步" if zh else "The first two weakest-link collapses"
    fig = canvas(460, 574)
    label(fig, 20, 25, title, fontsize=16)
    root = small_tree()
    left, right = root["children"]
    inner = left["children"][1]
    names = {id(root): 1, id(left): 2, id(inner): 3, id(right): 4}
    # Horizontal centers and levels of the internal nodes and leaves.
    spots = {id(root): (215, 0), id(left): (118, 1), id(right): (268, 1), id(inner): (168, 2)}
    for node, spot in [(left["children"][0], (68, 2)), (right["children"][0], (240, 2)), (right["children"][1], (296, 2)),
                       (inner["children"][0], (140, 3)), (inner["children"][1], (196, 3))]:
        spots[id(node)] = spot
    alphas, record = [0.0], []
    for step in range(3):
        top, height = (48, 190) if step == 0 else (248 + (step - 1) * 160, 150)
        error, count = lesson["collect_links"](root, links := [])
        values = {id(node): g for g, node in links}
        low, target = min(links, key=lambda item: item[0])
        alphas.append(low)
        w, h = 460, 574
        fig.add_artist(FancyBboxPatch((12 / w, 1 - (top + height) / h), 436 / w, height / h, transform=fig.transFigure,
                                      boxstyle="round,pad=0,rounding_size=.012", fc="white", ec=RULE, lw=1, zorder=-1))
        label(fig, 26, top + 25, rf"$\mathregular{{T_{step}}}$", fontsize=19)
        label(fig, 26, top + 55, f"{count} 个叶节点" if zh else f"{count} leaves", fontsize=12.5)
        label(fig, 26, top + 76, f"R(T) = {error:.1f}", fontsize=12.5)
        label(fig, 26, top + 107, "最优区间" if zh else "Optimal for", fontsize=12, color=MUTED)
        label(fig, 26, top + 127, f"{alphas[step]:.2g} ≤ α < {low:.1f}", fontsize=12.5)
        ax = place(fig, 120, top + 5, 324, height - 10)
        ax.set(xlim=(0, 324), ylim=(height - 10, 0))
        ax.axis("off")

        def paint(node):
            x, level = spots[id(node)]
            y = 19 + level * 47
            standing = id(node) in values
            if standing:
                for child in node["children"]:
                    cx, clevel = spots[id(child)]
                    ax.plot([x, cx], [y, 19 + clevel * 47], color=MUTED, lw=1.2, zorder=0)
                    paint(child)
            weak = node is target
            width = 76 if standing else 46
            ax.add_patch(FancyBboxPatch((x - width / 2, y - 15), width, 30, boxstyle="round,pad=0,rounding_size=6",
                                        fc=WEAK_BG if weak else "white" if standing else LEAF_BG,
                                        ec=TEST if weak else INK if standing else TRAIN, lw=2 if weak else 1.1))
            text = rf"$\mathregular{{t_{names[id(node)]}}}$: {values[id(node)]:.2f}".rstrip("0").rstrip(".") if standing else f"{node['mean']:g}"
            ax.text(x, y, text, fontsize=12.5, ha="center", va="center", color=TEST if weak else INK)

        paint(root)
        record.append(f"t{names[id(target)]} {low:.1f}")
        target["collapse"] = low
    save(fig, "weakest-link", lang, title, " · ".join(record))


def one_se(lang):
    zh = lang == "zh"
    title = "用十折交叉验证选择 α" if zh else "Choosing α with ten-fold cross-validation"
    fig = canvas(460, 450)
    label(fig, 20, 25, title, fontsize=16)
    stroke(fig, 50, 54, TRAIN)
    label(fig, 84, 54, "CV MSE ± 1 SE", fontsize=12.5)
    stroke(fig, 210, 54, TEST, (0, (4, 2)))
    label(fig, 244, 54, "测试 MSE（未参与选择）" if zh else "Test MSE (not used)", fontsize=12.5)
    ax = place(fig, 50, 116, 390, 260)
    ax.set_facecolor("white")
    ax.set_xscale("log")
    limit = cv[best] + se[best]
    ax.axhspan(cv[best], limit, color=BAND, lw=0, zorder=0)
    shown = (sizes <= 45) & (sizes >= 4)
    ax.errorbar(grid[shown], cv[shown], se[shown], color=TRAIN, lw=1.8, marker="o", ms=3.5, elinewidth=.9, capsize=2, zorder=3)
    ax.plot(grid[shown], test[shown], color=TEST, ls=(0, (4, 2)), lw=1.8, zorder=2)
    for index, color, name, x in [(best, INK, "最小值" if zh else "Minimum", .083),
                                  (simple, CHOICE, "1-SE 规则" if zh else "1-SE rule", .57)]:
        ax.plot([grid[index]] * 2, [cv[index], 4.55], color=color, lw=1.1, ls=(0, (2, 2)), zorder=1)
        ax.scatter([grid[index]], [cv[index]], s=70, c="white", ec=color, lw=2.2, zorder=5)
        ax.text(x, 4.95, f"{name}\nα = {grid[index]:.4f}\nCV {cv[index]:.3f}", fontsize=12.5, ha="center", va="center",
                color=color, linespacing=1.35)
    ax.set(xlim=(.0175, 2.7), ylim=(2.2, 5.45))
    ax.set_xticks([.02, .05, .1, .2, .5, 1, 2], ["0.02", "0.05", "0.1", "0.2", "0.5", "1", "2"], fontsize=12)
    ax.set_xticks([], minor=True)
    ax.set_yticks([3, 4, 5], ["3", "4", "5"], fontsize=12)
    ax.set_xlabel("惩罚 α（对数刻度）" if zh else "Penalty α (log scale)", fontsize=13, labelpad=3)
    upper = ax.secondary_xaxis("top")
    marks = [int(np.flatnonzero(sizes == count)[0]) for count in (45, 18, 11, 9, 6, 5, 4)]
    upper.set_xticks(grid[marks], [str(sizes[index]) for index in marks], fontsize=12)
    upper.set_xticks([], minor=True)
    upper.spines["top"].set_visible(False)
    upper.tick_params(length=3, pad=2)
    label(fig, 245, 82, "全部训练数据上所选子树的叶节点数" if zh else "Leaves in the subtree of the full-data path", fontsize=12.5, ha="center", color=MUTED)
    w, h = 460, 450
    fig.add_artist(Rectangle((50 / w, 1 - 440 / h), 24 / w, 12 / h, fc=BAND, ec=CHOICE, lw=.6))
    label(fig, 84, 434, f"最小值到最小值加 1 SE，上限 {limit:.3f}" if zh else f"Minimum to minimum plus 1 SE, limit {limit:.3f}", fontsize=12)
    save(fig, "cv-one-se", lang, title, f"{cv[best]:.3f} · {grid[best]:.4f} · {cv[simple]:.3f} · {grid[simple]:.4f}")


def social(lang):
    zh = lang == "zh"
    fig = plt.figure(figsize=(12, 6.3), facecolor="#0c1b2a")
    text = lambda x, y, value, size, color: fig.text(x / 1200, 1 - y / 630, value, fontsize=size * .72, color=color, va="center")
    text(56, 91, "人工智能基础" if zh else "AI Foundations", 24, "#5ce1cf")
    fig.add_artist(Rectangle((56 / 1200, 1 - 120 / 630), 56 / 1200, 6 / 630, fc="#5ce1cf", lw=0))
    lines, size, step = (["剪枝、复杂度", "与过拟合"], 78, 108) if zh else (["Pruning,", "Complexity,", "and Overfitting"], 68, 88)
    for index, line in enumerate(lines):
        text(54, 238 + index * step, line, size, "#f5f8fc")
    fig.add_artist(plt.Line2D([56 / 1200, 1144 / 1200], [1 - 550 / 630] * 2, color="#38536b", lw=.8))
    text(56, 586, "决策树与集成学习" if zh else "Decision Trees and Ensemble Learning", 23, "#c3d1de")
    fig.add_artist(FancyBboxPatch((632 / 1200, 1 - 512 / 630), 512 / 1200, 442 / 630, transform=fig.transFigure,
                                  boxstyle="round,pad=0,rounding_size=.014", mutation_aspect=1200 / 630, fc=PAPER, lw=0, zorder=-1))
    ax = fig.add_axes([692 / 1200, 1 - 442 / 630, 426 / 1200, 344 / 630])
    error_curves(ax, zh, 15, [1, 5, 20, 100])
    ax.text(48, 7.1, "测试误差" if zh else "Test error", fontsize=17, ha="center", va="center", color=TEST)
    ax.text(3.6, .85, "训练误差" if zh else "Training error", fontsize=17, ha="center", va="center", color=TRAIN)
    fig.savefig(OUTPUT / f"social-{lang}.png", dpi=100, facecolor=fig.get_facecolor(), metadata={"Software": None})
    plt.close(fig)


for lang in ("en", "zh"):
    for draw in (complexity, weakest, one_se, social):
        draw(lang)
        print(draw.__name__, lang)
