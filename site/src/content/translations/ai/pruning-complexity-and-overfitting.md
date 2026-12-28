---
title: "剪枝、复杂度与过拟合"
description: "度量树的复杂度，手算最弱环节剪枝，并用交叉验证和一倍标准误规则选择子树。"
lang: zh-CN
socialTitle: "剪枝、复杂度与过拟合"
socialDescription: "度量树的复杂度，手算最弱环节剪枝，并用交叉验证和一倍标准误规则选择子树。"
socialImage:
  src: /images/ai/pruning-complexity-overfitting/social-zh.png
  alt: "剪枝、复杂度与过拟合，配有随叶节点增多而下降的训练误差曲线和先降后升的测试误差曲线。"
  width: 1200
  height: 630
draft: false
---

设想一个电池实验室测量 240 个电池组的容量损失，每个电池组在一种温度和一种充电倍率下测试。数据为合成数据，测量噪声的标准差为 1.5 个百分点。实验室让一棵回归树持续生长，直到每个叶节点只含一个电池组。此时树有 240 个叶节点，训练误差恰好为零。

在来自同一来源的 5,000 个新电池组上，它的均方误差（MSE）为 5.050 平方百分点。剪到九个叶节点的版本，训练误差为 1.997，测试误差为 2.995。满树用狭窄的矩形圈住单个含噪测量值，并对落入其中的每个新电池组重复这份噪声。

学完本节后，你应当能够完成以下四项任务。

- 解释为什么树生长时训练误差下降，而叶节点估计变得不可靠。
- 比较停止规则与剪枝，并识别视野效应。
- 计算每个分支的有效惩罚，手工推出一列剪枝后的树。
- 用交叉验证和一倍标准误规则选择剪枝后的树，同时避免泄漏留出数据。

## 度量树的复杂度

三个量描述树的规模。叶节点数 `|T|` 是树 `T` 拟合的常数个数。深度 `d` 是各条路径上判断次数的最大值，深度为 `d` 的树最多有 `2ᵈ` 个叶节点。最小叶节点样本数说明一个预测最少可以由多少证据支持。

### 小叶节点给出含噪的估计

考虑含 `N_ℓ` 个训练样本的叶节点 `ℓ`。假设它的区域在观测目标值之前就已固定，区域内每个目标值等于共同均值 `μ_ℓ` 加上方差为 `σ²` 的独立噪声。叶节点以样本均值 `ȳ_ℓ` 作为预测。来自同一区域的新目标值 `Y` 带有自己的独立噪声。

~~~math
\begin{aligned}
\operatorname{Var}(\bar y_\ell)
&=\frac{1}{N_\ell^2}\sum_{i\in I_\ell}\sigma^2
=\frac{\sigma^2}{N_\ell}\\
\mathbb E\big[(Y-\bar y_\ell)^2\big]
&=\sigma^2+\frac{\sigma^2}{N_\ell}
\end{aligned}
~~~

其中 `I_ℓ` 是叶节点内样本下标的集合。期望误差的第一项是任何模型都无法消除的噪声。第二项是估计的方差，随着叶节点变小按 `1/N_ℓ` 增长。只含一个样本的叶节点使误差加倍，在电池数据中从 2.25 变为 4.5。在分类中，同样的假设下，类别占比的估计值 `p` 的方差为 `p(1 − p)/N_ℓ`。

大叶节点的弱点正好相反。它们对目标值不同的位置取平均，因而增加偏差。所以，让树生长就是在[偏差与方差](/zh/ai/bias-variance-and-model-complexity/)之间做交换。对实际的树来说，上面的公式偏乐观，因为贪心搜索会用含噪的目标值来选择区域。

### 训练误差总是偏向继续划分

在本节中，`t` 表示节点，`R` 表示训练误差。对回归树，用节点内的平方误差除以根节点的样本数 `N`。树的误差等于其叶节点集合上的误差之和。

~~~math
\begin{aligned}
R(t)&=\frac1N\sum_{i\in I_t}(y_i-\bar y_t)^2\\
R(T)&=\sum_{\ell\in\tilde T}R(\ell),\qquad |T|=|\tilde T|
\end{aligned}
~~~

