"""Build the bilingual lesson's publication assets with NumPy and Matplotlib."""
from pathlib import Path
import re
import subprocess
import sys
import warnings

import matplotlib

matplotlib.use("Agg")
from matplotlib import font_manager
from matplotlib import pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle


SITE = Path(__file__).resolve().parents[3]
ARTICLE = SITE / "src/content/ai/core-ideas-behind-modern-gradient-boosting-frameworks.md"
OUTPUT = SITE / "public/images/ai/gradient-boosting-frameworks"
FONT = SITE / "scripts/fonts/NotoSansSC-Regular.ttf"
PAPER, WHITE, INK, MUTED = "#f1f7f8", "#ffffff", "#15273b", "#425b70"
GRID, BLUE, PALE_BLUE = "#d4e1e7", "#006981", "#d9eef0"
AMBER, PALE_AMBER = "#a34b1a", "#f5e1d4"

warnings.filterwarnings("error", message="Glyph .* missing")
font_manager.fontManager.addfont(FONT)
plt.rcParams.update({
    "font.family": [font_manager.FontProperties(fname=FONT).get_name(), "DejaVu Sans"],
    "svg.fonttype": "path",
    "svg.hashsalt": "gradient-boosting-frameworks",
})


def canvas(width, height, background=PAPER, dpi=72):
    fig = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi, facecolor=background)
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(height, 0))
    ax.set_axis_off()
    return fig, ax


def label(ax, x, y, value, size=15, color=INK, align="left", **kwargs):
    return ax.text(x, y, value, fontsize=size, color=color, ha=align, va="center", **kwargs)


def box(ax, x, y, width, height, fill=WHITE, radius=8):
    ax.add_patch(FancyBboxPatch(
        (x, y), width, height, facecolor=fill, edgecolor="none",
        boxstyle=f"round,pad=0,rounding_size={radius}",
    ))


def line(ax, x, y, end_x, end_y, color=GRID, width=1.2):
    ax.plot([x, end_x], [y, end_y], color=color, lw=width, solid_capstyle="round")


def save_svg(fig, name, lang, title, data=None):
    path = OUTPUT / f"{name}-{lang}.svg"
    fig.savefig(path, metadata={"Title": title, "Date": None, "Creator": None, "Description": data})
    path.write_text(re.sub(r"[ \t]+$", "", path.read_text(), flags=re.M))
    plt.close(fig)


def histogram(lang):
    zh = lang == "zh"
    title = "分箱、扫描与作差" if zh else "Bin, scan, and subtract"
    fig, ax = canvas(460, 425)
    label(ax, 18, 23, title, 20)
    label(ax, 18, 49, "已排序的特征值" if zh else "Ordered feature values", 14, MUTED)

    for i, (values, totals) in enumerate(zip(("1     2", "3     4", "5     6"),
                                             ("(−6, 2)", "(2, 2)", "(4, 2)"))):
        x = 18 + 144 * i
        box(ax, x, 65, 136, 84, PALE_BLUE if i == 0 else WHITE)
        label(ax, x + 68, 82, values, 15, align="center")
        line(ax, x + 15, 98, x + 121, 98)
        name = f"箱 {i + 1}" if zh else f"Bin {i + 1}"
        label(ax, x + 68, 113, name, 13, MUTED, "center")
        label(ax, x + 68, 134, totals, 16, BLUE, "center")

    ax.plot([158, 158], [66, 149], color=BLUE, lw=1.5, ls=(0, (3, 2)))
    label(ax, 18, 174, "扫描箱边界，累计 (G, H)" if zh else "Scan boundaries and sum (G, H)", 16)
    box(ax, 18, 192, 424, 44, PALE_BLUE)
    label(ax, 32, 214, "左 (−6, 2)" if zh else "Left (−6, 2)", 15, BLUE)
    label(ax, 154, 214, "右 (6, 4)" if zh else "Right (6, 4)", 15, BLUE)
    label(ax, 428, 214, "增益 = 7" if zh else "Gain = 7", 15, BLUE, "right")
    label(ax, 18, 257, "第一个边界，λ = 2，γ = 0.5" if zh else "First boundary, λ = 2 and γ = 0.5",
          13, MUTED)

    label(ax, 18, 293, "较大子节点 = 父节点 − 较小子节点" if zh else "Large child = Parent − Small child", 16)
    box(ax, 18, 310, 424, 97)
    labels = ("父节点", "减去较小子节点", "较大子节点") if zh else ("Parent", "Minus small child", "Large child")
    rows = (("(−6, 2)", "(2, 2)", "(4, 2)"),
            ("(−6, 2)", "(0, 0)", "(0, 0)"),
            ("(0, 0)", "(2, 2)", "(4, 2)"))
    line(ax, 31, 374, 429, 374)
    for i, (name, row) in enumerate(zip(labels, rows)):
        y = 329 + 28 * i
        color = BLUE if i == 2 else MUTED
        label(ax, 31, y, name, 14, color)
        for j, value in enumerate(row):
            label(ax, 231 + 78 * j, y, value, 15, color, "center")
    save_svg(fig, "histogram-subtraction", lang, title)


