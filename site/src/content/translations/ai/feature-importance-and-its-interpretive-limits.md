---
title: "特征重要性及其解释限制"
description: "计算树模型的特征重要性，在留出集上检验相关输入，并区分模型归因与干预所需的证据。"
lang: zh-CN
socialTitle: "特征重要性及其解释限制"
socialDescription: "比较树集成中的训练划分贡献、留出集预测损失和局部归因。"
socialImage:
  src: /images/ai/feature-importance-limits/social-zh.png
  alt: "特征重要性及其解释限制，配图说明不同证据各自能支持哪些判断。"
  width: 1200
  height: 630
draft: false
---

一家贷款机构的树集成模型把网点代码排在核实收入之前。一位分析师建议把审批临界的申请人转到其他网点。另一位建议删除核实收入，因为打乱这一列对验证误差的影响很小。网点代码有数百种取值，各网点服务的人群可能不同，模型还读入了另一份收入估计。两项建议都需要排序之外的证据。

学完本节后，你应当能够完成以下四项任务。

- 根据树的划分计算不纯度重要性，并解释分裂次数、增益和覆盖权重的排名为何不同。
- 在留出集上计算置换重要性，并诊断冗余输入造成的影响。
- 比较分组置换、条件置换和去列重训。
- 解读单条样本的 Shapley 值，并说明真实干预需要哪些证据。

## 训练时的划分贡献

一次划分带来的贡献取决于它在训练样本上使不纯度降低多少。记节点 `t` 的不纯度为 `I(t)`，例如基尼不纯度，或平方误差回归中的目标方差。记节点样本数为 `nₜ`，两个子节点为 `tₗ` 和 `tᵣ`。子节点不纯度的加权平均就是划分后剩余的不纯度。

~~~math
\begin{aligned}
\Delta I(t)&=I(t)
-\frac{n_{t_L}}{n_t}I(t_L)
-\frac{n_{t_R}}{n_t}I(t_R),\\
p(t)&=\frac{n_t}{n}.
\end{aligned}
~~~

这里的 `n` 是拟合这棵树的样本数，包含自助采样中重复抽到的样本。乘以权重 `p(t)`，可以把各节点的不纯度下降换算到整棵树的尺度。对第 `m` 棵树，𝒯ₘ 是内部节点的集合，`v(t)` 是划分特征的索引。汇总特征 `j` 的划分贡献，再对 `M` 棵树求平均，得到平均不纯度下降（MDI）。

~~~math
\begin{aligned}
\operatorname{MDI}(j)
&=\frac{1}{M}\sum_{m=1}^M
\sum_{\substack{t\in\mathcal T_m\\ v(t)=j}}
p(t)\,\Delta I(t).
\end{aligned}
~~~

取 `M = 1` 就得到单棵树的分数。未被任何节点使用的特征得零分。一些实现会在总贡献大于零时，将各特征的贡献除以总贡献。

[上一节](/zh/ai/core-ideas-behind-modern-gradient-boosting-frameworks/)推导了梯度提升中的正则化划分增益。分裂次数可能让频繁出现的小划分排名靠前，总增益则可能偏向少数对训练目标改进很大的划分。覆盖权重衡量到达划分节点的权重，例如样本数或损失二阶导数之和。靠近根节点的划分容易获得较高覆盖。对比排名前，先确认所报告的增益和覆盖权重是总和还是平均值。

一个连续噪声列有许多阈值可供搜索，容易碰巧把训练目标分开。二值列只有一个阈值。这种偏好候选划分多的列的现象称为**基数偏差**。用同一批训练样本选择划分并计算贡献，还会造成另一种偏差。较深的树会从偶然模式中累积分数，样本少的节点尤其容易出现这种情况。新样本上的表现需要另行测量。

## 打乱特征后的预测损失

固定预测器 `f̂`。先在验证集上计算损失，再打乱一列并用相同的标签重新评分。打乱保留了该列的取值，却打破了它与标签和其他列之间的配对关系。多次置换可以对不同排列求平均。Breiman 的平均准确率下降（MDA）使用袋外样本和准确率降幅。下式衡量损失增量。