按这种缩放方式，`R(T)` 就是训练 MSE。上一节已经说明，子节点权重为 `w_L` 与 `w_R` 的划分使节点内方差降低 `w_L w_R (ȳ_L − ȳ_R)²`，这个量不会为负。因此合法的划分不会使 `R(T)` 上升，只要两个子节点的均值不同，`R(T)` 就会下降。目标值含噪时，两个均值几乎总是不同。只看训练误差，总会选中可得到的最大的树。

<figure>
  <img src="/images/ai/pruning-complexity-overfitting/complexity-curve-zh.svg" alt="训练 MSE 与测试 MSE 随叶节点数变化的曲线，横轴为对数刻度。训练误差从 1 个叶节点时的 12.99 降到 240 个叶节点时的 0。测试误差从 11.63 降到 5 个叶节点时的 2.88，再升到 240 个叶节点时的 5.05。" width="460" height="420">
  <figcaption>图 1。由同一棵满树得到的各棵剪枝树的实测误差。测试误差在五个叶节点处最低，底色只作大致提示。测试曲线用于在合成数据上做诊断，没有参与树的选择。</figcaption>
</figure>

## 提前停止生长

**预剪枝**在停止规则生效时拒绝划分。名称沿用 scikit-learn。

- `max_depth` 限制一条路径上的判断次数。
- `min_samples_split` 设定允许继续划分的最小节点。
- `min_samples_leaf` 拒绝使子节点样本过少的划分。
- `min_impurity_decrease` 要求每次划分至少使 `R(T)` 降低 `δ`。
- `max_leaf_nodes` 限定叶节点总数，并优先展开收益最大的节点。

被舍弃的分支从未构建，所以这些规则节省计算。它们的阈值是超参数，需要验证数据来选定。

最小增益规则在看到一次划分能带来什么后续划分之前，就对它作出判断。取四个点，(0, 0) 与 (1, 1) 的标签为 0，(0, 1) 与 (1, 0) 的标签为 1。根节点的 `R(t) = 0.25`。任何第一次切分都使两个子节点中 0 和 1 各占一半，增益为 0，所以任意 `δ > 0` 都让树停在根节点。第二层划分却可以把误差降为零。这种失败称为**视野效应**，意思是搜索看不到下一步之外的情况。在这个例子中，深度上限 2 允许完成两层划分，但它给特征空间的每个部分分配相同的深度，其中有些部分只需要一次判断。

## 先生长，再移除分支

**后剪枝**先构建一棵大树，再把选定的分支替换为叶节点。它可以把一次划分与其下的全部内容放在一起评判。

**降低错误剪枝**由 Quinlan 描述，它单独留出一个剪枝集。按常见的自底向上形式，它在访问完后代节点之后访问每个内部节点，如果剪枝集上的误差没有上升，就把该分支替换为叶节点。这种方法使一部分数据无法用于生长，而在小数据集中，到达某个分支的剪枝样本可能只有几个。

### 为每个叶节点收费

**最小代价-复杂度剪枝**由 Breiman 等人为 CART 提出，它用训练样本得到一份简短的候选树列表，再由留出数据从列表中选择。目标函数为规模加上惩罚。

~~~math
R_\alpha(T)=R(T)+\alpha|T|
~~~

系数 `α ≥ 0` 是一个叶节点的价格，单位与 `R` 相同。`α = 0` 时，规模不收费。候选树是把满树的若干分支坍缩后得到的子树，因此它们都保留同一个根节点。

设 `T_t` 是以内部节点 `t` 为根的分支，`{t}` 是用来替换它的单个叶节点。树的其余部分对两种方案的贡献相同，所以只需比较这一部分。满足以下条件时，坍缩至少与保留一样好。

~~~math
\begin{aligned}
R_\alpha(\{t\})&\le R_\alpha(T_t)\\
R(t)+\alpha&\le R(T_t)+\alpha|T_t|\\
R(t)-R(T_t)&\le \alpha\,(|T_t|-1)\\
\alpha&\ge g(t)=\frac{R(t)-R(T_t)}{|T_t|-1}
\end{aligned}
~~~

