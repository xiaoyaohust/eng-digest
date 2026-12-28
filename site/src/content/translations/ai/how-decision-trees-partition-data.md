---
title: "决策树如何划分数据"
description: "把阈值判断转换为特征空间中的区域，手算基尼、熵与方差增益，并用 NumPy 构建贪心决策树。"
lang: zh-CN
socialTitle: "决策树如何划分数据"
socialDescription: "把阈值判断转换为特征空间中的区域，手算基尼、熵与方差增益，并用 NumPy 构建贪心决策树。"
socialImage:
  src: /images/ai/decision-tree-partitions/social-zh.png
  alt: "决策树如何划分数据，配有被切成三个矩形的特征空间。"
  width: 1200
  height: 630
draft: false
---

设想一个电池实验室给十个电池组充电，记录温度、充电倍率以及是否出现故障。1C 的倍率表示一小时充满一个电池组。在这份合成数据中，电池组在低温或快速充电时会发生故障。

<div class="table-scroll" role="region" aria-label="十次合成的电池充电测试" tabindex="0">

| 电池组 | 温度（°C） | 充电倍率（C） | 结果 |
| --- | ---: | ---: | --- |
| 1 | 4 | 0.5 | 故障 |
| 2 | 8 | 0.9 | 故障 |
| 3 | 14 | 1.1 | 正常 |
| 4 | 18 | 1.5 | 故障 |
| 5 | 22 | 1.8 | 故障 |
| 6 | 26 | 0.6 | 正常 |
| 7 | 30 | 1.0 | 正常 |
| 8 | 34 | 0.4 | 正常 |
| 9 | 38 | 1.6 | 故障 |
| 10 | 42 | 0.8 | 正常 |

</div>

连接故障电池组 1 和 9 的线段，与连接正常电池组 3 和 6 的线段相交，因此在温度–倍率平面上，没有一条直线能分开两种结果。两次阈值判断却可以把它们分开。倍率高于 1.3 时判为故障，在其余倍率较低的充电中，温度不超过 11 °C 时判为故障。决策树从数据中学习的就是这类判断条件。

学完本节后，你应当能够完成以下四项任务。

- 把决策树转换为它所定义的区域，并从任一种形式读出预测值。
- 计算候选划分的基尼增益、熵增益与平方误差增益。
- 实现贪心阈值搜索，并说明其计算开销。
- 识别哪些数据不适合每次只看一个特征、只向前看一步的划分方式。

## 从判断条件到区域

设 `x ∈ ℝᵈ` 为特征向量，各分量为 `x₁, …, x_d`。二叉树的每个内部节点检验一个特征。对数值特征或有序特征，条件为 `x_j ≤ t`，其中 `t` 是阈值。对类别特征，条件为 `x_j ∈ S`，其中 `S` 是类别集合的一个子集。满足条件的点进入左子节点，其余的点进入右子节点。

从根节点到叶节点，一个点依次满足或不满足路径上的每个条件。对数值特征，这些条件合起来描述了一个各边与特征轴平行的盒形区域，它在某些方向上可能没有边界。每个点恰好沿一条路径前进，因此 `L` 个叶区域 `R₁, …, R_L` 覆盖整个空间且互不重叠。树在每个区域内给出一个常数预测。

~~~math
\hat f(x)=\sum_{\ell=1}^{L} c_\ell\,\mathbf 1\{x\in R_\ell\}
~~~

指示函数 `𝟏{·}` 在条件成立时为 1，否则为 0，所以求和中恰好保留一项。在回归树中，`c_ℓ` 是该区域内训练目标的均值。在分类树中，叶节点保存其训练样本的类别比例，并预测最常见的类别。这些比例也可以与[基于代价的决策阈值](/zh/ai/evaluation-metrics-decision-thresholds-and-probability-calibration/)比较。

<figure>
  <img src="/images/ai/decision-tree-partitions/partition-tree-zh.svg" alt="左图中，温度与充电倍率平面先在倍率 1.3 处切开，再在该线下方的 11 °C 处切开，得到区域 R1、R2 和 R3。右图中，对应的树先检验倍率，再检验温度，各叶节点的故障计数为 3/3、2/2 和 0/5。" width="520" height="348">
  <figcaption>图 1。每个内部节点在平面上画出一条边，每个叶节点对应一个矩形。温度条件只作用于满足倍率条件的电池组，所以它的边止于倍率 1.3。</figcaption>