~~~math
\begin{aligned}
\operatorname{PI}(j)&=\frac{1}{K}\sum_{k=1}^K [L_k(j)-L_0],\\
L_k(j)&=L\bigl(y,\hat f(X^{\pi_k(j)})\bigr),\\
L_0&=L\bigl(y,\hat f(X)\bigr).
\end{aligned}
~~~

留出特征矩阵 `X` 的形状是 `nᵥₐₗ × d`，标签向量 `y` 的长度是 `nᵥₐₗ`。上标 `πₖ(j)` 表示第 `k` 次置换只打乱第 `j` 列。损失函数 `L` 返回标量，例如均方误差（MSE），`K` 是置换次数。正分表示打乱后表现变差。训练噪声的分数可能接近零或为负。计算时应使用未参与拟合的样本，并把最终测试集留给最终评估。

若两个收入估计高度相关，打乱一列就可能将很高的核实收入与很低的估计收入配在一起。模型在样本稀少的区域作出的预测可能抬高或压低损失增量。冗余还会产生另一种影响。若集成模型使用了两个估计，保留原值的列仍能提供足够的共享信号，使任一列单独置换时的分数偏低。若模型主要依赖其中一列，贡献可能集中到那一列。

<figure>
  <img src="/images/ai/feature-importance-limits/importance-mechanisms-zh.svg" alt="训练划分贡献累加加权不纯度下降。留出集置换衡量损失变化，可能产生少见的特征组合。" width="460" height="355" loading="lazy" decoding="async">
  <figcaption>训练时的划分搜索奖励观测到的最大不纯度下降。留出集置换评估固定模型，可能使相关特征的配对偏离训练时见过的组合。</figcaption>
</figure>

### 手算两个完全相同的特征

这个演示用的训练集有八行，二值特征满足 `x₁ = x₂`。取值为 0 的四行对应目标值 0、0、2、2。取值为 1 的四行对应目标值 4、4、6、6。根节点均值为 3，四种目标值的频数相同，故方差为 (9 + 1 + 1 + 9)/4 = 5。两个子节点的均值分别为 1 和 5，方差均为 1。以 0.5 为阈值的决策树桩把全部降幅记在选中的列上。

~~~math
p(t)\,\Delta I(t)=\frac{8}{8}
\left(5-\tfrac48\cdot1-\tfrac48\cdot1\right)=4.
~~~

在同一批训练样本上拟合两棵树桩，第一棵选 `x₁`，第二棵选 `x₂`。它们对这些样本给出相同的预测，集成模型则给每一列分配 2 点 MDI。接着在另外四条验证样本上对两棵树的预测求平均。表中的一次置换（`K = 1`）交换了两组样本。

<div class="table-scroll" role="region" aria-label="置换前后的预测" tabindex="0">

| 行 | 原始 (x₁, x₂) | 目标值 | 原始预测 | 打乱 x₁ | 同时打乱两列 |
| --- | --- | --- | --- | --- | --- |
| 1 | (0, 0) | 0 | 1 | 3 | 5 |
| 2 | (0, 0) | 2 | 1 | 3 | 5 |
| 3 | (1, 1) | 4 | 5 | 3 | 1 |
| 4 | (1, 1) | 6 | 5 | 3 | 1 |

</div>

~~~math
\begin{aligned}
L_0&=(1+1+1+1)/4=1,\\
L_{\rm single}&=(9+1+1+9)/4=5,\\
L_{\rm group}&=(25+9+9+25)/4=17.
\end{aligned}
~~~

打乱一列使 MSE 增加 4。用同样的交换方式打乱 `x₂`，增量相同。把两列一起打乱，增量为 16。单列置换会产生 (1, 0) 这样训练时未出现的组合，两棵树桩各给出不同的预测，再由集成模型求平均。分组置换保持两列相等，同时破坏两列共同携带的信号与标签的配对。分别扰动所得的损失增量相加，未必等于联合扰动的损失增量。

### 合成数据上的 NumPy 实验

这个实验检验训练划分贡献是否偏向高基数噪声，以及联合打乱相关列能否显示共享信号。四列分别是二值信号、对同一潜变量的两次含噪测量，以及独立的连续噪声。目标值由二值信号、潜变量和独立误差构成。独立生成样本后，划分为 480 条训练样本和 5,000 条验证样本。