内部节点满足 `|T_t| ≥ 2`，所以除法有效，不等号方向不变。分子是整个分支消除的训练误差，分母是它增加的叶节点数。因此，**有效惩罚** `g(t)` 是每个额外叶节点平均带来的误差下降量。在四个点的例子中，根节点的 `g(t) = (0.25 − 0)/(4 − 1) = 0.0833`。它的第一次划分没有增益，但只要 `α` 低于 0.0833，这个分支就会保留。

### 移除最弱环节

`α` 逐渐增大时，`g(t)` 最小的节点最先出现分支收益抵不上价格的情况。**最弱环节剪枝**重复同一个步骤。

1. 从满树开始，坍缩所有 `g(t) = 0` 的分支，把结果记为 `T₀`，并令 `α₀ = 0`。
2. 对所有剩余的内部节点计算 `g(t)`。
3. 把下一个阈值设为其中的最小值，并坍缩取到该值的每个节点。
4. 重复第 2 步和第 3 步，直到只剩根节点。

每次坍缩都会改变被坍缩节点的祖先节点，所以需要重复第 2 步。被移除的分支每个叶节点的误差下降量最低。祖先节点在剩余叶节点上的平均值只会持平或上升，因此阈值递增。

~~~math
\begin{gathered}
T_0\supset T_1\supset\cdots\supset T_m\\
0=\alpha_0<\alpha_1<\cdots<\alpha_m
\end{gathered}
~~~

Breiman 等人证明，对每个 `α ≥ 0`，使 `R_α` 最小的子树中存在唯一的最小子树，并且当 `α_k ≤ α < α_{k+1}` 时它就是 `T_k`。最后一棵树只有一个叶节点，对应所有 `α ≥ α_m`。子树的数量可能随树的规模呈指数增长，但只需检查这份嵌套列表。这一保证针对的是训练误差加惩罚，范围限于同一棵贪心树的子树。它没有直接说明新数据上的误差。

## 手工剪枝一棵小树

十个合成的电池组分别在 5、10、…、50 °C 下测试。它们的容量损失依次为 7、5、1、3、3、5、9、11、12 和 14，单位为百分点。每个叶节点至少含两个电池组的贪心树有四个内部节点和五个叶节点。每个叶节点含两个相差 2 的目标值，所以平方误差为 2，`R` 为 2/10 = 0.2。表中最后四列依次为 `R(t)`、`R(T_t)`、`|T_t|` 和 `g(t)`。

<div class="table-scroll" role="region" aria-label="小型满树的分支统计" tabindex="0">

| 节点 | 判断条件 | 电池组数 | 节点误差 | 分支误差 | 叶节点数 | 有效惩罚 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `t₁` | 温度 ≤ 32.5 | 10 | 17.0 | 1.0 | 5 | 4.0 |
| `t₂` | 温度 ≤ 12.5 | 6 | 2.2 | 0.6 | 3 | 0.8 |
| `t₃` | 温度 ≤ 22.5 | 4 | 0.8 | 0.4 | 2 | **0.4** |
| `t₄` | 温度 ≤ 42.5 | 4 | 1.3 | 0.4 | 2 | 0.9 |

</div>

节点 `t₂` 是根节点的左子节点，`t₃` 是 `t₂` 的子节点，`t₄` 是根节点的右子节点。对 `t₂`，六个目标值的均值为 4，总平方误差为 22，所以 `R(t₂) = 2.2`。它的三个叶节点合计贡献 0.6，因此 `g(t₂) = (2.2 − 0.6)/(3 − 1) = 0.8`。

最弱环节是 `t₃`。坍缩它得到含四个叶节点的 `T₁`。它原有的叶节点合计贡献 0.4，现在它作为叶节点贡献 0.8。两个祖先节点都要更新。

~~~math
\begin{aligned}
\alpha_1&=g(t_3)=0.4\\
g(t_2)&=\frac{2.2-(0.2+0.8)}{2-1}=1.2\\
g(t_1)&=\frac{17-1.4}{4-1}=5.2\\
\alpha_2&=g(t_4)=0.9
\end{aligned}
~~~

开始时，`t₂` 的值小于 `t₄`。现在 `t₄` 成为最弱环节。坍缩它得到含三个叶节点的 `T₂`，`R(T₂) = 2.3`。随后，剪枝过程在 `α₃ = 1.2` 处移除 `t₂`，在 `α₄ = (17 − 3.5)/(2 − 1) = 13.5` 处坍缩根节点。