</figure>

特征、阈值和树的形状相互影响，因此选择最优树属于组合优化问题。Hyafil 和 Rivest 证明，寻找识别对象所需期望检验次数最少的二叉树是 NP 完全问题，最优树问题的其他形式同样难以求解。分类与回归树方法 CART 采用**自顶向下的贪心递归二元划分**。它为当前节点选出最优的单次划分，把样本送入两个子节点，再在每个子节点内重复这一过程，不再回头修改先前的划分。

## 为划分打分

### 类别不纯度

设节点 `m` 含 `N_m` 个训练样本，样本下标组成集合 `I_m`，标签有 `K` 种取值。类别 `k` 的比例等于其计数除以节点样本数。

~~~math
p_{mk}=\frac{1}{N_m}\sum_{i\in I_m}\mathbf 1\{y_i=k\}
~~~

有用的划分会使子节点内的标签混杂程度降低。基尼不纯度 `G` 与熵 `H` 度量这种混杂程度。

~~~math
\begin{aligned}
G(m)&=\sum_{k=1}^{K}p_{mk}(1-p_{mk})\\
&=1-\sum_{k=1}^{K}p_{mk}^2\\
H(m)&=-\sum_{k=1}^{K}p_{mk}\log_2 p_{mk}
\end{aligned}
~~~

由 `Σ p_mk = 1` 可得基尼不纯度的第二种形式。从节点中有放回地抽取两个样本，平方和就是两者标签相同的概率，因此基尼不纯度是两者标签不同的概率。它也等于按节点自身的类别比例随机贴标签时的期望误分率。熵是一个标签所含的平均信息量，单位为比特，并约定 `0 log₂ 0` 等于 0。两种度量在纯节点上都为零，在各类别同样常见时达到最大。

用 `I` 表示其中任一种度量。在特征 `j` 的阈值 `t` 处划分，将 `N_L` 个样本送入子节点 `m_L`，将 `N_R` 个样本送入子节点 `m_R`。增益等于父节点不纯度减去按样本数加权的子节点平均不纯度。

~~~math
\begin{aligned}
\Delta I(m;j,t)={}&I(m)-\frac{N_L}{N_m}I(m_L)\\
&-\frac{N_R}{N_m}I(m_R)
\end{aligned}
~~~

有了权重，一个很小的纯子节点就不会压过其他位置更大的改善。采用熵时，这个量称为**信息增益**，也就是节点内判断结果与标签之间的互信息。

### 误分率为何不适合指导划分

记 `w_L = N_L / N_m`，`w_R = N_R / N_m`，并用 `p_m` 表示类别比例向量。按样本计数可知，父节点的比例等于子节点比例的加权平均。对凹函数 `I`，由 Jensen 不等式可得增益非负。

~~~math
\begin{aligned}
p_m&=w_L\,p_L+w_R\,p_R\\
I(p_m)&\ge w_L\,I(p_L)+w_R\,I(p_R)
\end{aligned}
~~~

基尼不纯度和熵都是严格凹函数，只要两个子节点的比例不同，不等号就严格成立。任何改变类别构成的划分都会得到正增益。对二分类，设 `p` 为其中一类的占比，多数表决的误分率为 `min(p, 1 − p)`。该函数在 1/2 两侧各自为线性。如果两个子节点的多数类都与父节点相同，加权平均就落在同一条直线上，增益恰好为零。

<figure>
  <img src="/images/ai/decision-tree-partitions/impurity-curves-zh.svg" alt="基尼不纯度、熵的一半和误分率随故障占比 p 变化的曲线。三者在两端为零，在中点为 0.5。把 p = 2/7 的节点划分为 0 与 1/2 两个子节点时，误分率增益为 0，基尼增益为 0.1224。" width="460" height="520">
  <figcaption>图 2。熵取一半，使三条曲线的峰值都为 0.5。下方两图中，虚线弦在父节点占比处的高度就是子节点的加权不纯度。弦与误分率曲线重合，并位于基尼曲线下方。</figcaption>
</figure>

### 回归中的平方误差

