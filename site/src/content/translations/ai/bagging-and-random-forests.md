---
title: "Bagging 与随机森林"
description: "推导多棵树取平均后的方差下限，用随机特征子集降低它，并用 NumPy 从袋外样本估计误差。"
lang: zh-CN
socialTitle: "Bagging 与随机森林"
socialDescription: "推导多棵树取平均后的方差下限，用随机特征子集降低它，并用 NumPy 从袋外样本估计误差。"
socialImage:
  src: /images/ai/bagging-random-forests/social-zh.png
  alt: "Bagging 与随机森林，配有两条方差曲线，它们随树的数量增加而趋平，停在高低不同的下限。"
  width: 1200
  height: 630
draft: false
---

设想一个电池实验室用 18 个传感器通道预测电池组的容量损失。它在 240 个合成电池组上生长一棵较深的回归树，每个叶节点至少含五个电池组。随后它随机删去五个电池组，重新生长这棵树。在 100 次这样的删除中，新电池组的预测值变动的均方根为 1.74 个百分点。

靠近根节点的划分决定了之后每次划分能看到哪些样本，所以顶部的微小变化会改变其下的结构。剪枝移除不稳定的下层分支，但会增加偏差，顶部的划分依旧容易变动。本节保留较深的树，并对许多棵树取平均。

学完本节后，你应当能够完成以下四项任务。

- 构造 Bootstrap 样本，并计算每个样本集遗漏的数据比例。
- 推导相关的树取平均后的方差，并指出增加树的数量无法消除的部分。
- 解释每个节点上的随机特征子集如何降低树间相关性。
- 手算一个袋外预测，并判断由此得到的误差估计何时可信。

## 对训练集重采样

取平均需要彼此不同的树，而实验室只有一个含 `n` 个样本的训练集 `D`。**Bootstrap 样本** `D_b` 是从 `D` 中等概率、**有放回**地抽取 `n` 个样本得到的。有些样本出现多次，另一些没有出现。重复这一过程得到 `B` 个大小为 `n` 的样本集，编号为 `b = 1, …, B`。

单次抽取错过样本 `i` 的概率为 `1 − 1/n`。`n` 次抽取相互独立，所以概率相乘。

~~~math
\begin{aligned}
P(i\notin D_b)
&=\Big(1-\frac1n\Big)^n\\
&\xrightarrow{\,n\to\infty\,}e^{-1}\approx0.368
\end{aligned}
~~~

`n = 6` 时该概率已达 0.335，`n = 10` 时为 0.349，`n = 240` 时为 0.367。因此，每棵树约能看到 63.2% 的不同样本，其余 36.8% 是这棵树的**袋外**（Out-of-Bag，OOB）样本。

## 对树取平均

**Bagging** 是 bootstrap aggregating 的缩写，它在每个 Bootstrap 样本上生长一棵树，再把结果合并。设 `f_b(x)` 为第 `b` 棵树对输入 `x` 的预测，`x` 是含 `p` 个特征的向量。对回归，集成模型取平均值。

~~~math
f_{\text{bag}}(x)=\frac1B\sum_{b=1}^{B}f_b(x)
~~~

对分类，各棵树可以投票选出类别，也可以对估计的类别概率取平均。

### 相关的树留下方差下限

固定一个输入 `x`，设想在来自同一来源的新训练集上重复整个过程。此时每个 `f_b(x)` 都是随机变量。各棵树遵循相同的步骤，所以具有相同的方差 `σ²`，任意两棵树的相关系数同为 `ρ`。如果各棵树相互独立，平均值的方差为 `σ²/B`，会降到零。

Bagging 得到的树并不独立，因为它们的 Bootstrap 样本来自同一个 `D`。一个不寻常的训练集会使所有树朝同一方向偏移，因此 `ρ` 非负。展开求和的方差，得到 `B` 个方差项，每项等于 `σ²`，以及按有序对计数的 `B(B − 1)` 个协方差项，每项等于 `ρσ²`。