120 棵树均用自助样本训练，深度至多为 8，每个叶节点至少有 3 条样本。二值信号和噪声可在每个节点参与划分。两列代理特征轮流进入各棵树的候选集合，使集成模型能使用两种测量。划分搜索用平方误差总和的下降给阈值排序。父节点误差扣去子节点内部误差后，剩下的是子节点均值相对父节点均值的平方偏差，按各子节点样本数加权。记两侧样本数为 `nₗ` 和 `nᵣ`，均值为 `ȳₗ` 和 `ȳᵣ`，代入父节点均值 `ȳₜ = (nₗȳₗ + nᵣȳᵣ)/nₜ`。

~~~math
\begin{aligned}
n_t\Delta I(t)
&=n_L(\bar y_L-\bar y_t)^2
+n_R(\bar y_R-\bar y_t)^2\\
&=\frac{n_L n_R}{n_t}(\bar y_L-\bar y_R)^2.
\end{aligned}
~~~

将误差下降量除以自助样本总数，就得到该节点的 MDI 贡献。代码只需要 Python 和 NumPy。基线是原始验证集的 MSE，16 次置换均由同一批拟合好的树评分。

~~~python
import numpy as np


def grow(X, y, depth, importance, root_size, features):
    # 叶节点保存均值，分支保存划分条件及两个子节点。
    leaf = float(y.mean())
    if depth == 0 or len(y) < 6:
        return leaf

    best_gain, best_split = 0.0, None
    for j in features:
        order = np.argsort(X[:, j], kind="stable")
        x, target = X[order, j], y[order]
        cuts = np.flatnonzero(x[:-1] < x[1:]) + 1
        cuts = cuts[(cuts >= 3) & (cuts <= len(y) - 3)]
        if cuts.size == 0:
            continue
        # 前缀和可求每个有效阈值对应的两个子节点的均值。
        sums = np.cumsum(target)
        left_mean = sums[cuts - 1] / cuts
        right_mean = (sums[-1] - sums[cuts - 1]) / (len(y) - cuts)
        gains = cuts * (len(y) - cuts) / len(y) * (left_mean - right_mean)**2
        k = np.argmax(gains)
        if gains[k] > best_gain:
            cut = cuts[k]
            best_gain = gains[k]
            best_split = j, (x[cut - 1] + x[cut]) / 2

    if best_split is None:
        return leaf
    j, threshold = best_split
    left = X[:, j] < threshold
    importance[j] += best_gain / root_size
    return (j, threshold,
            grow(X[left], y[left], depth - 1, importance, root_size, features),
            grow(X[~left], y[~left], depth - 1, importance, root_size, features))


def predict(tree, X):
    if isinstance(tree, float):
        return np.full(len(X), tree)
    j, threshold, low, high = tree
    left = X[:, j] < threshold
    result = np.empty(len(X))
    result[left] = predict(low, X[left])
    result[~left] = predict(high, X[~left])
    return result


# 合成数据。X 有四列，y 是一维目标向量。
data_rng = np.random.default_rng(52)
n_train, n_val = 480, 5000
n = n_train + n_val
signal = data_rng.integers(0, 2, n)
latent, err_a, err_b, noise, error = data_rng.normal(size=(5, n))
a = np.sqrt(0.95) * latent + np.sqrt(0.05) * err_a
b = np.sqrt(0.95) * latent + np.sqrt(0.05) * err_b
X = np.column_stack((signal, a, b, noise))
y = 2.3 * (signal - 0.5) + 1.5 * latent + 3.6 * error
X_train, X_val = X[:n_train], X[n_train:]
y_train, y_val = y[:n_train], y[n_train:]

# 对训练样本做自助采样，并交替使用两列代理特征。
fit_rng = np.random.default_rng(73)
importance = np.zeros(X.shape[1])
trees = []
for m in range(120):
    rows = fit_rng.integers(0, n_train, n_train)
    features = (0, 1 + m % 2, 3)
    trees.append(grow(X_train[rows], y_train[rows], 8,
                      importance, n_train, features))
mdi = importance / len(trees)


def mse(data):
    predictions = np.mean([predict(tree, data) for tree in trees], axis=0)
    return np.mean((y_val - predictions)**2)