对数值目标，用节点内最优常数 `c` 的均方误差来度量该节点。

~~~math
\begin{aligned}
0&=\frac{d}{dc}\sum_{i\in I_m}(y_i-c)^2=-2\sum_{i\in I_m}(y_i-c)\\
c&=\bar y_m,\qquad
L(m)=\frac{1}{N_m}\sum_{i\in I_m}(y_i-\bar y_m)^2
\end{aligned}
~~~

这个和是 `c` 的凸二次函数，所以均值 `ȳ_m` 使它最小，`L(m)` 就是节点内目标值的方差。增益 `ΔL` 的加权形式与 `ΔI` 相同。把父节点方差分解为子节点内部的方差和子节点之间的方差，可以化简这个增益。

~~~math
\begin{aligned}
\Delta L&=w_L(\bar y_L-\bar y_m)^2\\
&\quad+w_R(\bar y_R-\bar y_m)^2\\
\bar y_L-\bar y_m&=w_R(\bar y_L-\bar y_R)\\
\bar y_R-\bar y_m&=w_L(\bar y_R-\bar y_L)\\
\Delta L&=w_Lw_R(\bar y_L-\bar y_R)^2
\end{aligned}
~~~

最后一行用到 `w_L + w_R = 1`。两个子节点的均值相距较远，且都不太小时，回归划分的得分较高。目标值为 2、3、10、11 时，从中间切开得到均值 2.5 与 10.5，增益为 `0.5 × 0.5 × 8² = 16`，父节点方差为 16.25。标签编码为 0 与 1 时，方差为 `p(1 − p)`，恰好是二分类基尼不纯度的一半，因此两种准则选出相同的划分。

<div class="table-scroll" role="region" aria-label="划分准则对照" tabindex="0">

| 准则 | 节点取值 | 任务 | 性质 | 主要局限 |
| --- | --- | --- | --- | --- |
| 基尼不纯度 | 二分类为 `2p(1 − p)` | 分类 | 严格凹，无需计算对数 | 只向前看一次划分 |
| 熵 | `−p log₂ p − (1 − p) log₂(1 − p)` | 分类 | 严格凹，在纯节点附近变化陡峭 | 只向前看一次划分 |
| 误分率 | `min(p, 1 − p)` | 报告树的误差 | 分段线性 | 许多有用的划分增益为零 |
| 均方误差 | `y` 的方差 | 回归 | 奖励均值相距较远的划分 | 离群值可能主导划分 |

</div>

## 手算电池数据

根节点含五个故障电池组和五个正常电池组，所以基尼不纯度为 0.5，熵为 1 比特，误分率为 0.5。先看倍率 1.3 处的划分。左子节点的七个电池组中有两个故障，右子节点的三个电池组全部故障。

~~~math
\begin{aligned}
G(m_L)&=1-(2/7)^2-(5/7)^2=20/49\\
\Delta G&=0.5-\tfrac{7}{10}\cdot\tfrac{20}{49}-\tfrac{3}{10}\cdot 0\\
&=0.2143\\
H(m_L)&=-\tfrac27\log_2\tfrac27-\tfrac57\log_2\tfrac57\\
&=0.8631\\
\Delta H&=1-\tfrac{7}{10}(0.8631)-\tfrac{3}{10}\cdot 0\\
&=0.3958
\end{aligned}
~~~

其他候选划分按同样方法计算。计数依次为故障数和正常数。

<div class="table-scroll" role="region" aria-label="三个根节点划分的增益" tabindex="0">

| 根节点划分 | 左侧计数 | 右侧计数 | 基尼增益 | 熵增益 | 误分率增益 |
| --- | --- | --- | ---: | ---: | ---: |
| 温度 ≤ 11 | 2, 0 | 3, 5 | 0.1250 | 0.2365 | 0.2000 |
| 温度 ≤ 24 | 4, 1 | 1, 4 | 0.1800 | 0.2781 | 0.3000 |
| 倍率 ≤ 1.3 | 2, 5 | 3, 0 | **0.2143** | **0.3958** | 0.3000 |

</div>

基尼不纯度和熵都选择倍率。后两种划分都会误判两个电池组，因此误分率给出相同得分，尽管倍率划分已经得到一个纯区域，只剩七个电池组需要继续区分。这次划分后，平面以倍率 1.3 为界分成上下两个区域。在下方区域，温度 11 分离出剩余的两个故障电池组，得到图 1 中的三个矩形。