~~~math
\begin{aligned}
&\operatorname{Var}\big(f_{\text{bag}}(x)\big)\\
&=\frac{1}{B^2}\Big[\sum_{b}\operatorname{Var}(f_b)
+\sum_{b\ne c}\operatorname{Cov}(f_b,f_c)\Big]\\
&=\frac{1}{B^2}\big[B\sigma^2+B(B-1)\rho\sigma^2\big]\\
&=\frac{\sigma^2}{B}+\rho\sigma^2-\frac{\rho\sigma^2}{B}\\
&=\rho\sigma^2+\frac{1-\rho}{B}\sigma^2
\end{aligned}
~~~

第二项随 `B` 增大而消失。无论增加多少棵树，第一项都会保留。下表取 `σ² = 1` 和两个示意性的相关系数，计算公式的值。

<div class="table-scroll" role="region" aria-label="两种相关系数与五种集成规模下的集成方差" tabindex="0">

| 相关系数 | B = 1 | B = 10 | B = 50 | B = 200 | B → ∞ |
| --- | ---: | ---: | ---: | ---: | ---: |
| `ρ = 0.7` | 1.0000 | 0.7300 | 0.7060 | 0.7015 | 0.7000 |
| `ρ = 0.25` | 1.0000 | 0.3250 | 0.2650 | 0.2538 | 0.2500 |

</div>

当 `ρ = 0.7`、`B = 10` 时，方差为 `0.7 + 0.3/10 = 0.73`。再增加 190 棵树，方差只下降 0.0285。保持十棵树不变，把相关系数降到 0.25，方差下降 0.405。

<figure>
  <img src="/images/ai/bagging-random-forests/variance-floor-zh.svg" alt="集成方差随树的数量变化，横轴为对数刻度，单棵树的方差为 1。相关系数为 0.7 的曲线从 1 降到 200 棵树时的 0.7015，略高于下限 0.7。相关系数为 0.25 的曲线降到 0.2538，略高于下限 0.25。" width="460" height="400">
  <figcaption>图 1。取 <code>σ² = 1</code> 时公式的计算值。虚线标出下限 <code>ρσ²</code>。增加树的数量是沿一条曲线移动，降低相关性则移到更低的曲线上。</figcaption>
</figure>

### 取平均不改变偏差

同分布的多棵树取平均后，期望值等于单棵树的期望值。因此，取平均无法修正这些树的[偏差](/zh/ai/bias-variance-and-model-complexity/)。这一偏差可能略高于在全部 `D` 上生长的树，因为 Bootstrap 样本含有的不同样本较少。

较深的树偏差低、方差高，所以取平均正好作用于它们的主要弱点。样本多、特征少的线性回归本身已经稳定，在 Bootstrap 样本上重新拟合后取平均，得到的几乎是同一条直线。在分类中，投票可能使较差的分类器变得更差，Breiman 在最初的 Bagging 论文中给出了这一结果。

## 用随机特征子集降低树间相关性

假设某个通道对目标的预测能力远强于其他通道。贪心搜索在几乎每棵 Bootstrap 树的根节点都选中它，之后的划分也相似。各棵树重复彼此的判断，`ρ` 居高不下，方差下限也随之偏高。

**随机森林**改变了树生长过程中的一个步骤。在每个内部节点，它从 `p` 个特征中无放回地随机抽取 `m` 个，并且只在这 `m` 个候选特征中搜索最优划分。下一个节点重新抽取。其余步骤与 Bagging 相同，所以 `m = p` 时得到的就是 Bagging 树。

<figure>
  <img src="/images/ai/bagging-random-forests/bagging-vs-forest-zh.svg" alt="由六个电池组构成的训练集产生三个含重复电池组的 Bootstrap 样本，未抽到的电池组标为袋外。下方的 Bagging 树在三个节点上都搜索全部六个特征，根节点选用特征 1。随机森林的树在每个节点搜索不同的一对特征。两种集成都对各自的树取平均。" width="460" height="632">
  <figcaption>图 2。两种方法都在 Bootstrap 样本上并行生长各棵树，区别在于每个节点搜索的特征。实心方格是候选特征，粗框方格是选中的特征。图中的抽取结果为示意。</figcaption>