<figure>
  <img src="/images/ai/pruning-complexity-overfitting/weakest-link-zh.svg" alt="三棵树。T0 有五个叶节点，节点 t3 最弱，值为 0.4。T1 有四个叶节点，t2 已升到 1.2，节点 t4 最弱，值为 0.9。T2 有三个叶节点，节点 t2 最弱，值为 1.2。" width="460" height="574">
  <figcaption>图 2。前两次坍缩。内部节点中的数字是其当前的有效惩罚，叶节点中的数字是平均损失，橙色节点是最弱环节。坍缩 t₃ 使其父节点 t₂ 的值从 0.8 升到 1.2。</figcaption>
</figure>

在 `α = 1` 处直接核对，`T₀` 到 `T₄` 的代价依次为 6.0、5.4、5.3、5.5 和 18.0。因为 0.9 ≤ 1 < 1.2，最小值对应 `T₂`。

## 用留出数据选择惩罚

训练误差无法在候选树之间作出选择，因为它在 `α = 0` 处最小。应在训练样本上使用[交叉验证](/zh/ai/cross-validation-and-hyperparameter-search/)。

1. 用全部 `N` 个训练样本生长并剪枝一棵树。从其路径的每个区间取一个值。通常取几何平均 `√(α_k α_{k+1})`，最后一个区间取无穷大。
2. 对 `K` 折中的每一折，用其余各折生长并剪枝一棵新树，再在留出的那一折上对每个候选 `α` 评分。
3. 在每个 `α` 处对各折误差取平均，选定一个值，并用它从第 1 步的路径中选出子树。

`R` 已除以根节点的样本数，所以同一个 `α` 对全部样本和较小的各折训练样本具有可比的含义。设 `e_k(α)` 为第 `k` 折上的 MSE，各折大小相同。

~~~math
\begin{aligned}
\widehat{\mathrm{Err}}(\alpha)
&=\frac1K\sum_{k=1}^{K}e_k(\alpha)\\
s^2(\alpha)
&=\frac{1}{K-1}\sum_{k=1}^{K}
\big(e_k(\alpha)-\widehat{\mathrm{Err}}(\alpha)\big)^2\\
\mathrm{SE}(\alpha)&=\frac{s(\alpha)}{\sqrt K}
\end{aligned}
~~~

曲线在最小值附近往往很平，因此重新分配各折样本就可能使最小点处的 `α` 移动很远。**一倍标准误规则**（1-SE）接受误差与最小值相差不超过一倍标准误的所有候选值，并从中选出最大的 `α`。

~~~math
\widehat{\mathrm{Err}}(\alpha)\le
\widehat{\mathrm{Err}}_{\min}+\mathrm{SE}_{\min}
~~~

其中 `SE_min` 是最小点处 `α` 的标准误。结果是得分接近最优的最小的树。各折误差共用训练样本，彼此相关，所以标准误是近似值，这条规则是一种惯例。折数较少或噪声较大时，它可能导致欠拟合。

第 2 步必须重新生长每棵树。如果把全部数据上生长的树剪枝后拿到某一折上评分，该折的目标值早已影响了树的划分。得分会偏低，这是一种[数据泄漏](/zh/ai/why-data-leakage-distorts-evaluation/)。在第 1 步中，全部数据只提供 `α` 的候选值。

## 用 NumPy 比较各种选择

这个示例实验考察剪枝能使测试误差降低多少，以及代价-复杂度剪枝（CCP）与深度上限相比表现如何。实验依赖 Python 与 NumPy。温度在 0–50 °C 上均匀分布，充电倍率在 0.2–2.0C 上均匀分布。期望损失等于 2 加上充电倍率的两倍，温度低于 12 °C 且倍率高于 1C 时再加 6，温度高于 36 °C 时再加 5。

每次运行使用 240 个训练电池组和十折划分，并在完成全部选择之后抽取 5,000 个测试电池组。基线为训练均值和满树。深度上限在相同的各折上从 0 到 8 中选出。贪心生长自顶向下进行，所以在深度 `d` 处截断满树，得到的树与设置该深度上限时生长出的树完全相同。

