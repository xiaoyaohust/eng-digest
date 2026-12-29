"""Render bilingual publication assets from the lesson's verified NumPy example."""

from itertools import combinations
from pathlib import Path
import re
import subprocess
import sys
import warnings

import matplotlib

matplotlib.use("Agg")
from matplotlib import font_manager, pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle


SITE = Path(__file__).resolve().parents[3]
ARTICLE = SITE / "src/content/ai/feature-importance-and-its-interpretive-limits.md"
OUTPUT = SITE / "public/images/ai/feature-importance-limits"
FONT = SITE / "scripts/fonts/NotoSansSC-Regular.ttf"
PAPER, WHITE, INK, MUTED = "#edf3f6", "#ffffff", "#192b3b", "#3d5363"
GRID, FIT, TEST, LIMIT = "#cddce3", "#594185", "#006a68", "#a44425"
PALE_FIT, PALE_TEST, PALE_LIMIT = "#eee8f7", "#e2f2ef", "#f9ebe1"

warnings.filterwarnings("error", message="Glyph .* missing")
font_manager.fontManager.addfont(FONT)
plt.rcParams.update({
    "font.family": [font_manager.FontProperties(fname=FONT).get_name(), "DejaVu Sans"],
    "svg.fonttype": "path",
    "svg.hashsalt": "feature-importance-limits",
})


def canvas(width, height, background=PAPER, dpi=72):
    fig = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi, facecolor=background)
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(height, 0))
    ax.set_axis_off()
    return fig, ax


def text(ax, x, y, value, size=15, color=INK, align="left"):
    return ax.text(x, y, value, color=color, fontsize=size, ha=align, va="center")


def box(ax, x, y, width, height, fill=WHITE, radius=9):
    ax.add_patch(FancyBboxPatch(
        (x, y), width, height, facecolor=fill, edgecolor="none",
        boxstyle=f"round,pad=0,rounding_size={radius}",
    ))


def line(ax, x, y, end_x, end_y, color=GRID, width=1.2, **options):
    ax.plot([x, end_x], [y, end_y], color=color, lw=width, solid_capstyle="round", **options)


def down(ax, x, y, end, color=GRID):
    ax.annotate("", xy=(x, end), xytext=(x, y),
                arrowprops={"arrowstyle": "-|>", "color": color, "lw": 1.3, "shrinkA": 0, "shrinkB": 0})


def check_labels(fig):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for ax in fig.axes:
        labels = [label for label in ax.texts if label.get_text()]
        boxes = [(label.get_text(), label.get_window_extent(renderer)) for label in labels]
        for name, area in boxes:
            assert area.x0 > 4 and area.y0 > 4, name
            assert area.x1 < fig.bbox.x1 - 4 and area.y1 < fig.bbox.y1 - 4, name
        for (first, a), (second, b) in combinations(boxes, 2):
            assert not a.overlaps(b), (first, second)


def save_svg(fig, stem, lang, title, description=None):
    check_labels(fig)
    path = OUTPUT / f"{stem}-{lang}.svg"
    fig.savefig(path, metadata={"Title": title, "Date": None, "Creator": None, "Description": description})
    path.write_text(re.sub(r"[ \t]+$", "", path.read_text(), flags=re.M))
    plt.close(fig)