下方节点中还有一个零增益的例子。在 28 °C 处切开，左侧有两个故障和两个正常电池组，右侧有三个正常电池组。划分前后都在七个电池组中误判两个，所以误分率增益为 0。基尼增益为 `20/49 − (4/7)(1/2) = 0.1224`，如图 2 所示。

## 搜索候选划分

对数值特征，相邻两个观测值之间的任意阈值都给出相同的训练集划分。将不同取值排序，再检验每对相邻取值的中点即可。在采用基尼不纯度或熵的分类任务中，如果一段连续样本的标签相同，搜索可以跳过这段内部的中点，因为凹性保证最优切点位于该段的端点。特征值相同而标签不同的样本必须作为一组处理。

排序之后，扫描一遍即可更新左侧计数，再用减法得到右侧计数。节点含 `n` 个样本时，对 `d` 个特征排序的开销为 `O(d n log n)`，类别数固定时扫描的开销为 `O(d n)`。同一深度的所有节点合计最多含 `N` 个样本。平衡树约有 `log₂ N` 层，因此在每个节点重新排序的总开销为 `O(d N log² N)`。只排序一次，并在子节点中保留次序，可将总开销降至 `O(d N log N)`。如果一棵树每次只分出一个样本，层数可达 `N − 1`。

含 `C` 种取值的类别特征有 `2^(C−1) − 1` 种方式分成两个非空组。对二分类或平方误差，Breiman 等人证明，按目标均值对类别排序，再检查沿该次序的 `C − 1` 个切点，就能找到最优分组。得到各类别的汇总统计后，这一步需要 `O(C log C)` 时间。标签超过两类时，这个排序结论一般不成立。

候选切点多的特征有更多机会恰好拟合噪声。每个样本取值都不同的编号是极端情形，按标签给编号分组能得到纯子节点，却不包含关于新编号的任何信息。当连续特征和二元特征都不含信号时，这种**高基数偏向**也会使搜索更常选中连续特征。

划分只依赖数值特征的次序。更换单位、对正值特征取对数等严格递增变换，不会改变可选的训练集划分及其增益，因此树不要求输入经过标准化。中点相对于数据的位置可能移动，落在两个训练取值之间的新点可能换到另一侧。对缺失值，CART 可以采用**代理分裂**，即用另一个特征上的条件尽量重现主划分的结果。其他实现会在训练时学习默认分支，或把缺失值当作单独的类别。

## 用 NumPy 测量划分结果

这个示例实验考察划分准则与深度上限如何影响两种边界上的树。实验依赖 Python 与 NumPy。脚本先核对手算结果，再从正方形 `[−1, 1]²` 中均匀抽取 2,400 个合成点，其中 400 个用于训练，2,000 个用于验证。在圆盘问题中，满足 `x₁² + x₂² < 0.5` 的点为正类。在斜线问题中，满足 `x₂ > x₁` 的点为正类。标签不含噪声。基线为最小二乘线性分类器。验证得分用于展示深度的影响，不据此选择模型。

特征矩阵的形状为 `(n, 2)`，标签为 0 或 1，所以节点的标签均值就是正类占比。每个内部节点是一个元组，保存特征索引、阈值和两棵子树。每个叶节点是一个数。

~~~python
import numpy as np


def gini(p):
    return 2 * p * (1 - p)


def entropy(p):
    q = np.stack([p, 1 - p])
    return -np.sum(q * np.log2(np.where(q > 0, q, 1)), axis=0)


def error(p):
    return np.minimum(p, 1 - p)


def split_gains(x, y, impurity):
    # 只排序一次，再用前缀和读出每个切点左侧的计数。
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    n, n_left = len(y), np.arange(1, len(y))
    left = np.cumsum(y)[:-1]
    right = y.sum() - left
    children = n_left * impurity(left / n_left)
    children += (n - n_left) * impurity(right / (n - n_left))
    distinct = x[1:] > x[:-1]
    cuts = (x[1:] + x[:-1]) / 2
    return cuts[distinct], (impurity(y.mean()) - children / n)[distinct]