特征矩阵的形状为 `(n, 2)`。每个节点是一个字典，`collapse` 保存内部节点变为叶节点时的 `α`。因此，一棵带标注的树就表示整条路径，`predict` 在第一个达到价格的节点处停止。

~~~python
import numpy as np


def grow(X, y, min_leaf=1, total=None):
    total = total or len(y)
    n, mean, n_left = len(y), y.mean(), np.arange(1, len(y))
    # "risk" 即 R(t)，等于节点内的平方误差除以根节点样本数。
    node = {"mean": mean, "risk": np.sum((y - mean) ** 2) / total}
    best = (-1.0, None, None)
    for j in range(X.shape[1]):
        order = np.argsort(X[:, j], kind="stable")
        x, shift = X[order, j], np.cumsum(y[order] - mean)[:-1]
        gain = shift**2 * n / (n_left * (n - n_left))
        gain[(x[1:] == x[:-1]) | (np.minimum(n_left, n - n_left) < min_leaf)] = -1
        if len(gain) and gain.max() > best[0]:
            k = gain.argmax()
            best = (gain[k], j, (x[k] + x[k + 1]) / 2)
    if y.min() < y.max() and best[1] is not None:  # 允许零增益划分。
        _, j, cut = best
        left = X[:, j] <= cut
        node.update(feature=j, cut=cut, collapse=np.inf, children=[
            grow(X[side], y[side], min_leaf, total) for side in (left, ~left)])
    return node


def collect_links(node, links):
    # 返回 R(T_t) 与 |T_t|，并记录每个尚存分支的 g(t)。
    if node.get("collapse", 0) < np.inf:
        return node["risk"], 1
    (r1, n1), (r2, n2) = (collect_links(c, links) for c in node["children"])
    links.append((max(0.0, (node["risk"] - r1 - r2) / (n1 + n2 - 1)), node))
    return r1 + r2, n1 + n2


def weakest_links(root):
    # 在每个内部节点中保存它变为叶节点时的 alpha。
    alphas = [0.0]
    while collect_links(root, links := [])[1] > 1:
        weakest = max(alphas[-1], min(g for g, _ in links))
        for g, node in links:
            if g <= weakest + 1e-12:
                node["collapse"] = weakest
        if weakest > alphas[-1]:
            alphas.append(weakest)
    return np.array(alphas)


def predict(node, X, alpha=0.0, depth=np.inf):
    if node.get("collapse", 0) <= alpha or depth == 0:
        return np.full(len(X), node["mean"])
    left = X[:, node["feature"]] <= node["cut"]
    out = np.empty(len(X))
    for side, child in zip((left, ~left), node["children"]):
        out[side] = predict(child, X[side], alpha, depth - 1)
    return out


def leaves(node, alpha=0.0, depth=np.inf):
    if node.get("collapse", 0) <= alpha or depth == 0:
        return 1
    return sum(leaves(c, alpha, depth - 1) for c in node["children"])


def mse(y, prediction):
    return np.mean((y - prediction) ** 2)


# 手算示例：十个电池组在十个温度下的容量损失。
temps = np.arange(5.0, 55.0, 5.0)[:, None]
loss = np.array([7.0, 5, 1, 3, 3, 5, 9, 11, 12, 14])
small = grow(temps, loss, min_leaf=2)
print("alpha  Leaves   R(T)")
for a in weakest_links(small):
    print(f"{a:5.2f} {leaves(small, a):7d} {mse(loss, predict(small, temps, a)):6.2f}")

corners = np.array([[0.0, 0], [0, 1], [1, 0], [1, 1]])
xor = grow(corners, np.array([0.0, 1, 1, 0]))
gain = xor["risk"] - sum(child["risk"] for child in xor["children"])
print(f"XOR root: one-step gain {gain:.4f}, collapse alpha {weakest_links(xor)[-1]:.4f}")


def draw(rng, n):
    X = rng.uniform([0, 0.2], [50, 2.0], size=(n, 2))
    temp, rate = X.T
    signal = 2 + 2 * rate + 6 * ((temp < 12) & (rate > 1)) + 5 * (temp > 36)
    return X, signal + rng.normal(0, 1.5, n)