</figure>

在每个节点重新抽取十分必要。如果一棵树始终使用同一个子集，没有抽到强通道的树就永远无法使用它。取 `p = 18`、`m = 6`，某个指定通道在一个节点的抽取中缺席的概率为 `1 − 6/18 = 2/3`。它在一条路径的五个节点上全部缺席的概率为 `(2/3)⁵ ≈ 0.13`。大多数路径仍能用到强通道，但出现的深度不同，之前经过的划分也不同。

`m` 的取值要平衡两种影响。较小的 `m` 降低 `ρ`，但也迫使一些节点按较弱的特征划分，这可能增大每棵树的偏差。它可能使 `σ²` 增大，也可能使其减小。常用的起始值是分类取 `⌊√p⌋`、回归取 `⌊p/3⌋`，这也是 R 包 `randomForest` 的默认值。scikit-learn 的回归器默认使用全部 `p` 个特征，其文档说明这等价于 Bagging 树。应显式设置 `max_features`，并在验证数据上调优。

树的数量 `B` 作用不同。`B` 增大时，集成模型趋近一个固定的平均值，测试误差稳定在一个极限附近，所以增加树的数量通常不会导致过拟合。训练时间、内存和预测时间随 `B` 线性增长。

## 用遗漏的样本估计误差

对样本 `i`，找出没有用它训练的那些树，只对这些树取平均。设 `I` 为至少有一棵这样的树的样本集合。

~~~math
\begin{aligned}
S_i&=\{b: i\notin D_b\}\\
f_{\text{OOB}}(x_i)&=\frac{1}{|S_i|}\sum_{b\in S_i}f_b(x_i)\\
\mathrm{Err}_{\text{OOB}}
&=\frac{1}{|I|}\sum_{i\in I}\big(y_i-f_{\text{OOB}}(x_i)\big)^2
\end{aligned}
~~~

对分类，用投票代替平均，用错误率代替平方误差。

### 手算六个电池组

六个合成的电池组只有温度这一个特征，五棵树各限一次划分。

<div class="table-scroll" role="region" aria-label="五个 Bootstrap 样本及其单次划分的树" tabindex="0">

| 树 | 抽到的电池组 | 切分点（°C） | 左侧均值 | 右侧均值 |
| --- | --- | ---: | ---: | ---: |
| 1 | 1, 1, 2, 4, 5, 5 | 24.5 | 2.667 | 10.333 |
| 2 | 2, 3, 3, 4, 6, 6 | 28.0 | 4.667 | 11.667 |
| 3 | 1, 2, 3, 5, 5, 6 | 31.0 | 3.667 | 11.667 |
| 4 | 1, 2, 2, 4, 4, 6 | 24.5 | 3.333 | 10.333 |
| 5 | 2, 3, 4, 4, 5, 6 | 28.0 | 4.500 | 10.500 |

</div>

<div class="table-scroll" role="region" aria-label="六个电池组的袋外预测" tabindex="0">

| 电池组 | 温度（°C） | 损失 | OOB 树 | OOB 预测 | 平方误差 |
| --- | ---: | ---: | --- | ---: | ---: |
| 1 | 8 | 2 | 2, 5 | 4.583 | 6.674 |
| 2 | 15 | 4 | 无 | 无 | 无 |
| 3 | 22 | 5 | 1, 4 | 3.000 | 4.000 |
| 4 | 34 | 9 | 3 | 11.667 | 7.111 |
| 5 | 40 | 11 | 2, 4 | 11.000 | 0.000 |
| 6 | 48 | 13 | 1 | 10.333 | 7.111 |

</div>

树 1 和树 4 没有抽到电池组 3。它的温度为 22 °C，在两棵树中都落入左侧叶节点，所以 OOB 预测为 `(2.667 + 3.333)/2 = 3.000`，平方误差为 `(5 − 3)² = 4`。电池组 2 被每棵树抽到，因而跳过。OOB 误差是其余五个电池组的平均值，`24.896/5 = 4.979`。如果对全部五棵树取平均，并在训练用的电池组上评分，得到 2.121。这个数值较低，因为大多数树已经见过答案。