def mechanisms(lang):
    zh = lang == "zh"
    title = "划分贡献与置换损失" if zh else "Split credit and permutation loss"
    fig, ax = canvas(460, 355)
    text(ax, 16, 27, title, 21)
    box(ax, 16, 54, 209, 285)
    box(ax, 235, 54, 209, 285)

    text(ax, 29, 79, "训练集 · MDI" if zh else "Training · MDI", 17, FIT)
    text(ax, 29, 112, "二值列" if zh else "Binary column", 14)
    text(ax, 29, 172, "连续噪声列" if zh else "Continuous noise", 14)
    for y, values in ((136, (66, 174)), (196, (40, 62, 84, 106, 128, 150, 172, 194))):
        line(ax, 30, y, 211, y, GRID)
        ax.scatter(values, [y] * len(values), s=33, color=FIT, zorder=4)
    line(ax, 120, 125, 120, 147, FIT, 1.8)
    for cut in (51, 73, 95, 117, 139, 161, 183):
        line(ax, cut, 185, cut, 207, FIT, 1.1)
    text(ax, 29, 229, "检索更多候选阈值" if zh else "More candidate cuts", 14, MUTED)
    down(ax, 120, 244, 263, FIT)
    box(ax, 27, 273, 187, 50, PALE_FIT)
    text(ax, 120, 288, "累加最佳划分的贡献" if zh else "Credit the chosen split", 13, FIT, "center")
    text(ax, 120, 308, "p(t) × ΔI(t)", 16, FIT, "center")

    text(ax, 248, 79, "留出集 · 置换" if zh else "Held out · Permutation", 16, TEST)
    text(ax, 248, 111, "打乱一列，再计算损失" if zh else "Shuffle one column, then score", 12.5)
    line(ax, 275, 231, 421, 231, MUTED)
    line(ax, 275, 231, 275, 133, MUTED)
    text(ax, 420, 245, "x₁", 12, MUTED, "right")
    text(ax, 268, 138, "x₂", 12, MUTED, "right")
    xs = (294, 325, 356, 387)
    ys = (216, 192, 166, 144)
    line(ax, 284, 225, 407, 135, GRID, 10, zorder=1)
    ax.scatter(xs, ys, s=32, color=TEST, zorder=3)
    ax.scatter(xs[::-1], ys, s=42, edgecolors=LIMIT, facecolors="none", linewidths=1.5, zorder=4)
    ax.scatter(254, 271, s=27, color=TEST, zorder=3)
    ax.scatter(254, 294, s=37, edgecolors=LIMIT, facecolors="none", linewidths=1.4, zorder=3)
    text(ax, 267, 271, "观测到的配对" if zh else "Observed pairs", 13, TEST)
    text(ax, 267, 294, "置换后的配对" if zh else "Pairs after shuffling", 13, LIMIT)
    text(ax, 248, 321, "比较置换前后的损失" if zh else "Compare the two losses", 13, TEST)
    save_svg(fig, "importance-mechanisms", lang, title)


def bar_panel(ax, y, title, rows, max_tick, color):
    box(ax, 16, y, 428, 34 + 33 * len(rows) + 46)
    text(ax, 29, y + 20, title, 16, color)
    scale = 242 / max_tick
    origin = 146
    end = y + 45 + 33 * len(rows)
    for tick in range(max_tick + 1):
        x = origin + scale * tick
        line(ax, x, y + 37, x, end, GRID)
        text(ax, x, end + 15, str(tick), 12, MUTED, "center")
    for i, (name, value, highlighted) in enumerate(rows):
        row_y = y + 55 + 33 * i
        width = scale * float(value)
        active = LIMIT if highlighted else color
        text(ax, 29, row_y, name, 13)
        ax.add_patch(Rectangle((origin, row_y - 5), width, 10, facecolor=active, edgecolor="none", zorder=3))
        label = text(ax, origin + width + 8, row_y, value, 13, active)
        # Mask the gridline behind the value.
        label.set_bbox({"facecolor": WHITE, "edgecolor": "none", "pad": 1.5})


def experiment(lang, result):
    zh = lang == "zh"
    title = "合成数据上的实测结果" if zh else "Measured on synthetic data"
    data = [row.split()[1:3] for row in result.splitlines()[2:]]
    names = (("二值信号", "代理 A", "代理 B", "连续噪声", "两列代理") if zh else
             ("Binary signal", "Proxy A", "Proxy B", "Continuous noise", "Proxy pair"))
    fig, ax = canvas(460, 545)
    text(ax, 16, 27, title, 21)
    bar_panel(ax, 53, "训练划分贡献 · 原始 MDI" if zh else "Training split credit · Raw MDI",
              [(name, mdi, i == 3) for i, (name, (mdi, _)) in enumerate(zip(names[:4], data[:4]))], 4, FIT)
    bar_panel(ax, 278, "留出集置换 · 平均 ΔMSE" if zh else "Held-out permutation · Mean ΔMSE",
              [(name, pi, i == 4) for i, (name, (_, pi)) in enumerate(zip(names, data))], 5, TEST)
    save_svg(fig, "numpy-results", lang, title, result.strip())