def experiment(seed, n=240, folds=10):
    rng = np.random.default_rng(seed)
    X, y = draw(rng, n)
    full = grow(X, y)
    alphas = weakest_links(full)
    # 路径的每个区间取一个候选值，根节点对应无穷大。
    grid = np.append(np.sqrt(alphas[:-1] * alphas[1:]), np.inf)
    settings = [(a, np.inf) for a in grid] + [(0.0, d) for d in range(9)]
    fold = rng.permutation(n) % folds
    errors = np.empty((folds, len(settings)))
    for k in range(folds):
        held = fold == k
        tree = grow(X[~held], y[~held])  # 不用第 k 折，重新生长并剪枝。
        weakest_links(tree)
        errors[k] = [mse(y[held], predict(tree, X[held], *s)) for s in settings]
    cv, se = errors.mean(axis=0), errors.std(axis=0, ddof=1) / np.sqrt(folds)
    m = len(grid)
    best = int(cv[:m].argmin())
    simple = int(np.flatnonzero(cv[:m] <= cv[best] + se[best]).max())
    depth = m + int(cv[m:].argmin())
    # 完成全部选择之后才抽取测试点。
    X_test, y_test = draw(rng, 5000)
    table = [(leaves(full, *settings[i]), mse(y, predict(full, X, *settings[i])),
              cv[i], mse(y_test, predict(full, X_test, *settings[i])))
             for i in (m - 1, 0, depth, best, simple)]
    curve = {"full": full, "X": X, "y": y, "X_test": X_test, "y_test": y_test,
             "grid": grid, "cv": cv[:m], "se": se[:m], "best": best,
             "simple": simple, "depth": depth - m}
    return np.array(table), curve


names = ["Root mean", "Full tree", "Depth limit", "CCP minimum", "CCP 1-SE"]
table, curve = experiment(seed=42)
best, simple = curve["best"], curve["simple"]
print(f"\nSeed 42: depth limit {curve['depth']}, minimum CV {curve['cv'][best]:.3f}"
      f" with SE {curve['se'][best]:.3f}")
print(f"alpha minimum {curve['grid'][best]:.4f}, alpha 1-SE {curve['grid'][simple]:.4f}")
print("Model        Leaves   Train      CV    Test")
for name, row in zip(names, table):
    print(f"{name:12s} {row[0]:6.0f} {row[1]:7.3f} {row[2]:7.3f} {row[3]:7.3f}")
repeats = np.array([experiment(seed)[0] for seed in range(20)])
print("\nMean of 20 new datasets")
print("Model        Leaves   Train      CV    Test")
for name, row in zip(names, repeats.mean(axis=0)):
    print(f"{name:12s} {row[0]:6.1f} {row[1]:7.3f} {row[2]:7.3f} {row[3]:7.3f}")
test = repeats[:, :, 3]
print("CCP minimum below depth limit:", np.sum(test[:, 3] < test[:, 2]), "of 20")
print("CCP 1-SE below CCP minimum:", np.sum(test[:, 4] < test[:, 3]), "of 20")
~~~

以下是本机运行的输出。

~~~text
alpha  Leaves   R(T)
 0.00       5   1.00
 0.40       4   1.40
 0.90       3   2.30
 1.20       2   3.50
13.50       1  17.00
XOR root: one-step gain 0.0000, collapse alpha 0.0833

Seed 42: depth limit 4, minimum CV 2.866 with SE 0.332
alpha minimum 0.0956, alpha 1-SE 0.6536
Model        Leaves   Train      CV    Test
Root mean         1  12.986  13.099  11.630
Full tree       240   0.000   4.870   5.050
Depth limit      15   1.790   3.069   3.216
CCP minimum       9   1.997   2.866   2.995
CCP 1-SE          5   2.605   3.138   2.879

Mean of 20 new datasets
Model        Leaves   Train      CV    Test
Root mean       1.0  11.389  11.512  11.639
Full tree     240.0   0.000   4.883   4.899
Depth limit    10.8   2.060   3.058   3.151
CCP minimum     6.6   2.224   2.956   3.070
CCP 1-SE        5.2   2.447   3.101   3.164
CCP minimum below depth limit: 14 of 20
CCP 1-SE below CCP minimum: 4 of 20
~~~