### 估计可信的条件

一个样本没有 OOB 树的概率约为 `0.632ᴮ`，五棵树时为 0.10，50 棵树时约为 `10⁻¹⁰`。每个 OOB 预测也只用到约 `0.37B` 棵树，所以 `B` 较小时，OOB 误差会高估完整集成的误差。树足够多时，OOB 误差通常接近 [K 折交叉验证](/zh/ai/cross-validation-and-hyperparameter-search/)的估计，并且不需要额外拟合。

这一估计要求遗漏的样本与抽到的样本相互独立。如果实验室为每个电池组记录多行数据，同一电池组的记录会同时落在两边，OOB 误差就会偏低。此时应以整个电池组为单位抽取。按时间排序的数据有类似的问题，因为用较晚记录训练的树会帮助预测较早的记录。如果用 OOB 误差选择过 `m` 或其他设置，应在未动用过的测试集上对选定的森林评估一次。

## 用 NumPy 比较各种集成

这个示例实验考察特征子集能否把相关性降到足以胜过 Bagging 的程度。实验依赖 Python 与 NumPy。热量、充电倍率和潮湿程度三个隐藏条件，各由一个准确传感器和五个噪声较大的传感器读取，因此 `p = 18`。热量对损失的影响最大，目标噪声的标准差为 3 个百分点。

基线为单棵树和 `m = 18` 的 Bagging。实验使用 20 个训练集，每个含 240 个电池组，每个集成含 100 棵树，并使用一个固定的测试集，含 1,000 个电池组。`votes` 的形状为 `(100, 240)`，每棵树占一行，`test` 的形状为 `(100, 1000)`。

重复抽取训练集，就能在固定输入处测量 `ρ`。同一森林内各棵树之间的方差估计 `(1 − ρ)σ²`。森林平均值在不同训练集之间的方差估计整个公式，从中减去前一个量除以 `B` 的结果，剩下的就是下限 `ρσ²`。它与两棵树的输出在各电池组之间的相关系数不同，只要两棵树跟随同一信号，后者就会很高。

~~~python
import numpy as np


def grow(X, y, m, rng, min_leaf=5, depth=np.inf):
    n, node = len(y), {"mean": y.mean()}
    if n < 2 * min_leaf or depth == 0 or y.min() == y.max():
        return node
    # 随机森林的步骤：该节点只能搜索 p 个特征中的 m 个。
    pool = rng.choice(X.shape[1], size=m, replace=False)
    order = np.argsort(X[:, pool], axis=0, kind="stable")
    x = np.take_along_axis(X[:, pool], order, axis=0)
    shift = np.cumsum(y[order] - y.mean(), axis=0)[:-1]
    n_left = np.arange(1, n)[:, None]
    gain = shift**2 / (n_left * (n - n_left))
    small = np.minimum(n_left, n - n_left) < min_leaf
    gain[(x[1:] == x[:-1]) | small] = -1
    k, j = np.unravel_index(gain.argmax(), gain.shape)
    if gain[k, j] < 0:
        return node
    feature, cut = pool[j], (x[k, j] + x[k + 1, j]) / 2
    left = X[:, feature] <= cut
    node.update(feature=feature, cut=cut, children=[
        grow(X[side], y[side], m, rng, min_leaf, depth - 1) for side in (left, ~left)])
    return node


def predict(node, X):
    if "cut" not in node:
        return np.full(len(X), node["mean"])
    left, out = X[:, node["feature"]] <= node["cut"], np.empty(len(X))
    for side, child in zip((left, ~left), node["children"]):
        out[side] = predict(child, X[side])
    return out