def draw_tree(ax, x, y, nodes, edges, splits, color, scale=1):
    for parent, child in edges:
        a, b = nodes[parent]
        c, d = nodes[child]
        line(ax, x + scale * a, y + scale * b, x + scale * c, y + scale * d, MUTED, 1.3 * scale)
    for i, (a, b) in enumerate(nodes):
        ax.scatter(
            x + scale * a, y + scale * b, s=(20 if i in splits else 14) * scale**2,
            color=color if i in splits else WHITE, edgecolors=color, linewidths=1, zorder=4,
        )


def tree_growth(lang):
    zh = lang == "zh"
    title = "同为四个叶节点，划分方式各异" if zh else "Four leaves, three growth rules"
    fig, ax = canvas(460, 342)
    label(ax, 18, 25, title, 20)
    balanced = [(63, 0), (33, 37), (93, 37), (17, 74), (44, 74), (80, 74), (107, 74)]
    edges = [(0, 1), (0, 2), (1, 3), (1, 4), (2, 5), (2, 6)]
    unbalanced = [(50, 0), (24, 37), (77, 37), (58, 74), (96, 74), (80, 111), (108, 111)]
    branch_edges = [(0, 1), (0, 2), (2, 3), (2, 4), (4, 5), (4, 6)]
    panels = (
        ("按层生长" if zh else "Level-wise", balanced, edges, {0, 1, 2}, BLUE,
         ("浅层优先", "各节点独立选条件") if zh else ("Shallow nodes first", "Test varies by node")),
        ("按叶生长" if zh else "Leaf-wise", unbalanced, branch_edges, {0, 2, 4}, AMBER,
         ("增益优先", "分支可向深处延伸") if zh else ("Highest gain first", "Branches can deepen")),
        ("对称树" if zh else "Symmetric", balanced, edges, {0, 1, 2}, BLUE,
         ("同层共享条件", "按比特索引查表") if zh else ("One test per level", "Bit index → leaf")),
    )
    for i, (name, nodes, links, splits, color, note) in enumerate(panels):
        x = 18 + 144 * i
        box(ax, x, 51, 136, 222)
        label(ax, x + 68, 73, name, 16, color, "center")
        if i == 2:
            line(ax, x + 18, 107, x + 118, 107, BLUE)
            line(ax, x + 18, 144, x + 118, 144, BLUE)
            label(ax, x + 21, 97, "a", 12, BLUE)
            label(ax, x + 21, 134, "b", 12, BLUE)
        draw_tree(ax, x + 5, 107, nodes, links, splits, color)
        if i == 2:
            for (leaf_x, _), bits in zip(nodes[3:], ("00", "01", "10", "11")):
                label(ax, x + 5 + leaf_x, 200, bits, 12, BLUE, "center")
        label(ax, x + 68, 234, note[0], 12.5, INK, "center")
        label(ax, x + 68, 254, note[1], 12.5, MUTED, "center")
    box(ax, 18, 289, 424, 35, PALE_BLUE)
    label(ax, 230, 306, "对称树示例：a = 1，b = 0 → 10₂ → 叶节点 2" if zh else
          "Symmetric example: a = 1, b = 0 → 10₂ → leaf 2", 14, BLUE, "center")
    save_svg(fig, "tree-growth", lang, title)


def bar(ax, x, y, width, height, color):
    ax.add_patch(Rectangle((x, y), width, height, facecolor=color, edgecolor="none"))