<figure>
  <img src="/images/ai/pruning-complexity-overfitting/cv-one-se-zh.svg" alt="十折交叉验证 MSE 及一倍标准误的误差棒随 alpha 变化，横轴为对数刻度，测试 MSE 用虚线表示。最小值为 2.866，位于 alpha 0.0956，对应 9 个叶节点。一倍标准误规则选中 alpha 0.6536，得分 3.138，对应 5 个叶节点，低于上限 3.198。" width="460" height="450">
  <figcaption>图 3。种子为 42 的数据集上的交叉验证得分。误差棒向上下各延伸一倍标准误。阴影带的上沿等于最小值加一倍标准误，1-SE 规则选中带内最右侧的点。</figcaption>
</figure>

在第一个数据集上，最低得分为 2.866，标准误为 0.332，所以上限为 3.198。不超过这一上限的最大 `α` 保留五个叶节点。这棵树在倍率 1.003 处以及温度 12.363、36.105 和 36.234 处划分，接近生成数据时使用的 1、12 和 36。噪声方差 2.25 是任何模型期望测试误差的下限，这棵五叶树的测试误差为 2.879。

20 个新数据集上的平均结果需要更谨慎地解读。每种剪枝后的树都远好于满树。取最小值的 CCP 平均测试误差为 3.070，深度上限为 3.151，前者在 20 个数据集中的 14 个上更低。1-SE 规则平均保留 5.2 个叶节点，测试误差略高，为 3.164。它只在 4 个数据集上低于取最小值的方案，所以种子 42 上的好结果并不典型。这些结果只描述一种合成数据来源，换用其他数据可能得到相反的排名。

## 评判剪枝后的树

<div class="table-scroll" role="region" aria-label="限制树规模的三种方法对照" tabindex="0">

| 性质 | 预剪枝 | 降低错误剪枝 | 代价-复杂度剪枝 |
| --- | --- | --- | --- |
| 控制对象 | 深度、节点样本数或每次划分的增益 | 剪枝集上的误差 | 每个叶节点的价格 `α` |
| 数据需求 | 用验证数据选定阈值 | 单独的剪枝集 | 交叉验证或验证集 |
| 计算成本 | 每棵树的成本最低 | 一棵满树加一次遍历 | 每折一棵满树及其路径，另加一次全量拟合 |
| 视野效应 | 最小增益规则的风险高 | 低，因为分支在生长后评判 | 低，因为 `g(t)` 覆盖整个分支 |
| 适用条件 | 数据量大或内存紧张 | 样本充足 | 样本有限且需要紧凑的树 |

</div>

**剪枝只能做减法**。每个候选都是同一棵贪心树的子树。如果根节点的划分较差，所有叶节点多于一个的候选都包含它。在重采样数据上重新拟合，可以看出顶部的划分是否稳定。

**在分类中，误差度量的选择会影响结果**。树通常用基尼不纯度或熵来生长。剪枝时，`R(t)` 的传统选择是误分率，它与正确贴标签的目标一致。误分率会产生许多并列，还会移除各叶节点预测类别相同但概率不同的分支。scikit-learn 采用的加权不纯度则会计入这些差异。如果要把叶节点占比当作概率使用，应优先选择加权不纯度，再检查其[校准情况](/zh/ai/evaluation-metrics-decision-thresholds-and-probability-calibration/)。

**小树仍然需要复核**。在医疗分诊或信贷审批中，简化后的树可能把一个小群体并入行为不同的大群体。应在未动用过的测试集上对最终的树评估一次，报告每个相关群体的误差，并比较各次重采样选出的规则。规则应由具备资质的人员批准，他们也应有权推翻单项决定。

## 参考文献

**已查阅**