def running_mean(values, use):
    # 第 b 行是前 b + 1 棵树的平均，只计入 use 为真的位置。
    count = np.cumsum(use, axis=0)
    total = np.cumsum(np.where(use, values, 0.0), axis=0)
    return np.divide(total, count, out=np.full(total.shape, np.nan), where=count > 0)


# 手算示例：第 b 行列出树 b 抽到的电池组，编号从 0 开始。
temps = np.array([8.0, 15, 22, 34, 40, 48])[:, None]
loss = np.array([2.0, 4, 5, 9, 11, 13])
draws = np.array([[0, 0, 1, 3, 4, 4], [1, 2, 2, 3, 5, 5], [0, 1, 2, 4, 4, 5],
                  [0, 1, 1, 3, 3, 5], [1, 2, 3, 3, 4, 5]])
rng = np.random.default_rng(0)
stumps = [grow(temps[d], loss[d], 1, rng, min_leaf=1, depth=1) for d in draws]
votes = np.array([predict(tree, temps) for tree in stumps])
out = np.array([~np.isin(np.arange(6), d) for d in draws])
oob = running_mean(votes, out)[-1]
print("OOB trees     ", out.sum(axis=0))
print("OOB prediction", np.round(oob, 3))
print(f"OOB MSE {np.nanmean((loss - oob) ** 2):.3f}, "
      f"training MSE {np.mean((loss - votes.mean(axis=0)) ** 2):.3f}")

P, NOISE = 18, 3.0


def draw(rng, n):
    # 三个隐藏条件，各由一个准确传感器和五个含噪传感器读取。
    hidden = rng.normal(size=(n, 3))
    scale = np.tile([0.2] + [0.6] * 5, 3)
    X = np.repeat(hidden, 6, axis=1) + scale * rng.normal(size=(n, P))
    heat, rate, damp = hidden.T
    signal = 12 + 3 * heat + 1.2 * rate + 1.2 * damp + (heat > 0) * rate
    return X, signal + rng.normal(0, NOISE, n)


def forest(X, y, X_test, m, trees, rng):
    votes, test, out, roots = [], [], [], []
    for _ in range(trees):
        rows = rng.integers(len(y), size=len(y))  # 有放回地抽取 n 次。
        tree = grow(X[rows], y[rows], m, rng)
        votes.append(predict(tree, X))
        test.append(predict(tree, X_test))
        out.append(~np.isin(np.arange(len(y)), rows))
        roots.append(tree["feature"])
    return np.array(votes), np.array(test), np.array(out), np.array(roots)


X_test, y_test = draw(np.random.default_rng(999), 1000)

# 从 240 个电池组中删去五个时，单棵树的预测变动多大。
rng = np.random.default_rng(1)
X, y = draw(rng, 240)
base = predict(grow(X, y, P, rng), X_test)
moves = []
for _ in range(100):
    keep = rng.permutation(240)[5:]
    moves.append(np.mean((predict(grow(X[keep], y[keep], P, rng), X_test) - base) ** 2))
print(f"\nDeleting 5 of 240 packs moves predictions "
      f"by {np.sqrt(np.mean(moves)):.2f} (RMS)")

SIZES, SETS, TREES = (1, 3, 6, 12, 18), 20, 100
single, tests, oobs, means, inner, heat_root = [], {}, {}, {}, {}, {}
for m in SIZES:
    tests[m], oobs[m], means[m], inner[m], heat_root[m] = [], [], [], [], []
for seed in range(SETS):
    rng = np.random.default_rng(100 + seed)
    X, y = draw(rng, 240)
    single.append(np.mean((y_test - predict(grow(X, y, P, rng), X_test)) ** 2))
    for m in SIZES:
        votes, test, out, roots = forest(X, y, X_test, m, TREES, rng)
        path = running_mean(test, np.ones(test.shape, bool))
        tests[m].append(np.mean((y_test - path) ** 2, axis=1))
        oobs[m].append(np.nanmean((y - running_mean(votes, out)) ** 2, axis=1))
        means[m].append(path[-1])
        inner[m].append(test.var(axis=0, ddof=1).mean())  # 估计 (1 - rho) sigma2。
        heat_root[m].append(np.mean(roots == 0))