def best_split(X, y, impurity):
    best = (1e-12, None, None)  # 要求增益大于舍入误差。
    for j in range(X.shape[1]):
        cuts, gains = split_gains(X[:, j], y, impurity)
        if len(cuts) and gains.max() > best[0]:
            best = (float(gains.max()), j, float(cuts[gains.argmax()]))
    return best


def grow(X, y, impurity, depth):
    if depth == 0 or y.min() == y.max():
        return float(y.mean())
    _, j, t = best_split(X, y, impurity)
    if j is None:
        return float(y.mean())
    left = X[:, j] <= t
    return (j, t, grow(X[left], y[left], impurity, depth - 1),
            grow(X[~left], y[~left], impurity, depth - 1))


def predict(tree, X):
    if isinstance(tree, float):
        return np.full(len(X), tree)
    j, t, left, right = tree
    return np.where(X[:, j] <= t, predict(left, X), predict(right, X))


def leaves(tree):
    return 1 if isinstance(tree, float) else leaves(tree[2]) + leaves(tree[3])


def accuracy(score, y):
    return np.mean((score >= 0.5) == y)


# 各列依次为温度、充电倍率和故障标签。
packs = np.array([
    [4, 0.5, 1], [8, 0.9, 1], [14, 1.1, 0], [18, 1.5, 1], [22, 1.8, 1],
    [26, 0.6, 0], [30, 1.0, 0], [34, 0.4, 0], [38, 1.6, 1], [42, 0.8, 0],
])
X, y = packs[:, :2], packs[:, 2]
slow = X[:, 1] <= 1.3
print("Cut                 Gini Entropy   Error")
for label, rows, j, t in [
    ("root: temp 11", slow | ~slow, 0, 11), ("root: temp 24", slow | ~slow, 0, 24),
    ("root: rate 1.3", slow | ~slow, 1, 1.3), ("then: temp 28", slow, 0, 28),
]:
    results = [split_gains(X[rows, j], y[rows], f) for f in (gini, entropy, error)]
    print(f"{label:16s}", *(f"{gain[np.isclose(cuts, t)][0]:7.4f}" for cuts, gain in results))
print("Tree:", grow(X, y, gini, depth=2))
changed = X.copy()
changed[8, 1] = 0.7  # 改动一条充电倍率记录。
print("Changed root:", "gain %.4f, feature %d, cut %.1f" % best_split(changed, y, gini))
corners = np.array([[0, 0], [0, 1], [1, 0], [1, 1]])
print("XOR root feature:", best_split(corners, np.array([0, 1, 1, 0]), gini)[1])

points = np.random.default_rng(42).uniform(-1, 1, size=(2400, 2))
train, valid = points[:400], points[400:]
rules = {
    "disk": lambda Z: (np.sum(Z**2, axis=1) < 0.5).astype(int),
    "diagonal": lambda Z: (Z[:, 1] > Z[:, 0]).astype(int),
}
print("Data     Model    Depth Leaves   Train   Valid")
for name, rule in rules.items():
    y_train, y_valid = rule(train), rule(valid)
    # 基线：用截距和两个特征做最小二乘拟合。
    A, B = (np.column_stack([np.ones(len(Z)), Z]) for Z in (train, valid))
    w = np.linalg.lstsq(A, y_train, rcond=None)[0]
    print(f"{name:8s} linear       -      -"
          f" {accuracy(A @ w, y_train):7.4f} {accuracy(B @ w, y_valid):7.4f}")
    for impurity in (gini, entropy):
        for depth in (2, 4, 6, 12):
            tree = grow(train, y_train, impurity, depth)
            print(f"{name:8s} {impurity.__name__:7s} {depth:6d} {leaves(tree):6d}"
                  f" {accuracy(predict(tree, train), y_train):7.4f}"
                  f" {accuracy(predict(tree, valid), y_valid):7.4f}")
~~~

以下是本机运行的输出。在打印出的树中，特征 0 为温度，特征 1 为充电倍率。

