"""Render the decision tree lesson's figures and share cards.

The script runs the Python block in the English article, so every plotted region,
gain, and accuracy comes from the published code. Requires NumPy and Matplotlib.

  python scripts/illustrations/decision-tree-partitions/generate.py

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
ARTICLE = SITE / "src/content/ai/how-decision-trees-partition-data.md"
OUTPUT = SITE / "public/images/ai/decision-tree-partitions"
FONT = SITE / "scripts/fonts/NotoSansSC-Regular.ttf"
INK, MUTED, RULE, PAPER = "#18283c", "#4a6076", "#c3d8dc", "#f1f6f9"
OK, FAULT, ALT = "#006d86", "#a5441a", "#6a3d9a"
OK_BG, FAULT_BG = "#d5ebf0", "#f8dccd"
TITLES = {"en": "How Decision Trees Partition Data", "zh": "决策树如何划分数据"}

warnings.filterwarnings("error", message="Glyph .* missing")
font_manager.fontManager.addfont(FONT)
plt.rcParams.update({
    # DejaVu Sans ships with Matplotlib and supplies math symbols such as ≤.
    "font.family": [font_manager.FontProperties(fname=FONT).get_name(), "DejaVu Sans"],
    "svg.fonttype": "path", "svg.hashsalt": "decision-tree-partitions",
    "text.color": INK, "axes.edgecolor": MUTED, "axes.labelcolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.linewidth": .8,
    "axes.unicode_minus": False, "axes.spines.top": False, "axes.spines.right": False,
})

lesson = {}
source = re.search(r"^~~~python\n(.*?)^~~~$", ARTICLE.read_text(), re.M | re.S).group(1)
with contextlib.redirect_stdout(io.StringIO()):
    exec(source, lesson)


def canvas(width, height, color=PAPER):
    return plt.figure(figsize=(width / 72, height / 72), facecolor=color)


def place(fig, left, top, width, height):
    """Add axes at pixel coordinates measured from the top left."""
    w, h = fig.get_size_inches() * 72
    return fig.add_axes([left / w, 1 - (top + height) / h, width / w, height / h])


def label(fig, x, y, text, **style):
    w, h = fig.get_size_inches() * 72
    return fig.text(x / w, 1 - y / h, text, **{"va": "center", **style})


def save(fig, name, lang, title, description):
    path = OUTPUT / f"{name}-{lang}.svg"
    fig.savefig(path, facecolor=fig.get_facecolor(), metadata={
        "Date": None, "Title": title, "Description": description})
    path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")
    plt.close(fig)


def regions(tree, x0, x1, y0, y1):
    """List each leaf rectangle with its positive share."""
    if not isinstance(tree, tuple):
        return [(x0, x1, y0, y1, tree)]
    j, t, left, right = tree
    if j == 0:
        return regions(left, x0, t, y0, y1) + regions(right, t, x1, y0, y1)
    return regions(left, x0, x1, y0, t) + regions(right, x0, x1, t, y1)


def shade(ax, tree, bounds, edge=INK, width=1):
    for x0, x1, y0, y1, share in regions(tree, *bounds):
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, lw=width, ec=edge,
                               fc=FAULT_BG if share >= .5 else OK_BG, zorder=1))
    ax.set(xlim=bounds[:2], ylim=bounds[2:])


def pack_plot(ax, zh, size=11):
    X, y = lesson["X"], lesson["y"]
    dots = {"s": 36 * (size / 11) ** 2, "ec": "white", "lw": .7, "zorder": 3}
    tree = lesson["grow"](X, y, lesson["gini"], 2)
    shade(ax, tree, (0, 46, .2, 2), width=1.4)
    ax.scatter(*X[y == 0].T, c=OK, **dots)
    ax.scatter(*X[y == 1].T, c=FAULT, marker="D", **dots)
    ax.set_xticks([0, 11, 40], ["0", "11", "40"], fontsize=size)
    ax.set_yticks([.2, 1.3, 2], ["0.2", "1.3", "2.0"], fontsize=size)
    ax.tick_params(length=3, pad=2)
    ax.set_xlabel("温度（°C）" if zh else "Temperature (°C)", fontsize=size + 1, labelpad=2)
    ax.set_ylabel("充电倍率（C）" if zh else "Charge rate (C)", fontsize=size + 1, labelpad=5)
    for x, height, text in [(29, 1.86, r"$\mathregular{R_1}$"), (3.1, 1.17, r"$\mathregular{R_2}$"), (20, .34, r"$\mathregular{R_3}$")]:
        ax.text(x, height, text, fontsize=size + 3, ha="center", va="center", zorder=4)


def partition(lang):
    zh = lang == "zh"
    title = "特征空间划分与决策树" if zh else "One partition, drawn as a map and as a tree"
    fig = canvas(520, 348)
    label(fig, 20, 25, title, fontsize=16)
    label(fig, 60, 56, "特征空间" if zh else "Feature space", fontsize=13, color=MUTED)
    label(fig, 292, 56, "决策树" if zh else "Decision tree", fontsize=13, color=MUTED)
    pack_plot(place(fig, 60, 72, 200, 204), zh)

    ax = place(fig, 280, 66, 230, 226)
    ax.set(xlim=(0, 230), ylim=(226, 0))
    ax.axis("off")
    yes, no = ("是", "否") if zh else ("Yes", "No")
    for x0, y0, x1, y1, text, dx, ha in [
        (140, 42, 80, 88, yes, -5, "right"), (140, 42, 193, 88, no, 5, "left"),
        (80, 122, 37, 168, yes, -5, "right"), (80, 122, 124, 168, no, 5, "left"),
    ]:
        ax.plot([x0, x1], [y0, y1], color=MUTED, lw=1.2, zorder=0)
        ax.text((x0 + x1) / 2 + dx, (y0 + y1) / 2 - 3, text, fontsize=11.5, color=MUTED, ha=ha, va="center")
    fault, good = ("故障", "正常") if zh else ("Fault", "Normal")
    nodes = [
        (140, 25, 128, 34, "倍率 ≤ 1.3" if zh else "Rate ≤ 1.3", None, "white", INK),
        (80, 105, 122, 34, "温度 ≤ 11" if zh else "Temp ≤ 11", None, "white", INK),
        (193, 113, 70, 50, rf"$\mathregular{{R_1}}$ {fault}", "3 / 3", FAULT_BG, FAULT),
        (37, 193, 70, 50, rf"$\mathregular{{R_2}}$ {fault}", "2 / 2", FAULT_BG, FAULT),
        (124, 193, 80, 50, rf"$\mathregular{{R_3}}$ {good}", "0 / 5", OK_BG, OK),
    ]
    for x, y, width, height, first, second, fill, color in nodes:
        ax.add_patch(FancyBboxPatch((x - width / 2, y - height / 2), width, height,
                                    boxstyle="round,pad=0,rounding_size=6", fc=fill, ec=color, lw=1.2))
        ax.text(x, y - (9 if second else 0), first, fontsize=12.5, ha="center", va="center", color=INK)
        if second:
            ax.text(x, y + 11, second, fontsize=12, ha="center", va="center", color=color)
    ax = place(fig, 0, 318, 520, 20)
    ax.set(xlim=(0, 520), ylim=(0, 20))
    ax.axis("off")
    ax.scatter([66], [10], s=36, c=FAULT, marker="D")
    ax.scatter([148 if zh else 158], [10], s=34, c=OK)
    ax.text(76, 10, fault, fontsize=12, va="center")
    ax.text(158 if zh else 168, 10, good, fontsize=12, va="center")
    ax.text(292, 10, "叶中数字：故障数 / 总数" if zh else "Leaf counts: faults / packs", fontsize=12, va="center", color=MUTED)
    save(fig, "partition-tree", lang, title, "R₁ 3/3 · R₂ 2/2 · R₃ 0/5")


def impurity(lang):
    zh = lang == "zh"
    title = "二分类不纯度曲线" if zh else "Impurity for two classes"
    gini, entropy, error = (lesson[name] for name in ("gini", "entropy", "error"))
    names = ("基尼", "熵 / 2", "误分率") if zh else ("Gini", "Entropy / 2", "Error")
    p = np.linspace(0, 1, 401)
    fig = canvas(460, 520)
    label(fig, 20, 25, title, fontsize=16)
    ax = place(fig, 50, 78, 388, 180)
    ax.set_facecolor("white")
    ax.grid(color="#dce8ec", lw=.8)
    curves = [(gini(p), OK, "-"), (entropy(p) / 2, ALT, (0, (2, 1.5))), (error(p), FAULT, (0, (6, 2.5)))]
    for (values, color, dash), name, x in zip(curves, names, (52, 172, 312)):
        ax.plot(p, values, color=color, ls=dash, lw=2)
        w, h = 460, 520
        fig.add_artist(plt.Line2D([x / w, (x + 28) / w], [1 - 57 / h] * 2, color=color, ls=dash, lw=2))
        label(fig, x + 36, 57, name, fontsize=12.5)
    ax.set(xlim=(0, 1), ylim=(0, .54), xticks=[0, .25, .5, .75, 1], yticks=[0, .25, .5])
    ax.set_xticklabels(["0", "0.25", "0.50", "0.75", "1"], fontsize=11.5)
    ax.set_yticklabels(["0", "0.25", "0.50"], fontsize=11.5)
    ax.set_xlabel("故障占比 p" if zh else "Fault share p", fontsize=12.5, labelpad=2)

    label(fig, 20, 318, "划分 p = 2/7 的节点，子节点为 p = 0 与 p = 1/2" if zh
          else "Splitting a node at p = 2/7 into p = 0 and p = 1/2", fontsize=13.5)
    share = 2 / 7
    for left, function, color, name in [(50, error, FAULT, names[2]), (260, gini, OK, names[0])]:
        parent, children = function(share), 4 / 7 * function(.5) + 3 / 7 * function(0)
        ax = place(fig, left, 366, 178, 108)
        ax.set_facecolor("white")
        ax.grid(color="#dce8ec", lw=.8)
        ax.plot(p, function(p), color=color, lw=2, zorder=2)
        ax.plot([0, .5], [0, function(.5)], color=INK, lw=1.3, ls=(0, (3, 2)), zorder=3)
        ax.scatter([0, .5], [0, function(.5)], s=34, c="white", ec=INK, lw=1.4, zorder=4, clip_on=False)
        gain = round(parent - children, 4)
        if gain:
            ax.annotate("", (share, children), (share, parent), zorder=5,
                        arrowprops={"arrowstyle": "<->", "color": INK, "lw": 1.3, "shrinkA": 0, "shrinkB": 0, "mutation_scale": 9})
        else:
            ax.scatter([share], [parent], s=34, c=INK, zorder=5)
        ax.set(xlim=(0, .6), ylim=(0, .56), xticks=[0, share, .5], yticks=[0, .5])
        ax.set_xticklabels(["0", "2/7", "1/2"], fontsize=11.5)
        ax.set_yticklabels(["0", "0.50"], fontsize=11.5)
        amount = f"{gain:.4f}" if gain else "0"
        label(fig, left, 350, f"{name}：增益 {amount}" if zh else f"{name}: gain {amount}", fontsize=13, color=color)
    label(fig, 50, 504, "虚线：子节点不纯度的加权平均" if zh else "Dashed line: weighted average of the children", fontsize=12, color=MUTED)
    save(fig, "impurity-curves", lang, title, "2/7 → 0, 1/2 · 0 · 0.1224")


def staircase(lang):
    zh = lang == "zh"
    title = "两种边界上的实测划分" if zh else "Measured partitions on two boundaries"
    fig = canvas(460, 590)
    label(fig, 20, 25, title, fontsize=16)
    grow, predict, leaves = (lesson[name] for name in ("grow", "predict", "leaves"))
    train, valid, rules = (lesson[name] for name in ("train", "valid", "rules"))
    shapes = {"disk": "圆盘" if zh else "Disk", "diagonal": "斜线" if zh else "Diagonal"}
    criteria = {"gini": "基尼" if zh else "Gini", "entropy": "熵" if zh else "entropy"}
    panels = [("disk", ("gini", "entropy"), 4), ("diagonal", ("gini",), 2),
              ("diagonal", ("entropy",), 2), ("diagonal", ("gini",), 6)]
    for index, (shape, names, depth) in enumerate(panels):
        left, top = 20 + index % 2 * 222, 94 + index // 2 * 258
        y = rules[shape](train)
        trees = [grow(train, y, lesson[name], depth) for name in names]
        assert all(tree == trees[0] for tree in trees)
        tree = trees[0]
        ax = place(fig, left, top, 198, 198)
        shade(ax, tree, (-1, 1, -1, 1), width=.8)
        ax.scatter(*train[y == 0].T, s=4, c=OK, lw=0, zorder=2)
        ax.scatter(*train[y == 1].T, s=4, c=FAULT, lw=0, zorder=2)
        if shape == "disk":
            angle = np.linspace(0, 2 * np.pi, 241)
            boundary = np.sqrt(.5) * np.array([np.cos(angle), np.sin(angle)])
        else:
            boundary = np.array([[-1, 1], [-1, 1]])
        ax.plot(*boundary, color=INK, ls=(0, (4, 2.5)), lw=1.6, zorder=3)
        ax.set(xticks=[], yticks=[])
        for side in ax.spines.values():
            side.set_visible(True)
        separator = "、" if zh else ", "
        used = criteria[names[0]] if len(names) == 1 else ("两种准则" if zh else "both criteria")
        depth_text = f"深度 {depth}" if zh else f"depth {depth}"
        label(fig, left, top - 31, separator.join([shapes[shape], used, depth_text]), fontsize=12)
        score = lesson["accuracy"](predict(tree, valid), rules[shape](valid))
        result = f"{leaves(tree)} 个叶节点，验证 {score:.4f}" if zh else f"{leaves(tree)} leaves, valid {score:.4f}"
        label(fig, left, top - 12, result, fontsize=12, color=MUTED)
    w, h = 460, 590
    fig.add_artist(plt.Line2D([20 / w, 48 / w], [1 - 572 / h] * 2, color=INK, ls=(0, (4, 2.5)), lw=1.6))
    label(fig, 56, 572, "真实边界" if zh else "True boundary", fontsize=12)
    label(fig, 242, 572, "实线：叶区域的边" if zh else "Solid lines: leaf edges", fontsize=12)
    save(fig, "measured-partitions", lang, title, "0.9145 · 0.8675 · 0.8275 · 0.9415")


def social(lang):
    zh = lang == "zh"
    fig = plt.figure(figsize=(12, 6.3), facecolor="#0c1b2a")
    text = lambda x, y, value, size, color: fig.text(x / 1200, 1 - y / 630, value, fontsize=size * .72, color=color, va="center")
    text(56, 91, "人工智能基础" if zh else "AI Foundations", 24, "#5ce1cf")
    fig.add_artist(Rectangle((56 / 1200, 1 - 120 / 630), 56 / 1200, 6 / 630, fc="#5ce1cf", lw=0))
    lines, size, step = (["决策树如何", "划分数据"], 78, 108) if zh else (["How Decision", "Trees Partition", "Data"], 68, 88)
    for index, line in enumerate(lines):
        text(54, 238 + index * step, line, size, "#f5f8fc")
    fig.add_artist(plt.Line2D([56 / 1200, 1144 / 1200], [1 - 550 / 630] * 2, color="#38536b", lw=.8))
    text(56, 586, "决策树与集成学习" if zh else "Decision Trees and Ensemble Learning", 23, "#c3d1de")
    fig.add_artist(FancyBboxPatch((632 / 1200, 1 - 512 / 630), 512 / 1200, 442 / 630, transform=fig.transFigure,
                                  boxstyle="round,pad=0,rounding_size=.014", mutation_aspect=1200 / 630, fc=PAPER, lw=0, zorder=-1))
    ax = fig.add_axes([716 / 1200, 1 - 436 / 630, 398 / 1200, 338 / 630])
    pack_plot(ax, zh, size=15)
    fig.savefig(OUTPUT / f"social-{lang}.png", dpi=100, facecolor=fig.get_facecolor(), metadata={"Software": None})
    plt.close(fig)


for lang in ("en", "zh"):
    for draw in (partition, impurity, staircase, social):
        draw(lang)
        print(draw.__name__, lang)