print(f"Single tree test MSE {np.mean(single):.2f}")
print("  m  root    rho  sigma2  floor   rest    OOB   test")
summary = {}
for m in SIZES:
    # 在不同训练集之间，Var(mean) = rho sigma2 + (1 - rho) sigma2 / B。
    spread, trees = np.var(means[m], axis=0, ddof=1).mean(), np.mean(inner[m])
    floor = spread - trees / TREES
    test, out = np.mean(tests[m], axis=0)[-1], np.mean(oobs[m], axis=0)[-1]
    summary[m] = (np.mean(heat_root[m]), floor / (floor + trees), floor + trees,
                  floor, test - spread, out, test)
    print(f"{m:3d} {summary[m][0]:5.2f} {summary[m][1]:6.3f} "
          + " ".join(f"{v:6.2f}" for v in summary[m][2:]))
print("  B bag OOB    test  RF OOB    test")
for b in (1, 5, 10, 25, 50, 100):
    row = [np.mean(c[m], axis=0)[b - 1] for m in (18, 6) for c in (oobs, tests)]
    print(f"{b:3d} " + " ".join(f"{v:7.2f}" for v in row))
wins = sum(a[-1] < b[-1] for a, b in zip(tests[6], tests[18]))
print(f"RF with m = 6 beats bagging on {wins} of {SETS} training sets")

# 远超训练范围：所有热量传感器读数为 8，其余为 0。
hot = np.zeros((1, P))
hot[0, :6] = 8
_, far, _, _ = forest(X, y, hot, 6, TREES, rng)
print(f"Heat 8: signal 36.00, forest {far.mean():.2f}, "
      f"largest training loss {y.max():.2f}")
~~~

以下是本机运行的输出。

~~~text
OOB trees      [2 0 2 1 2 1]
OOB prediction [ 4.583    nan  3.    11.667 11.    10.333]
OOB MSE 4.979, training MSE 2.121

Deleting 5 of 240 packs moves predictions by 1.74 (RMS)
Single tree test MSE 18.18
  m  root    rho  sigma2  floor   rest    OOB   test
  1  0.06  0.035   9.23   0.32  10.99  11.87  11.40
  3  0.15  0.059   8.94   0.53  10.07  11.25  10.69
  6  0.30  0.075   9.08   0.68   9.92  11.24  10.68
 12  0.50  0.098   9.40   0.92   9.88  11.43  10.89
 18  0.69  0.112   9.53   1.07   9.88  11.51  11.03
  B bag OOB    test  RF OOB    test
  1   20.25   20.63   19.04   18.44
  5   16.30   12.69   15.57   12.19
 10   14.10   11.78   13.82   11.44
 25   12.31   11.30   12.03   10.98
 50   11.72   11.12   11.53   10.77
100   11.51   11.03   11.24   10.68
RF with m = 6 beats bagging on 19 of 20 training sets
Heat 8: signal 36.00, forest 17.40, largest training loss 23.99
~~~

在第二部分中，`root` 是首先按准确的热量传感器划分的树所占比例。`rest` 列等于测试误差减去集成方差，因此包含噪声与偏差的平方。

<figure>
  <img src="/images/ai/bagging-random-forests/measured-errors-zh.svg" alt="上下两幅图。上图显示测试误差与袋外误差随树的数量变化。100 棵树时，Bagging 的测试误差为 11.03，袋外误差为 11.51；候选特征数为 6 的随机森林分别为 10.68 和 11.24。单棵树为 18.18。下图显示估计的相关系数从 1 个候选特征时的 0.035 升到 18 个时的 0.112。" width="460" height="640">
  <figcaption>图 3。20 个合成训练集上的实测平均值。实线为测试误差，虚线为 OOB 误差。下图给出每种候选特征数对应的估计相关系数。</figcaption>
</figure>