# 共用行排列可保持组内两列原来的配对关系。
baseline = mse(X_val)
perm_rng = np.random.default_rng(91)
permutations = [perm_rng.permutation(n_val) for _ in range(16)]
print(f"correlation {np.corrcoef(a[n_train:], b[n_train:])[0, 1]:.4f}")
print(f"baseline {baseline:.4f}")
for name, columns in [("signal", [0]), ("proxy_a", [1]), ("proxy_b", [2]),
                      ("noise", [3]), ("pair", [1, 2])]:
    changes = []
    for rows in permutations:
        shuffled = X_val.copy()
        shuffled[:, columns] = X_val[rows][:, columns]
        changes.append(mse(shuffled) - baseline)
    score = f"{mdi[columns[0]]:.4f}" if len(columns) == 1 else "-"
    print(f"{name} {score} {np.mean(changes):.4f} {np.std(changes, ddof=1):.4f}")
~~~

本机用 Python 3.11.4 和 NumPy 2.0.2 测得两列代理的相关系数为 0.9515，基线 MSE 为 14.1324。表中列出原始 MDI，以及多次置换所得验证 MSE 增量的均值与样本标准差。这些标准差描述的是同一批留出样本上的置换波动。

<div class="table-scroll" role="region" aria-label="重要性实测结果与置换波动" tabindex="0">

| 置换对象 | 原始 MDI | ΔMSE 均值 | ΔMSE 标准差 |
| --- | --- | --- | --- |
| 二值信号 | 1.1745 | 2.6799 | 0.1225 |
| 代理 A | 2.9582 | 0.8747 | 0.1006 |
| 代理 B | 3.2451 | 0.9567 | 0.0956 |
| 连续噪声 | 3.3570 | 0.0263 | 0.0733 |
| 两列代理 | — | 4.2284 | 0.1733 |

</div>

<figure>
  <img src="/images/ai/feature-importance-limits/numpy-results-zh.svg" alt="连续噪声的原始 MDI 最高，验证分数接近零。两列代理联合置换时验证损失增量最大。" width="460" height="545" loading="lazy" decoding="async">
  <figcaption>合成数据上的本机实测。两个子图分别显示训练不纯度贡献和验证损失变化，刻度各自独立。联合置换对两列代理使用相同的行排列。</figcaption>
</figure>

噪声得到最高的训练划分贡献，打乱后验证 MSE 平均增加 0.0263，相对于基线接近零。两列代理一起打乱时的分数是 4.2284，高于任一代理单独打乱的分数。这个分数衡量在当前扰动方式下，集成模型对两列共享信息的依赖。更换特征分配方式或样本，排名可能改变。

## 其他扰动方法和局部归因

**分组置换**用同一个行排列打乱一组列。它保留组内关系，但可能破坏该组与组外列的关系。**条件置换**在其余输入给定的条件下抽取替换值，例如在另一份收入估计的窄区间内打乱。它衡量在考虑替代特征后，这一列还提供多少信号。结果取决于抽样方式能否保留相关依赖。对于完全重复的两列，按正确的条件分布抽取仍会得到原值，因此即使这两列合在一起有预测价值，条件置换分数也为零。

**去列重训重要性**先移除一列再重新拟合整个流程，然后在同一批留出样本上比较删列前后的损失。两次拟合遵循相同的训练和调参方案。评估用的是真实特征组合，因此避开了置换生成的人工配对。重训成本更高，替代特征也可能补上被移除的信号。移除整个相关特征组回答的是另一种删列问题。

全局损失分数概括一批样本。局部归因把一条样本的模型输出与参考输出之差分配给各特征。对 `ℝᵈ` 中的输入 `x`，将集合 `S` 中的特征固定为当前样本的取值，并按指定规则对其余特征取平均，所得模型输出的期望记为 `vₓ(S)`。令 `D` 为全部 `d` 个特征的索引集合。特征 `j` 的 Shapley 值为

~~~math
\begin{aligned}
\phi_j(x)
&=\sum_{S\subseteq D\setminus\{j\}}
\frac{|S|!\,(d-|S|-1)!}{d!}\\[-2pt]
&\qquad\cdot[v_x(S\cup\{j\})-v_x(S)].
\end{aligned}
~~~