- scikit-learn 开发者，[Decision Trees](https://scikit-learn.org/stable/modules/tree.html)，用户指南，最小代价-复杂度剪枝一节。
- Therneau 和 Atkinson（2026），[An Introduction to Recursive Partitioning Using the RPART Routines](https://cran.r-project.org/web/packages/rpart/vignettes/longintro.pdf)，第 4 节。

**延伸阅读**

- Breiman、Friedman、Olshen 和 Stone（1984），[Classification and Regression Trees](https://doi.org/10.1201/9781315139470)。
- Quinlan（1987），[Simplifying Decision Trees](https://doi.org/10.1016/S0020-7373%2887%2980053-6)，International Journal of Man-Machine Studies 27(3)，221–234。
- Hastie、Tibshirani 和 Friedman（2009），[The Elements of Statistical Learning](https://hastie.su.domains/ElemStatLearn/)，第二版，第 9.2 节。

## 要点

- 合法的划分不会使训练误差上升，所以树的规模必须用留出数据来选择。
- 最小增益规则可能在有价值的第二次划分之前停止，而 `g(t)` 为整个分支评分。
- 最弱环节剪枝坍缩每个额外叶节点误差下降量最低的分支，更新其祖先节点，并得到一列嵌套的树。
- 1-SE 规则选出交叉验证得分与最优值相差不超过一倍标准误的最小的树，有时会损失少量精度。

## 练习

1. 根节点 `t₁` 的 `R(t₁) = 12.0`。它的右子节点是 `R = 3.0` 的叶节点。它的左子节点 `t₂` 的 `R(t₂) = 5.0`，并划分为一个 `R = 1.0` 的叶节点和一个 `R(t₃) = 2.0` 的节点 `t₃`。`t₃` 的两个叶节点各有 `R = 0.7`。计算完整的剪枝路径，并找出 `α = 1.5` 时的最优子树。
2. 对惩罚 `α` 的五个取值，交叉验证给出下表中的得分。指出取最小值和采用 1-SE 规则时各自的选择。一位同事建议省去各折，直接选择训练误差最低的 `α`。另一位同事建议用全部数据生长一棵树，再在每一折上为它的各个剪枝版本评分。说明每项建议的问题。

<div class="table-scroll" role="region" aria-label="练习 2 的假设交叉验证得分" tabindex="0">

| 惩罚 | 叶节点数 | 交叉验证误差 | 标准误 |
| ---: | ---: | ---: | ---: |
| 0 | 40 | 4.60 | 0.50 |
| 0.05 | 14 | 3.20 | 0.30 |
| 0.12 | 8 | 3.00 | 0.28 |
| 0.40 | 5 | 3.25 | 0.30 |
| 0.90 | 3 | 3.50 | 0.40 |

</div>

3. 一棵设置了 `min_impurity_decrease = 0.02` 的树只返回一个叶节点。在同一份数据上，采用交叉验证的代价-复杂度剪枝保留六个叶节点，验证误差低得多。指出可能的原因，并描述在满树上可以做的两项测量，用来检验你的解释。

### 参考解答思路

1. 满树有四个叶节点，`R(T₀) = 5.4`。最初 `g(t₃) = (2.0 − 1.4)/1 = 0.6`，`g(t₂) = (5.0 − 2.4)/2 = 1.3`，`g(t₁) = (12.0 − 5.4)/3 = 2.2`。在 `α₁ = 0.6` 处坍缩 `t₃`，得到 `R(T₁) = 6.0`。随后 `g(t₂) = (5.0 − 3.0)/1 = 2.0`，`g(t₁) = (12.0 − 6.0)/2 = 3.0`，所以 `t₂` 在 `α₂ = 2.0` 处坍缩，`R(T₂) = 8.0`。根节点在 `α₃ = 12.0 − 8.0 = 4.0` 处坍缩。当 `α = 1.5` 时，代价依次为 11.4、10.5、11.0 和 13.5，所以 `T₁` 最优。
2. 最小值为 3.00，位于 `α = 0.12`。上限为 3.00 + 0.28 = 3.28，所以 1-SE 规则选择 `α = 0.40`，对应五个叶节点。训练误差在 `α = 0` 处最低，因此第一项建议总是返回满树。在第二项建议中，每一折都参与选择了用来给自己评分的划分，所以误差偏低，并偏向大树。
3. 很可能是视野效应。比较根节点的单步增益与它的 `g(t)`。如果增益低于 0.02，而 `g(t)` 大得多，说明价值来自后续划分。还应记录第二层划分的增益，它们在每个子节点内应当较大。

剪枝降低了单棵树的方差，但数据的微小变化仍可能改变它顶部的划分以及其下的所有结构。下一节**Bagging 与随机森林**把在重采样数据上生长的许多棵树取平均，以降低这种方差。