误差下降主要来自取平均。单棵树的测试误差为 18.18，Bagging 降到 11.03。把 `m` 从 18 降到 6，准确的热量传感器在根节点划分中的占比从 0.69 降到 0.30，相关系数从 0.112 降到 0.075，下限从 1.07 降到 0.68。测试误差降到 10.68，随机森林在 20 个训练集中的 19 个上胜过 Bagging。

改善幅度较小，因为这些树在 Bagging 下的相关性已经很低。`m = 1` 时下限最低，为 0.32，但 `rest` 从 9.88 升到 10.99，测试误差为 11.40，比 Bagging 更差。`m = 3` 与 `m = 6` 的结果过于接近，无法排出先后。

100 棵树时，Bagging 的 OOB 误差比测试误差高 0.48，随机森林高 0.56。每个 OOB 预测用到的树较少，这解释了部分差距，此外两种误差使用的电池组也不同。这些结果只描述一种合成数据来源，换用其他数据可能适合不同的 `m`。

## 判断何时适合使用森林

<div class="table-scroll" role="region" aria-label="剪枝树、Bagging 树与随机森林对照" tabindex="0">

| 性质 | 单棵剪枝树 | Bagging 树 | 随机森林 |
| --- | --- | --- | --- |
| 偏差 | 因剪枝而增大 | 接近较深的树 | 接近较深的树，`m` 过小时更高 |
| 方差 | 根节点附近较高 | 较低，受 `ρσ²` 限制 | 通常最低，因为 `ρ` 下降 |
| 树间相关性 | 不适用 | 少数特征占主导时较高 | 通过选择 `m` 降低 |
| 可读性 | 一套规则 | 没有单一的规则 | 没有单一的规则 |
| 训练 | 一棵树及其剪枝路径 | 各棵树并行 | 并行，且每个节点搜索的特征较少 |
| 预测成本 | 一条路径 | `B` 条路径 | `B` 条路径 |
| 适用条件 | 规则必须供人阅读和检查 | 特征少，或大多数特征都有用 | 表格数据，且有许多彼此相关的特征 |

</div>

**森林无法外推**。回归树的叶节点返回训练目标值的均值，森林再对这些均值取平均。任何预测都不会超出训练目标值的范围。在输出的最后一行，所有热量传感器的读数为 8，远超训练数据。生成公式给出 36.00，森林预测 17.40，而训练集中最大的损失为 23.99。应把输入特征与其训练范围比较，需要外推时改用带有显式趋势的模型。

**无关特征很多时，较小的 `m` 效果不佳**。假设有 1,000 个特征，其中五个含有信息，`m = 31` 时一个节点约有 85% 的概率抽不到任何有信息的候选特征。`m = 333` 时，这一比例降到约 13%。应增大 `m` 或移除无关特征，并且只用每一折的训练部分作出这种选择。

**投票与平均概率可能给出不同结果**。如果三棵树给出的故障概率为 0.9、0.4 和 0.4，三棵中有两棵投票给正常，而平均值 0.567 指向故障。取平均还会使估计值远离 0 和 1，因为只有所有树一致时才能到达两端。把这些数值当作概率使用之前，应在留出数据上检查[校准情况](/zh/ai/evaluation-metrics-decision-thresholds-and-probability-calibration/)。

**数百棵较深的树带来运行成本**。每次预测要走 `B` 条路径，模型要存储每个节点。延迟或内存受限时，可绘制验证误差随 `B` 变化的曲线，在曲线变平处停止。如果规则必须供人阅读，误差较高的剪枝树可能仍是更好的选择。

**高风险用途不能只凭 OOB 得分**。信贷或医疗模型需要与部署环境一致的独立测试集、各相关群体的误差报告以及校准检查。应由具备资质的人员复核不确定的个案，他们也应有权推翻模型的决定。

## 参考文献

**已查阅**