阶乘权重表示，在特征的所有排列中，恰好由 `S` 中的特征排在 `j` 前面的比例。方括号是已有该集合时加入 `j` 带来的预测贡献。对任一完整排列，依次累加这些差值，中间项会逐一抵消。对排列求平均后总和仍相同，这就是相对于所选背景期望输出的**效率性**。

~~~math
\begin{aligned}
\sum_{j=1}^d\phi_j(x)
&=v_x(D)-v_x(\varnothing)\\
&=\hat f(x)-\mathbb E[\hat f(X)].
\end{aligned}
~~~

这里期望中的 `X` 指从参考背景中抽取的一条随机样本。对称性规定，如果两个特征在所有相关特征集合中的边际贡献相同，就应分得相同的贡献。哑特征性规定，如果一个特征加入任何集合都不改变集合的值，它的归因为零。这些性质均针对所选的 `vₓ`。观察条件期望可能给树中未出现的特征分配贡献，因为它的取值有助于预测其他特征。

**TreeSHAP** 沿树的划分路径汇总特征集合的权重，可在多项式时间内对支持的定义精确计算归因。干预式 TreeSHAP 固定已知坐标，将其余坐标按背景样本取平均，从而打破两组坐标之间的依赖。观察式条件期望则在已知坐标给定的条件下对其余坐标取平均。依赖树路径的 TreeSHAP 使用分支中记录的训练权重，所得结果可能与完整的观察式条件期望不同。报告时应说明输出尺度和背景规则，改变任一项都可能改变带符号的贡献。这些贡献分解的是模型预测，无法识别现实干预对结果的影响。

## 解读和决策所需的证据

图中的四个层次各自回答一个问题。要可靠地解读留出集上的损失变化，需要有代表性的验证人群和含义明确的扰动。局部归因需要参考值和输出尺度。要评估拟议行动，需要由研究设计识别改变输入或政策会怎样影响结果。

<figure>
  <img src="/images/ai/feature-importance-limits/interpretive-boundaries-zh.svg" alt="四行依次列出训练拟合、留出集预测贡献、单样本归因、现实干预所需的条件和可能的误读。" width="460" height="510" loading="lazy" decoding="async">
  <figcaption>每个问题需要各自的证据。扰动模型输入或为其分配归因，不会改变现实中的数据生成过程。</figcaption>
</figure>

**预测与因果。** 网点代码可能标记了网点服务的人群，因此可以预测违约。只改记录中的代码，借款人的还款能力未必会变。高分可以为审计提供线索，也可以引出对网点政策的假设。评估这项政策需要明确干预方案，并采用可信的实验或因果识别策略。

**对拟合模型的依赖。** 两个树集成模型可以取得近乎相同的验证损失，却分别依赖不同的收入代理变量。Breiman 所说的**罗生门效应**描述了多个表现相同或接近的模型并存的现象。把排序视为预测问题的稳定属性前，应比较多种合理的拟合结果。

**方向、阈值与交互。** 单个分数无法表明输入增大时预测是否上升、跨过阈值后影响是否变化，以及这种影响是否取决于另一项输入。两个独立且取值均衡的二值输入构成异或目标时，任一个输入单独与目标都无关联。学到交互的模型可能给两列较高的置换分数，而在根节点增益为零时停止的贪心树可能漏掉两列。若怀疑存在联合模式，可查看带符号的局部贡献分布、有数据覆盖的部分依赖区间，或两个特征的联合图。

**人群与采样。** 不同月份或子群的排名和预测表现可能不同。报告多次置换的均值和波动范围，并分别评估采样与重训带来的变化。在信贷、招聘和医疗场景中，重要性排序可用于审计、错误分析和提出假设。影响重大的决策需要人工审核和针对应用领域的验证。排名无法证明合规。

<div class="table-scroll" role="region" aria-label="特征重要性方法对比" tabindex="0">