def boundaries(lang):
    zh = lang == "zh"
    title = "四种判断所需的证据" if zh else "Evidence for four kinds of claims"
    rows = (
        ("训练拟合 · MDI", "需要划分准则和训练样本", "误以为划分贡献可以代表样本外收益", FIT, PALE_FIT),
        ("留出集预测贡献 · PI / 去列重训", "需要验证人群、损失和评估方案", "误以为单列低分就可以删掉整组", TEST, PALE_TEST),
        ("单样本归因 · SHAP", "需要输出尺度、背景和依赖处理方式", "误以为预测变化可以代表干预效果", FIT, PALE_FIT),
        ("现实干预 · 因果效应", "需要明确干预，并用实验或设计识别效应", "误以为预测排名可直接支持决策", LIMIT, PALE_LIMIT),
    ) if zh else (
        ("Training fit · MDI", "Requires a split criterion and training rows.", "Pitfall · Assuming that split credit generalizes", FIT, PALE_FIT),
        ("Held-out contribution · PI / refit", "Requires a validation cohort, loss, and protocol.", "Pitfall · Dropping a group on a low single score", TEST, PALE_TEST),
        ("Single-row attribution · SHAP", "Requires an output scale, background, and dependence rule.", "Pitfall · Reading attribution as an intervention effect", FIT, PALE_FIT),
        ("Real-world intervention · Causal effect", "Requires a defined action and an identifying study design.", "Pitfall · Using a prediction rank to justify a decision", LIMIT, PALE_LIMIT),
    )
    fig, ax = canvas(460, 510)
    text(ax, 16, 27, title, 21)
    for i, (heading, requires, trap, color, pale) in enumerate(rows):
        y = 54 + 113 * i
        if i:
            down(ax, 230, y - 16, y - 3, MUTED)
        box(ax, 16, y, 428, 98, pale)
        text(ax, 31, y + 21, heading, 16, color)
        text(ax, 31, y + 52, requires, 13, INK)
        text(ax, 31, y + 76, trap, 13, MUTED)
    save_svg(fig, "interpretive-boundaries", lang, title)


def social(lang):
    zh = lang == "zh"
    fig, ax = canvas(1200, 630, background="#10232d", dpi=100)
    accent, light = "#7ee2cf", "#f4f8fb"
    text(ax, 54, 84, "人工智能基础" if zh else "AI Foundations", 22, accent)
    line(ax, 54, 116, 109, 116, accent, 4)

    title = ("特征重要性及其", "解释限制") if zh else ("Feature Importance", "and Its Interpretive", "Limits")
    labels = [text(ax, 52, (252 if zh else 218) + 83 * i, label, 47 if zh else 40, light)
              for i, label in enumerate(title)]
    line(ax, 54, 548, 1146, 548, "#57717e")
    text(ax, 54, 585, "决策树与集成学习" if zh else "Decision Trees and Ensemble Learning", 18, "#c0d2dc")

    box(ax, 664, 63, 482, 450, PAPER, radius=20)
    text(ax, 905, 111, "从模型到干预" if zh else "From model to intervention", 21, INK, "center")
    rows = (("训练拟合", "留出集预测贡献", "单样本归因", "现实干预") if zh else
            ("Training fit", "Held-out contribution", "Single-row attribution", "Real-world intervention"))
    for i, (category, color, pale) in enumerate(zip(rows, (FIT, TEST, FIT, LIMIT),
                                                     (PALE_FIT, PALE_TEST, PALE_FIT, PALE_LIMIT))):
        y = 151 + 89 * i
        if i:
            down(ax, 905, y - 24, y - 6, MUTED)
        box(ax, 699, y, 412, 60, pale)
        text(ax, 905, y + 30, category, 20, color, "center")

    check_labels(fig)
    renderer = fig.canvas.get_renderer()
    assert max(label.get_window_extent(renderer).x1 for label in labels) < 645
    fig.savefig(OUTPUT / f"social-{lang}.png", dpi=100, metadata={"Software": None})
    plt.close(fig)


def main():
    code = re.search(r"^~~~python\n(.*?)^~~~$", ARTICLE.read_text(), re.M | re.S)[1]
    result = subprocess.check_output([sys.executable, "-c", code], text=True)
    print(result, end="")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for lang in ("en", "zh"):
        mechanisms(lang)
        experiment(lang, result)
        boundaries(lang)
        social(lang)


if __name__ == "__main__":
    main()