- Breiman（1996），[Bagging Predictors](https://doi.org/10.1007/BF00058655)，Machine Learning 24(2)，123–140。查阅的是 1994 年技术报告版本。
- Breiman（2001），[Random Forests](https://doi.org/10.1023/A:1010933404324)，Machine Learning 45(1)，5–32。查阅的是 2001 年 1 月的手稿版本。
- scikit-learn 开发者，[Ensembles](https://scikit-learn.org/stable/modules/ensemble.html) 与 [RandomForestRegressor](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestRegressor.html)。
- R 包 [randomForest](https://search.r-project.org/CRAN/refmans/randomForest/html/randomForest.html)，参考手册。

**延伸阅读**

- Hastie、Tibshirani 和 Friedman（2009），[The Elements of Statistical Learning](https://hastie.su.domains/ElemStatLearn/)，第二版，第 8.7 节与第 15 章。

## 要点

- 一个 Bootstrap 样本约遗漏 36.8% 的不同样本，这些样本可以用来检验没有见过它们的那棵树。
- `B` 棵树取平均后的方差为 `ρσ² + (1 − ρ)σ²/B`，所以增加树的数量无法使它低于 `ρσ²`。
- 随机森林在每个节点抽取 `m` 个候选特征来降低 `ρ`，`m` 过小会增加偏差。
- OOB 误差需要足够多的树和相互独立的样本，如果用它调优，就需要单独的测试集。
- 回归森林的预测无法超出训练目标值的范围。

## 练习

1. 在某个固定输入处，Bagging 集成中的树具有 `σ² = 4` 和 `ρ = 0.5`。计算 `B = 25` 和 `B → ∞` 时的集成方差。采用较小的 `m` 后，数值变为 `σ² = 4.4` 和 `ρ = 0.3`，偏差的平方增加 0.5。判断这一改动在 `B = 25` 时是否降低期望误差。
2. 一个目标值为 10 的样本在树 1 到树 5 中分别被抽到 1、0、2、0、0 次。五棵树的预测依次为 9、13、10、12 和 8。计算它的 OOB 预测与平方误差，再用全部五棵树重复计算。接着假设数据集为每个电池组保存八行几乎相同的记录。解释 OOB 误差会发生什么变化，以及如何修正这一过程。
3. 一位同事为每棵树从 18 个特征中一次性抽取 `m = 6` 个，并在该树的所有节点上沿用这一子集。有一个通道承载了大部分信号。计算预期有多大比例的树始终用不到它，并预测这对偏差的影响。这位同事随后把正确构建的森林用于 55 °C 的电池组，但训练数据止于 40 °C，而且损失随温度上升。描述你预期的误差，并给出一项能发现该问题的检查。

### 参考解答思路

1. `B = 25` 时方差为 `0.5 × 4 + 0.5 × 4/25 = 2.08`，极限为 2.00。改动之后方差为 `0.3 × 4.4 + 0.7 × 4.4/25 = 1.4432`。加上增加的偏差得到 1.9432，低于 2.08，所以期望误差约下降 0.14。它也低于极限 2.00，而继续增加 Bagging 树无法越过这一极限。
2. 树 2、4、5 是袋外的树。它们的均值为 `(13 + 12 + 8)/3 = 11`，平方误差为 1。全部五棵树的均值为 10.4，平方误差为 0.16，但其中两棵用这个样本训练过。每个电池组有八行相似记录时，遗漏其中一行的树几乎必然见过同一电池组的另一行，所以 OOB 误差偏低。应有放回地抽取电池组，纳入每个被抽中的电池组的全部行，并且只有当整个电池组都未被抽到时，才把它的行视为 OOB。
3. 该通道在 `1 − 6/18`，即三分之二的树中缺席。这些树在每个节点上都只能依靠较弱的通道，因此偏差增大，取平均也无法消除它。在 55 °C 处，森林返回最热区域训练损失的平均值，所以预测很可能偏低。应把每个输入温度与训练范围比较，并标出超出范围的电池组。用留出的一组最热的电池组做验证，也能发现这一误差。

取平均可以降低方差，前提是这些树平均而言已经准确。如果每棵树都过于简单，共同的误差以偏差为主，取平均会保留这种误差。下一节**Boosting 与梯度提升树**按顺序构建各棵树，让每棵新树修正之前各棵树留下的误差。