def experiment(lang, split_rows, encoding_rows, result):
    zh = lang == "zh"
    title = "合成数据实测" if zh else "Measurements on synthetic data"
    fig, ax = canvas(460, 596)
    label(ax, 18, 25, title, 20)
    label(ax, 18, 60, "划分搜索" if zh else "Split search", 17)

    box(ax, 18, 80, 424, 222)
    label(ax, 32, 101, "搜索方式" if zh else "Search", 13, MUTED)
    label(ax, 135, 101, "测试 RMSE" if zh else "Test RMSE", 13, MUTED)
    label(ax, 275, 101, "增益评估次数" if zh else "Gain evaluations", 13, MUTED)
    line(ax, 31, 116, 428, 116)
    max_count = max(count for _, _, count in split_rows)
    for i, (name, error, count) in enumerate(split_rows):
        y = 137 + 42 * i
        display = ("精确" if name == "Exact" else f"{name[2:]} 个箱") if zh else name
        label(ax, 32, y, display, 14)
        label(ax, 135, y, f"{error:.4f}", 15, BLUE)
        label(ax, 275, y, f"{count:,}", 15, AMBER)
        bar(ax, 135, y + 13, 108 * error / 0.55, 4, BLUE)
        bar(ax, 275, y + 13, 145 * count / max_count, 4, AMBER)

    label(ax, 18, 337, "类别编号与标签独立" if zh else "Category IDs independent of targets", 17)
    box(ax, 18, 357, 424, 221)
    bar(ax, 32, 376, 11, 10, BLUE)
    label(ax, 50, 381, "训练 RMSE" if zh else "Train RMSE", 13, BLUE)
    bar(ax, 183, 376, 11, 10, AMBER)
    label(ax, 201, 381, "测试 RMSE" if zh else "Test RMSE", 13, AMBER)
    translated = {"Full": "全训练集编码", "Ordered": "有序统计", "Mean": "训练目标均值"}
    english = {"Full": "Full encoding", "Ordered": "Ordered stats", "Mean": "Training mean"}
    for i, (name, train, test) in enumerate(encoding_rows):
        y = 419 + 55 * i
        label(ax, 32, y + 8, (translated if zh else english)[name], 13)
        for offset, error, color in ((0, train, BLUE), (20, test, AMBER)):
            length = 163 * error / 1.25
            bar(ax, 154, y + offset - 4, length, 8, color)
            label(ax, 164 + length, y + offset, f"{error:.4f}", 13, color)
    save_svg(fig, "numpy-results", lang, title, result.strip())


def social(lang):
    zh = lang == "zh"
    fig, ax = canvas(1200, 630, background="#0c1b2a", dpi=100)
    label(ax, 56, 88, "人工智能基础" if zh else "AI Foundations", 22, "#5ce1cf")
    bar(ax, 56, 117, 54, 5, "#5ce1cf")

    # The display text is a line-broken version of the article title.
    lines = ("常用梯度提升框架", "的核心思想") if zh else (
        "Core Ideas Behind", "Modern Gradient", "Boosting Frameworks",
    )
    titles = [label(ax, 53, (247 if zh else 211) + i * 84, value, 44 if zh else 39, "#f5f8fc")
              for i, value in enumerate(lines)]
    line(ax, 56, 548, 1144, 548, "#38536b")
    label(ax, 56, 587, "决策树与集成学习" if zh else "Decision Trees and Ensemble Learning", 19, "#c3d1de")

    box(ax, 680, 70, 464, 443, PAPER, radius=18)
    label(ax, 912, 117, "对称树的共享划分" if zh else "Shared tests in a symmetric tree", 20, INK, "center")
    label(ax, 719, 202, "条件 a" if zh else "Test a", 14, BLUE)
    label(ax, 719, 286, "条件 b" if zh else "Test b", 14, BLUE)
    line(ax, 795, 202, 1097, 202, BLUE)
    line(ax, 795, 286, 1097, 286, BLUE)
    nodes = [(0, 0), (-50, 42), (50, 42), (-73, 84), (-27, 84), (27, 84), (73, 84)]
    edges = [(0, 1), (0, 2), (1, 3), (1, 4), (2, 5), (2, 6)]
    draw_tree(ax, 945, 202, nodes, edges, {0, 1, 2}, BLUE, scale=2)
    for (x, _), bits in zip(nodes[3:], ("00", "01", "10", "11")):
        label(ax, 945 + 2 * x, 406, bits, 16, BLUE, "center")
    box(ax, 719, 438, 386, 43, PALE_BLUE)
    label(ax, 912, 460, "比较 → 比特索引 → 查表" if zh else "Compare → bit index → leaf lookup",
          17, BLUE, "center")

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    assert max(title.get_window_extent(renderer).x1 for title in titles) < 655
    fig.savefig(OUTPUT / f"social-{lang}.png", dpi=100, metadata={"Software": None})
    plt.close(fig)


def main():
    source = re.search(r"^~~~python\n(.*?)^~~~$", ARTICLE.read_text(), re.M | re.S)[1]
    result = subprocess.check_output([sys.executable, "-c", source], text=True)
    print(result, end="")
    split_rows, encoding_rows = [], []
    for line in result.splitlines():
        name, error, count_or_error = line.split()
        if name == "Exact" or name.startswith("B="):
            split_rows.append((name, float(error), int(count_or_error.replace(",", ""))))
        else:
            encoding_rows.append((name, float(error), float(count_or_error)))

    OUTPUT.mkdir(parents=True, exist_ok=True)
    for lang in ("en", "zh"):
        histogram(lang)
        tree_growth(lang)
        experiment(lang, split_rows, encoding_rows, result)
        social(lang)


if __name__ == "__main__":
    main()