~~~text
Cut                 Gini Entropy   Error
root: temp 11     0.1250  0.2365  0.2000
root: temp 24     0.1800  0.2781  0.3000
root: rate 1.3    0.2143  0.3958  0.3000
then: temp 28     0.1224  0.2917  0.0000
Tree: (1, 1.3, (0, 11.0, 1.0, 0.0), 1.0)
Changed root: gain 0.1800, feature 0, cut 24.0
XOR root feature: None
Data     Model    Depth Leaves   Train   Valid
disk     linear       -      -  0.6275  0.6145
disk     gini         2      4  0.7800  0.7475
disk     gini         4     10  0.9650  0.9145
disk     gini         6     18  0.9900  0.9225
disk     gini        12     20  1.0000  0.9315
disk     entropy      2      4  0.7800  0.7475
disk     entropy      4     10  0.9650  0.9145
disk     entropy      6     18  0.9900  0.9210
disk     entropy     12     21  1.0000  0.9350
diagonal linear       -      -  0.9800  0.9770
diagonal gini         2      4  0.9000  0.8675
diagonal gini         4     13  0.9825  0.9345
diagonal gini         6     18  0.9975  0.9415
diagonal gini        12     19  1.0000  0.9425
diagonal entropy      2      4  0.8325  0.8275
diagonal entropy      4     11  0.9600  0.9105
diagonal entropy      6     14  0.9875  0.9315
diagonal entropy     12     17  1.0000  0.9440
~~~

<figure>
  <img src="/images/ai/decision-tree-partitions/measured-partitions-zh.svg" alt="四种实测划分。在圆盘问题上，深度为 4 时两种准则给出相同的 10 个叶节点，验证准确率为 0.9145。在斜线问题上，深度为 2 的基尼树得分为 0.8675，深度为 2 的熵树得分为 0.8275，深度为 6 的基尼树有 18 个叶节点，得分为 0.9415。" width="460" height="590">
  <figcaption>图 3。400 个训练点上拟合出的区域。橙色区域预测为正类。随着深度增加，树用水平边与竖直边组成的阶梯跟随斜线。</figcaption>
</figure>

在圆盘问题上，线性基线把每个点都预测为负类，而含十个叶节点的树围住了正类区域，验证准确率达到 0.9145。深度为 2 和 4 时，基尼不纯度与熵构建出相同的树。在斜线问题上，两者的根节点相同，随后出现差异。在右半部分，熵在 `x₂` 约为 −0.02 处切开，得到一个纯子节点，另一个子节点的正类占比为 0.51。基尼不纯度在约 0.46 处切开，两侧占比为 0.09 和 0.76。深度为 2 时，基尼树的验证得分较高，深度为 12 时，熵树略高。只凭两个合成问题上的一次抽样，无法得出两种准则的一般排名。

斜线问题还显示了**轴对齐偏置**的代价。线性模型拟合三个系数，得分为 0.9770，而树用 18 个叶节点得到 0.9415。为了解释这一差距，用 `k` 个等宽阶梯近似单位正方形的对角线。每个阶梯误判两个直角三角形，其直角边长为 `1/(2k)`，合计面积为 `1/(4k²)`。对 `k` 个阶梯求和得到 `1/(4k)`，因此误差减半需要两倍数量的阶梯。

## 判断树适用于哪些数据

贪心搜索可能漏掉需要两次划分配合才能显现的模式。在 XOR 问题中，点 (0, 0) 与 (1, 1) 的标签为 0，点 (0, 1) 与 (1, 0) 的标签为 1。任何单次切分都使两个子节点中的两类各占一半，所以根节点上的增益全部为零。脚本在此停止，尽管深度为 2 的树可以正确分类全部四个点。向前多看几步、构造新特征或允许零增益划分，都可能找出这种交互作用。

树的方差也较高。如果电池组 9 记录的倍率从 1.6 变为 0.7，电池树的根节点就从倍率 1.3 变为温度 24，其下的所有结构随之重建。在解释根节点特征的含义之前，先在自助样本上重新拟合，并统计根节点特征变化的频率。在回归中，训练范围之外的点得到外侧叶节点的常数，所以预测无法延续趋势。

<div class="table-scroll" role="region" aria-label="不同数据条件下的轴对齐树与线性模型" tabindex="0">