| 方法 | 成本与数据 | 高基数噪声 | 相关列 | 方向与单样本 | 用途 |
| --- | --- | --- | --- | --- | --- |
| MDI、分裂次数、增益、覆盖权重 | 读取拟合好的树和训练统计 | 较多候选划分可能获得训练贡献 | 贡献取决于选中的划分 | 无带符号或逐样本解释 | 查看模型在哪里划分 |
| 留出集置换 | 在验证或袋外样本上逐列反复预测 | 训练划分搜索本身不产生贡献 | 替代列可能掩盖依赖，置换可能破坏依赖 | 损失变化有符号，缺少局部预测方向 | 检查固定模型的依赖 |
| 分组置换 / 去列重训 | 逐组反复预测或逐次删列重训，再在留出集上评估 | 比较留出损失，结果有采样波动 | 组内共用排列，或衡量重训后可补上的信息 | 仅有全局损失变化 | 检查共享依赖或移除代价 |
| TreeSHAP | 使用路径权重或背景样本，在树上计算逐样本归因 | 可能把贡献分配给模型拟合的噪声 | 贡献取决于集合取值规则与背景 | 相对基线的带符号局部变化 | 检查单条预测 |

</div>

审计可从有代表性的留出集基线开始。将相关特征聚类，并根据领域知识核对分组。比较单列和分组置换，在决定移除哪些特征时进行重训。判断方向和阈值时，可检查局部贡献或有数据覆盖区间的部分依赖。记录模型版本、损失、人群和扰动方式。

## 学习要点

- MDI 给训练划分分配贡献。候选阈值更多的特征可能因偶然模式而得分。
- 留出集置换衡量固定模型的损失变化。列间共享信息时，分组置换和条件置换回答不同的问题。
- Shapley 值在指定的参考值和输出尺度下分解预测。
- 不同样本和合理模型之间的一致性可以支持对模型行为的判断。因果决策需要关于干预的独立证据。

## 练习

1. 20 条训练样本中有 10 条到达某节点，节点不纯度为 0.50。左子节点有 4 条样本，不纯度为 0.25，右子节点有 6 条样本，不纯度为 0.10。求该节点给这棵树的划分特征带来的 MDI 贡献。
2. 某标识符的 MDI 排名第一，验证 PI 接近零。两个相关的收入列单独打乱时排名靠后，联合打乱却增加了验证损失。解释这两个现象，并设计一项删列前的补充检查。
3. 某贷款模型在概率尺度上给一位申请人的网点代码分配了 +0.08 的贡献。解释这个数值，并说明要判断更换网点能否改变违约风险需要哪些证据。

## 参考解答思路

1. 子节点加权不纯度为 (4/10) × 0.25 + (6/10) × 0.10 = 0.16。下降量为 0.34，乘以 10/20 后，贡献为 0.17。
2. 搜索许多阈值可能拟合标识符里的偶然模式，联合置换则同时破坏了两列共享收入信息与标签的配对。分两次试验，分别删除标识符和两个收入列，用相同流程重训，在同一批留出样本上比较损失。
3. 在所选背景下，网点代码在模型的分解中贡献上升八个百分点，其他特征也各有贡献。明确更换网点在现实中改变了哪些条件，再用可信的研究设计估计干预结果，例如在可行时采用恰当设计的随机分配。

## 参考资料

本节查阅了随机森林与 MDI 的原始定义、针对划分偏差和置换的分析，以及关于树模型归因和罗生门效应的研究。

- Breiman（2001），[随机森林](https://link.springer.com/article/10.1023/A:1010933404324)。
- Louppe 等（2013），[理解随机化树森林中的变量重要性](https://proceedings.neurips.cc/paper/2013/hash/e3796ae838835da0b6f6ea37bcf8bcb7-Abstract.html)。
- Strobl 等（2007），[随机森林变量重要性的偏差](https://doi.org/10.1186/1471-2105-8-25)。
- Strobl 等（2008），[随机森林的条件变量重要性](https://doi.org/10.1186/1471-2105-9-307)。
- Hooker、Mentch 和 Zhou（2021），[无约束置换迫使模型外推](https://doi.org/10.1007/s11222-021-10057-z)。
- Lundberg 等（2020），[树模型的可解释 AI：从局部解释到全局理解](https://doi.org/10.1038/s42256-019-0138-9)。
- Breiman（2001），[统计建模的两种文化](https://doi.org/10.1214/ss/1009213726)。

实现细节可查阅 [TreeExplainer 文档](https://shap.readthedocs.io/en/stable/generated/shap.TreeExplainer.html)。

下一节《缺失值、异常值与数据清洗》讨论输入记录的质量如何影响模型能从中学到的信息。