| 条件 | 轴对齐树 | 线性模型 | 检查方法 |
| --- | --- | --- | --- |
| 阈值只在部分区域起作用 | 可用少量叶节点表示 | 需要构造交互特征 | 比较验证得分与叶节点数 |
| 边界与特征轴斜交 | 需要许多阶梯 | 每个特征只需一个权重 | 查看拟合边界附近的错误 |
| 数值特征的单位互不相关 | 缩放后训练集划分不变 | 使用正则化时缩放有影响 | 比较缩放前后的拟合结果 |
| 目标超出训练范围 | 返回外侧叶节点的常数 | 延伸拟合出的斜率，该斜率可能有误 | 留出极端范围的数据 |

</div>

一条可读的路径描述了模型如何得出预测。它不能说明改变某个特征就会改变结果。在用树决定电池放行、信贷审批或患者分诊之前，应使用来自部署环境的数据加以验证，比较相关群体的错误率，检查样本很少的叶节点，并让具备资质的人员有权复核和推翻模型的决定。

## 参考文献

**已查阅**

- Hastie、Tibshirani 和 Friedman（2009），[The Elements of Statistical Learning](https://hastie.su.domains/ElemStatLearn/)，第二版，第 9.2 节。
- Hyafil 和 Rivest（1976），[Constructing Optimal Binary Decision Trees Is NP-Complete](https://people.csail.mit.edu/rivest/pubs/HR76.pdf)。
- scikit-learn 开发者，[Decision Trees](https://scikit-learn.org/stable/modules/tree.html)，用户指南。

**延伸阅读**

- Breiman、Friedman、Olshen 和 Stone（1984），[Classification and Regression Trees](https://doi.org/10.1201/9781315139470)。
- Quinlan（1986），[Induction of Decision Trees](https://doi.org/10.1007/BF00116251)。
- Fayyad 和 Irani（1992），[On the Handling of Continuous-Valued Attributes in Decision Tree Generation](https://doi.org/10.1007/BF00994007)。

## 要点

- 每个叶节点对应一个轴对齐区域，树在该区域内给出一个常数预测。
- 只要划分改变了类别构成，基尼不纯度和熵就给出正增益，而误分率可能让有用的划分得到零增益。
- 平方误差增益等于两个子节点的权重与其均值之差的平方的乘积。
- 排序与累计计数使每次贪心搜索保持高效，但搜索只向前看一次划分。

## 练习

1. 一个节点含四个故障和四个正常样本。划分 A 的子节点计数为 (3, 1) 与 (1, 3)。划分 B 的子节点计数为 (2, 4) 与 (2, 0)。计算两种划分的基尼增益、熵增益和误分率增益，并说明每种准则偏好哪一种划分。
2. 一位同事把所有充电倍率换成其对数，并重新拟合电池树。说明训练集划分、增益和数值阈值会怎样变化，并描述一个预测可能改变的新电池组。
3. 在平衡的 XOR 数据集上，一棵限制深度且要求正增益的树只返回一个叶节点，一位同事由此断定这些特征不含信息。解释这一推理的错误，并提出两种可以检验它的改动。

### 参考解答思路

1. 父节点的基尼不纯度为 0.5，熵为 1，误分率为 0.5。划分 A 的基尼增益为 `0.5 − 0.375 = 0.125`，熵增益为 `1 − 0.8113 = 0.1887`，误分率增益为 0.25。划分 B 的基尼增益为 `0.5 − (6/8)(4/9) = 0.1667`，熵增益为 `1 − (6/8)(0.9183) = 0.3113`，误分率增益为 0.25。基尼不纯度和熵偏好 B，因为它得到一个纯子节点。误分率给两者相同得分。
2. 倍率的次序不变，所以训练集划分与增益都相同。阈值变为 `ln 1.1` 与 `ln 1.5` 的中点，约为 0.2504，对应的倍率约为 1.285。一个温度高于 11 °C、倍率为 1.29 的电池组，在原来的树中判为正常，在重新拟合的树中判为故障。
3. 根节点增益为零，说明任何单次切分都不改变类别构成。两个特征合起来仍然决定标签。可以允许零增益划分并生长到深度 2，也可以把两个中心化特征的乘积作为第三个输入，然后比较验证准确率。

反复划分可以一直进行到每个叶节点都是纯的，其中包括为拟合一个错误标签而产生的叶节点。下一节**剪枝、复杂度与过拟合**将讨论如何限制树的规模，使其区域能够泛化到新数据。
