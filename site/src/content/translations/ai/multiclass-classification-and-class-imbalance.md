---
title: "多分类与类别不平衡"
description: "推导 softmax 回归及其梯度，理解准确率为何会掩盖稀有类上的失效，并用 NumPy 比较类别权重、重采样和基于代价的决策。"
lang: zh-CN
socialTitle: "多分类与类别不平衡"
socialDescription: "从零实现 softmax 回归，找出稀有案例，并避免把偏移后的输出当成真实概率。"
draft: false
---

某远程医疗服务把每份问诊表分为常规、加急或紧急。假设一批共有 1,000 位患者，其中 980 位属于常规，15 位属于加急，5 位属于紧急。一个把所有表格都标为常规的程序有 98% 的判断是对的，却漏掉了全部 20 位需要及时处理的患者。再假设该服务改为训练三个独立的是非模型，每个级别一个。对某位患者，它们分别返回 0.70、0.45 和 0.30。三者之和为 1.45，所以它们不可能是三个互斥结果的概率。

第一个问题是某些类别很少出现时如何学习和决策。第二个问题是类别多于两个时如何给出一组相互一致的概率。本节先处理第二个问题，对[逻辑回归与概率预测](/zh/ai/logistic-regression-and-probability-prediction/)加以扩展，然后回到稀有类别的问题。学完本节后，你应当能够完成以下四项任务。

- 比较一对其余、一对一和 softmax 回归，并区分多分类问题与多标签问题。
- 推导 softmax 交叉熵的梯度，并在不溢出的情况下计算它。
- 解释准确率和默认决策规则为什么会掩盖稀有类上的失效。
- 在类别权重、重采样和基于代价的决策之间做出选择，并校正前两者造成的概率偏移。

## 从两个类别到多个类别

在**多分类**问题中，每个样本恰好有 `K` 个标签中的一个，这里按照 NumPy 的习惯编号为 0 到 `K − 1`。在**多标签**问题中，多个标签可以同时成立，例如同一份表格上既有发热又有皮疹。相互独立的 sigmoid 输出适合多标签问题，因为每个输出各自回答一个问题。多分类的各个输出则应当共同分配总和为 1 的概率。

实现多分类预测的一条途径是复用二分类器。**一对其余**（One-vs-Rest，OvR）训练 `K` 个模型，每个模型把一个类别与其他所有类别分开，并预测得分最大的类别。这些模型分别训练，所以它们的得分未必处于同一尺度，概率之和也未必为 1。OvR 还会制造不平衡：有 100 个同样常见的类别时，每个模型每见到一个正例，就会见到 99 个负例。

**一对一**（One-vs-One，OvO）为每对类别训练一个模型，共 `K(K − 1)/2` 个，再由它们投票。每个模型只使用所属两个类别的行，所以训练数据更少，偏斜程度通常也更低。但是，有 100 个类别时，每次预测都要由 4,950 个模型投票。投票可能出现平局，票数也不是经过校准的概率。

**softmax 回归**又称多项逻辑回归，它走的是第二条途径。它只训练一个模型，为每个类别给出一个得分，再把所有得分转换成同一个分布。图 1 比较了这三种结构。

<figure>
  <img src="/images/ai/multiclass-imbalance/three-strategies-zh.svg" alt="共三行，每行左侧是模型结构，右侧是决策区域示意图。一对其余：三个是非模型输出 0.70、0.45 和 0.30，总和为 1.45；图中的斜线区域被多个类别同时认领，或没有类别认领。一对一：三个成对模型分别投给 0、2、1，形成平局；图中央的斜线小三角形没有胜者。Softmax：一个模型输出 0.786、0.175 和 0.039，总和为 1；三个区域交于一点，没有空隙。" width="480" height="502">
  <figcaption>图 1。K = 3 时的三种策略。右侧区域为示意图。斜线标出是非回答或投票无法给出唯一胜者的输入；OvR 通过比较得分来处理这些输入，而这些得分未必处于同一尺度。除边界上的平局外，softmax 把每个输入分配给一个区域。</figcaption>
</figure>

## softmax 回归

设 `x ∈ ℝᵈ` 为特征向量。权重矩阵 `W ∈ ℝᴷˣᵈ` 的每一行 `w_kᵀ` 对应一个类别，`b ∈ ℝᴷ` 存放偏置。得分 `z ∈ ℝᴷ` 称为 **logits**，**softmax** 函数把它们变成 `P(y = k | x)` 的估计值 `p̂_k`。

~~~math
z=Wx+b,\qquad
\hat p_k=\frac{e^{z_k}}{\sum_{j=0}^{K-1}e^{z_j}}.
~~~

每个指数都是正数，所以每个 `p̂_k` 严格介于 0 和 1 之间；各分子之和等于共同的分母，所以输出之和为 1。对任意两个类别，`log(p̂_a/p̂_b) = z_a − z_b`，它是 `x` 的线性函数。因此，任意两个类别之间的边界是一个超平面。当 `K = 2` 时，把 `p̂₁` 的分子和分母同时除以 `exp(z₁)`，得到 `1/(1 + exp(−(z₁ − z₀))) = σ(z₁ − z₀)`，这就是以 `z₁ − z₀` 为得分的二分类逻辑回归。

从每个 logit 中减去同一个常数 `c`，结果不变。

~~~math
\begin{aligned}
\operatorname{softmax}(z-c\mathbf 1)_k
&=\frac{e^{z_k-c}}{\sum_j e^{z_j-c}}\\
&=\frac{e^{-c}\,e^{z_k}}{e^{-c}\sum_j e^{z_j}}\\
&=\operatorname{softmax}(z)_k.
\end{aligned}
~~~

这种**平移不变性**带来两个结果。第一个与数值计算有关。在双精度下 `exp(1000)` 会溢出，而减去最大的 logit 之后，所有指数都不超过 0，最大的一项恰好为 1。取对数就得到稳定的 **log-sum-exp** 形式。

~~~math
\begin{gathered}
m=\max_j z_j,\\
\log\hat p_k=(z_k-m)-\log\sum_{j}e^{z_j-m}.
\end{gathered}
~~~

第二个与参数有关。给 `W` 的每一行加上同一个向量 `v`，会使每个 logit 都增加 `vᵀx`，所以有无穷多个权重矩阵给出完全相同的概率。惩罚项 `(λ/2)‖W‖²` 从中选出一个矩阵，其中 `‖W‖²` 是权重的平方和（即 Frobenius 范数的平方），在最优点处 `W` 的各行之和为零。与二分类的情形一样，当类别可分时，它还使权重保持有限。偏置不受惩罚，保留一个没有影响的共同平移量。

### 损失与梯度

把样本 `i` 的标签编码为 **one-hot** 向量 `y_i ∈ {0, 1}ᴷ`，在真实类别的位置取 1。假设各样本相互独立，平均负对数似然就是**多类交叉熵**。

~~~math
\mathcal L(W,b)=-\frac1n\sum_{i=1}^{n}\sum_{k=0}^{K-1}y_{ik}\log\hat p_{ik}.
~~~

内层求和中只有真实类别有贡献，所以每个样本的代价，是模型给它自己的标签分配的概率的负对数。为了对单个样本的损失 `ℓ_i` 求导，代入 softmax 公式，并使用 `Σ_k y_ik = 1`。

~~~math
\begin{gathered}
\ell_i=-\sum_k y_{ik}z_{ik}+\log\sum_j e^{z_{ij}},\\
\frac{\partial\ell_i}{\partial z_{ik}}=-y_{ik}+\frac{e^{z_{ik}}}{\sum_j e^{z_{ij}}}=\hat p_{ik}-y_{ik}.
\end{gathered}
~~~

由于 `z_ik = w_kᵀx_i + b_k`，根据链式法则，对权重求导时把这个残差乘以 `x_i`，对偏置求导时乘以 1。把各样本排成 `X ∈ ℝⁿˣᵈ` 以及 `P̂, Y ∈ ℝⁿˣᴷ` 的行，就得到两个梯度。

~~~math
\begin{gathered}
\nabla_W\mathcal L=\frac1n(\hat P-Y)^\top X,\\
\nabla_b\mathcal L=\frac1n\sum_{i=1}^{n}(\hat p_i-y_i).
\end{gathered}
~~~

第一个梯度的形状为 `K × d`，与 `W` 一致。这就是二分类的梯度，即预测减标签再乘以输入，只是每个类别各占一行。由于 log-sum-exp 是凸函数，而 logits 是参数的线性函数，损失关于 `(W, b)` 是凸的，所以步长合适的梯度下降会趋近全局最小值。

### 手算一个样本

取 `K = 3`，logits 为 `z = (2.0, 0.5, −1.0)`，真实类别为稀有类 `y = 2`。最大的 logit 是 `m = 2`，所以平移后的 logits 为 `(0, −1.5, −3)`。

~~~math
\begin{gathered}
e^{z-m}=(1,\ 0.2231,\ 0.0498),\\
\text{sum}=1.2729,\\
\hat p=(0.7856,\ 0.1753,\ 0.0391),\\
\ell=-\log 0.0391=3.2413,\\
\hat p-y=(0.7856,\ 0.1753,\ -0.9609).
\end{gathered}
~~~

一步梯度下降会降低前两个 logit，抬高第三个。三个梯度分量之和为零，每个样本都是如此。把类别 2 的权重设为 5，损失升至 16.2066，梯度放大为 `(3.9280, 0.8765, −4.8044)`。方向不变，而这个样本对平均值的拉力变为原来的五倍。

## 不平衡为什么使常规流程失效

开头的程序得到 98%，是因为准确率按患者计数，而几乎所有患者都属于常规。对每个类别分别度量，就能暴露这种失效。**混淆矩阵**按真实类别和预测类别统计样本数。类别 `k` 的**召回率**，是真实类别为 `k` 的样本中被预测为 `k` 的比例；它的**精确率**，是预测为 `k` 的样本中预测正确的比例。两者的调和平均数是 F1 分数，**宏平均 F1**（macro-F1）以相同的权重对各类别的 F1 求平均。全部标为常规的程序在三个类别中有两个的召回率为零。后面的章节会展开 ROC 曲线、精确率—召回率曲线、阈值调整和校准。

训练也受到影响。交叉熵给每一行相同的权重。在 `W = 0` 且 `b = 0` 处，每一行的损失都是 `log K`，所以当各类占比为 85%、12% 和 3% 时，多数类贡献了初始损失的 85% 以及梯度的大部分。规模小的稀有类提供的样本也少，这使它的权重估计不够确定。

决策规则的影响更大。设 `π_k` 为类别 `k` 在总体中的占比。根据贝叶斯公式，`P(y = k | x)` 与 `p(x | y = k)π_k` 成正比。预测概率最大的类别，即 **argmax** 规则，只有在紧急类的密度至少达到常规类的 `85/3 ≈ 28` 倍时，才会在两者中选择紧急。这条规则使错误数的期望最小，并把漏掉一次紧急情况与一次误报看成同样糟糕。因此，一个模型可以准确地估计概率，同时仍然漏掉大多数紧急患者。图 2 展示了稀有行获得更大权重时边界的移动。

<figure>
  <img src="/images/ai/multiclass-imbalance/weights-and-boundaries-zh.svg" alt="两列分别对应不加类别权重和加类别权重的训练。每行权重为 1 时，各类别占损失权重的 85%、12% 和 3%，紧急区域只覆盖高体温部分，测试集紧急类召回率为 0.442。采用反比频率权重时，每个类别各占三分之一，紧急和加急区域向常规患者密集处扩展，测试集紧急类召回率为 0.783。两个面板按心率和体温画出相同的 400 位患者。" width="480" height="440">
  <figcaption>图 2。下文完整算例中拟合的两个 softmax 模型的损失占比与决策区域。两个面板中的点是相同的 400 位合成训练患者，在各类别内随机抽取，以保持 85/12/3 的比例。</figcaption>
</figure>

## 三个可以干预的位置

### 在损失中：类别权重

**类别加权交叉熵**把每个样本的损失乘以其真实类别的权重 `α_k > 0`。

~~~math
\begin{gathered}
\mathcal L_{\text{weighted}}=-\frac1n\sum_{i=1}^{n}\alpha_{y_i}\log\hat p_{i,y_i},\\
\frac{\partial\,(\alpha_{y_i}\ell_i)}{\partial z_{ik}}=\alpha_{y_i}(\hat p_{ik}-y_{ik}).
\end{gathered}
~~~

常见的选择是反比频率权重 `α_k = n/(K n_k)`，其中 `n_k` 是类别 `k` 的训练行数。这些权重在所有行上的平均值为 1，每个类别得到的总权重相同。权重也可以根据错误的代价设定。

加权改变了模型所估计的量。固定 `x`，用 `P_k` 表示真实的 `P(y = k | x)`。在 `x` 处的期望加权损失，除去一个常数因子，就是归一化后的 `α_kP_k` 与 `p̂` 之间的交叉熵，两者相等时它最小。

~~~math
\begin{gathered}
\text{minimize}\quad-\sum_k\alpha_kP_k\log\hat p_k\\
\Rightarrow\ \hat p_k=\frac{\alpha_kP_k}{\sum_j\alpha_jP_j}\\
\propto p(x\mid y=k)\,\alpha_k\pi_k.
\end{gathered}
~~~

模型的表现，就像各类占比与 `α_kπ_k` 成正比一样。反比频率权重使每个占比都变成 `1/K`，所以占 3% 的类别被当作占 33% 的类别。召回率随之上升，稀有类的概率则被系统性地高估。对 logits 做**先验校正**可以抵消这种偏移。

~~~math
\begin{gathered}
\tilde\pi_k=\frac{\alpha_k\pi_k}{\sum_j\alpha_j\pi_j},\\
z_k^{\text{corrected}}=z_k+\log\frac{\pi_k}{\tilde\pi_k}.
\end{gathered}
~~~

对类别权重来说，这等于减去 `log α_k`，因为 softmax 会忽略剩下的常数。当模型能够表示真实概率且数据充足时，这种校正是精确的。在其他情况下它是一种近似，需要在验证数据上检验。

### 在数据中：重采样

随机**欠采样**丢弃多数类的行。训练开销降低，信息也随之损失。随机**过采样**重复少数类的行。对线性模型来说，它的作用与加权很接近，而灵活的模型可能会记住这些副本。**SMOTE** 生成合成行 `x_i + u(x_j − x_i)`，其中 `x_j` 是 `x_i` 在少数类中的一个近邻，`u` 在 `[0, 1]` 上均匀分布。在类别重叠的地方，它生成的点可能落入另一个类别。此外，插值对类别型特征没有明确含义，近邻在高维空间中提供的信息也会减少。三种方法都改变了各类占比，所以它们造成的概率偏移与加权相同。

顺序很重要。应当先划分数据，再只对训练行重采样；在交叉验证中，要在每一折内部重复这一步骤。如果先重采样，同一位患者的副本就会出现在划分的两侧，SMOTE 也会用测试患者生成训练行。这就是[《为什么数据泄漏会扭曲评估》](/zh/ai/why-data-leakage-distorts-evaluation/)中描述的泄漏。验证集和测试集保持自然的类别占比。

### 在决策中：代价

第三种方法保持训练不加权，只改变规则。设 `C(a, k)` 为真实类别是 `k` 时采取行动 `a` 的代价，选择期望代价最低的行动。

~~~math
a^\star(x)=\arg\min_a\sum_{k=0}^{K-1}C(a,k)\,\hat p(y=k\mid x).
~~~

argmax 是所有错误代价相同时的特例。代价可以改变而无需重新训练，但这条规则需要可信的概率。如果模型用权重或平衡重采样训练，应当先做先验校正。否则，稀有性会被计算两次。

## 完整算例：10,000 位合成患者

这个演示性实验使用合成数据集，包含 8,500 位常规患者、1,200 位加急患者和 300 位紧急患者。两个特征是心率和体温，从正态分布中抽取，均值为虚构，各类别的离散程度相同，在这种设定下线性 softmax 的形式是正确的。实验要回答的问题是，三种训练方法在同一测试集上的表现如何：(A) 作为基线的标准 softmax 回归，(B) 反比频率权重，(C) 在训练集内过采样。脚本还应用了代价规则。在虚构的代价矩阵中，把紧急患者当作常规处理的代价为 40，当作加急处理的代价为 10，把加急患者当作常规处理的代价为 5，一次误报的代价为 1 或 2。

划分时，每个类别取 60% 用于训练。特征的均值和标准差只由训练行计算，`λ = 0.001` 事先固定，所以不需要验证集。脚本需要 Python 3 和 NumPy，不读取任何文件。

~~~python
import numpy as np

SEED = 0
COUNTS = (8500, 1200, 300)                                   # 常规、加急、紧急：85%、12%、3%
CENTERS = np.array([[75.0, 36.8], [93.0, 37.3], [99.0, 38.1]])   # 心率和体温的均值
SPREAD = np.array([10.0, 0.5])
COST = np.array([[0.0, 5.0, 40.0],                           # COST[行动, 真实类别]
                 [1.0, 0.0, 10.0],
                 [2.0, 1.0, 0.0]])


def log_softmax(Z):
    """由形状为 (n, K) 的 logits Z 逐行计算对数概率。"""
    Z = Z - Z.max(axis=1, keepdims=True)                     # 最大的 logit 变为 0，exp 不会溢出
    return Z - np.log(np.exp(Z).sum(axis=1, keepdims=True))


def loss_and_gradient(X, y, W, b, alpha, lam):
    """加权交叉熵 + lam / 2 * ||W||^2，其中 X (n, d)、y (n,)、W (K, d)、b (K,)。"""
    rows, weight = np.arange(len(y)), alpha[y]               # 每行的权重，由真实类别决定
    log_p = log_softmax(X.dot(W.T) + b)                      # (n, K)
    loss = -np.mean(weight * log_p[rows, y]) + lam / 2 * np.sum(W ** 2)
    residual = np.exp(log_p)
    residual[rows, y] -= 1.0                                 # P - Y
    residual *= weight[:, None] / len(y)
    return loss, residual.T.dot(X) + lam * W, residual.sum(axis=0)   # 标量, (K, d), (K,)


def fit(X, y, alpha, lam=0.001, steps=1500):
    """从零开始的批量梯度下降；b 不受惩罚。"""
    W, b = np.zeros((len(alpha), X.shape[1])), np.zeros(len(alpha))
    scaled = np.column_stack([X, np.ones(len(y))]) * np.sqrt(alpha[y])[:, None]
    rate = 1.0 / (np.linalg.norm(scaled, 2) ** 2 / (2 * len(y)) + lam)   # 1 / 曲率上界
    for _ in range(steps):
        _, g_W, g_b = loss_and_gradient(X, y, W, b, alpha, lam)
        W, b = W - rate * g_W, b - rate * g_b
    return W, b


def hand_example():
    z, one_hot = np.array([[2.0, 0.5, -1.0]]), np.array([0.0, 0.0, 1.0])
    p = np.exp(log_softmax(z))[0]
    print("exp(z - m)", np.exp(z - z.max())[0].round(4), "sum", np.exp(z - z.max()).sum().round(4), "p", p.round(4))
    print(f"loss {-np.log(p[2]):.4f} grad", (p - one_hot).round(4), f"| weight 5: loss {-5 * np.log(p[2]):.4f} grad",
          (5 * (p - one_hot)).round(4))
    with np.errstate(over="ignore", invalid="ignore"):
        big = 1000.0 + z
        print("logits + 1000: naive", (np.exp(big) / np.exp(big).sum())[0], "stable", np.exp(log_softmax(big))[0].round(4))


def make_split(rng):
    """合成患者，在每个类别内按 60/40 划分，只用训练集统计量做标准化。"""
    y = np.repeat(np.arange(3), COUNTS)
    X = CENTERS[y] + SPREAD * rng.normal(size=(len(y), 2))
    shuffled = [rng.permutation(np.flatnonzero(y == k)) for k in range(3)]
    train = np.concatenate([rows[:len(rows) * 6 // 10] for rows in shuffled])
    test = np.concatenate([rows[len(rows) * 6 // 10:] for rows in shuffled])
    mean, scale = X[train].mean(axis=0), X[train].std(axis=0)
    return (X[train] - mean) / scale, y[train], (X[test] - mean) / scale, y[test], mean, scale


def train_models(X, y, rng):
    counts, equal = np.bincount(y), np.ones(3)
    alpha = len(y) / (3 * counts)                            # 反比频率；在所有行上的平均值为 1
    extra = [rng.choice(np.flatnonzero(y == k), counts.max() - counts[k]) for k in range(3)]
    over = np.concatenate([np.arange(len(y)), *extra])       # 只重复训练行
    return alpha, {"A standard": fit(X, y, equal), "B weighted": fit(X, y, alpha),
                   "C oversampled": fit(X[over], y[over], equal)}


def evaluate(p, y, action):
    confusion = np.zeros((3, 3), dtype=int)                  # 行：真实类别，列：行动
    np.add.at(confusion, (y, action), 1)
    hits, actual, chosen = confusion.diagonal(), confusion.sum(axis=1), confusion.sum(axis=0)
    return confusion, np.array([hits.sum() / len(y), *(hits / actual), hits[2] / chosen[2],
                                np.mean(2 * hits / (actual + chosen)), p[:, 2].mean(), 1000 * COST[action, y].mean()])


def experiment(rng):
    X, y, X_test, y_test, *_ = make_split(rng)
    alpha, models = train_models(X, y, rng)
    log_p = {name: log_softmax(X_test.dot(W.T) + b) for name, (W, b) in models.items()}
    log_p["B corrected"] = log_softmax(log_p["B weighted"] - np.log(alpha))   # 抵消权重
    results = {}
    for name in ("A standard", "B weighted", "C oversampled", "B corrected"):
        p = np.exp(log_p[name])
        results[name + ", argmax"] = evaluate(p, y_test, p.argmax(axis=1))
        if name[0] != "C":
            results[name + ", cost"] = evaluate(p, y_test, p.dot(COST.T).argmin(axis=1))
    return y, y_test, alpha, results


if __name__ == "__main__":
    hand_example()
    y, y_test, alpha, results = experiment(np.random.default_rng(SEED))
    print("train", np.bincount(y), "test", np.bincount(y_test), "alpha", alpha.round(3))
    print("model and rule         accuracy  recall: rout  urg   emer  prec emer  macro-F1  mean p emer  cost/1000")
    for name, (_, m) in results.items():
        print(f"{name:<22}{m[0]:9.3f}{m[1]:14.3f}{m[2]:6.3f}{m[3]:7.3f}{m[4]:11.3f}{m[5]:10.3f}{m[6]:13.3f}{m[7]:11.0f}")
    for name in ("A standard, argmax", "B weighted, argmax"):
        print(f"confusion {name}:", results[name][0].tolist())
    runs = [experiment(np.random.default_rng(SEED + r))[3] for r in range(1, 11)]
    print("10 fresh datasets, mean (standard deviation)")
    for name in results:
        m = np.array([run[name][1] for run in runs])
        print(f"{name:<22} recall emer {m[:, 3].mean():.3f} ({m[:, 3].std():.3f})  mean p emer {m[:, 6].mean():.3f}"
              f" ({m[:, 6].std():.3f})  cost/1000 {m[:, 7].mean():.0f} ({m[:, 7].std():.0f})")
    print("numpy", np.__version__)
~~~

用 Python 3.11.4 和 NumPy 2.0.2 运行脚本，得到以下输出。

~~~text
exp(z - m) [1.     0.2231 0.0498] sum 1.2729 p [0.7856 0.1753 0.0391]
loss 3.2413 grad [ 0.7856  0.1753 -0.9609] | weight 5: loss 16.2066 grad [ 3.928   0.8765 -4.8044]
logits + 1000: naive [nan nan nan] stable [0.7856 0.1753 0.0391]
train [5100  720  180] test [3400  480  120] alpha [ 0.392  2.778 11.111]
model and rule         accuracy  recall: rout  urg   emer  prec emer  macro-F1  mean p emer  cost/1000
A standard, argmax        0.905         0.980 0.487  0.442      0.688     0.685        0.030        553
A standard, cost          0.822         0.865 0.498  0.908      0.356     0.614        0.030        307
B weighted, argmax        0.819         0.846 0.637  0.783      0.412     0.639        0.077        329
B weighted, cost          0.549         0.565 0.333  0.967      0.168     0.393        0.077        536
C oversampled, argmax     0.819         0.846 0.635  0.783      0.410     0.638        0.078        330
B corrected, argmax       0.904         0.980 0.479  0.467      0.675     0.688        0.030        548
B corrected, cost         0.826         0.869 0.502  0.892      0.360     0.618        0.030        310
confusion A standard, argmax: [[3332, 66, 2], [224, 234, 22], [11, 56, 53]]
confusion B weighted, argmax: [[2877, 495, 28], [68, 306, 106], [2, 24, 94]]
10 fresh datasets, mean (standard deviation)
A standard, argmax     recall emer 0.479 (0.069)  mean p emer 0.030 (0.001)  cost/1000 546 (24)
A standard, cost       recall emer 0.885 (0.019)  mean p emer 0.030 (0.001)  cost/1000 305 (12)
B weighted, argmax     recall emer 0.811 (0.025)  mean p emer 0.076 (0.006)  cost/1000 310 (13)
B weighted, cost       recall emer 0.983 (0.014)  mean p emer 0.076 (0.006)  cost/1000 553 (31)
C oversampled, argmax  recall emer 0.806 (0.030)  mean p emer 0.076 (0.005)  cost/1000 312 (14)
B corrected, argmax    recall emer 0.500 (0.070)  mean p emer 0.030 (0.001)  cost/1000 543 (25)
B corrected, cost      recall emer 0.871 (0.028)  mean p emer 0.030 (0.001)  cost/1000 305 (14)
numpy 2.0.2
~~~

开头几行与手算结果一致，并显示直接套用公式时在较大的 logits 上失败。混淆矩阵的行是真实类别，列是决策。图 3 画出了三种训练方法在 argmax 规则下的结果。

<figure>
  <img src="/images/ai/multiclass-imbalance/measured-comparison-zh.svg" alt="左侧为三种方法的条形图。准确率：标准 0.905，加权 0.819，过采样 0.819。紧急类召回率：0.442、0.783、0.783。紧急类精确率：0.688、0.412、0.410。宏平均 F1：0.685、0.639、0.638。右侧为紧急类的平均预测概率：标准 0.030，加权 0.077，过采样 0.078，虚线标出测试集中的真实占比 0.030。" width="480" height="440">
  <figcaption>图 3。脚本在测试集上的实测结果。左侧：加权和过采样提高了紧急类召回率，降低了其他三项指标。右侧：两者还使紧急类的平均预测概率升至真实占比的两倍以上。</figcaption>
</figure>

模型 A 的准确率达到 0.905，把所有人标为常规的准确率为 0.850，但它在 120 位紧急患者中只找到 53 位。模型 B 找到 94 位，召回率为 0.783。为此付出的是精确率从 0.688 降到 0.412，准确率降到 0.819。模型 C 与 B 几乎相同，这符合对线性模型的预期。宏平均 F1 也从 0.685 降到 0.639，而每 1,000 位患者的代价从 553 降到 329。这项指标给各类别相同的权重，不包含任何代价信息。

概率反映了结果的另一面。紧急患者占测试集的 0.030，A 的平均预测也是 0.030。B 和 C 的平均预测为 0.077 和 0.078。除去权重的影响后，B 回到 0.030。

只改变决策，效果与改变训练大致相当。模型 A 配合代价规则，在 120 位紧急患者中找到 109 位，代价为 307。把同一规则用于 B 未经校正的概率，代价从 329 升到 536，因为稀有性被计算了两次。校正之后代价为 310。在 10 份新数据集上，A 配合代价规则的平均代价为 305，B 配合 argmax 的平均代价为 310，两者之差小于各自的标准差。这些证据支持用其中任一方法代替单纯的 argmax，后者的平均代价为 546。这些证据不足以给这几种方法排出高下。

## 选择并检验方法

<div class="table-scroll" role="region" aria-label="选择多分类策略的条件" tabindex="0">

| 条件 | 一对其余 | 一对一 | softmax |
| --- | --- | --- | --- |
| 需要训练的模型数 | `K` | `K(K − 1)/2` | 1 |
| 适用情形 | 只有二分类学习器可用，或标签可以重叠 | 学习器的开销随行数快速增长，且 `K` 较小 | 标签互斥，且需要概率 |
| 概率 | 总和未必为 1 | 只有票数，除非再做一步合并 | 总和为 1；仍需检验校准 |
| 主要风险 | 每个子问题都有偏斜 | 模型数量多，可能平票 | 每类一个线性得分可能过于简单 |

</div>

<div class="table-scroll" role="region" aria-label="选择不平衡处理策略的条件" tabindex="0">

| 条件 | 标准训练加代价规则 | 类别权重 | 训练集内重采样 |
| --- | --- | --- | --- |
| 适用情形 | 代价已知，且概率可靠 | 只使用类别标签，或稀有类欠拟合 | 学习器不接受权重，或必须缩减数据 |
| 概率 | 保持自然的类别占比 | 发生偏移；使用前先校正 | 发生偏移；使用前先校正 |
| 代价改变时 | 修改 `C` | 重新训练，或校正后应用 `C` | 重新训练，或校正后应用 `C` |
| 主要风险 | 稀有类的校准较差 | 稀有性被计算两次 | 泄漏、记住副本、丢失数据行 |

</div>

有几种错误经常出现。只报告准确率会掩盖稀有类。根据加权后的概率定价或计提准备金，会高估风险。在多标签问题上使用 softmax，会迫使可以共存的标签相互竞争；在互斥问题上使用独立的 sigmoid，则允许出现相互矛盾的回答。重采样不会增加观测：十个紧急病例各复制 100 次，仍然是十个紧急病例。当稀有案例很少，又与其他类别严重重叠时，收集更多案例或测量更好的特征，比任何重新加权都更有帮助。

医疗分诊、欺诈检测和安全告警需要进一步的检查。应当在近期的本地数据上以及相关子群体内，报告每个类别的召回率及其对应的案例数。代价矩阵应由对结果负责的人员批准。受过培训的工作人员应当能够推翻模型的结果，并处理不确定的案例。对标为常规的案例做随机抽查，因为漏掉的紧急情况要在那里才能找到。部署后要跟踪各类占比，因为 `π_k` 的变化会使每个概率发生偏移。

## 学习检查

- softmax 回归为每个类别给出一个线性得分，并对这些得分做联合归一化。它的梯度为 `(P̂ − Y)ᵀX/n`，减去最大的 logit 可以防止溢出。
- 准确率跟随多数类。各类别的召回率和精确率显示漏掉了哪些人，以及有多少告警是误报。
- 类别权重和平衡重采样通过抬高稀有类的假定占比来提高召回率。把输出当作风险使用之前，应当先校正概率。
- 先划分，再重采样，并且只计算一次稀有性：在训练中计算，或者在校正之后由代价规则计算。

### 练习

1. 某模型对一个真实类别为 2 的样本输出 `z = (1, 2, 0)`。计算 softmax 概率、损失以及关于 `z` 的梯度。把类别权重设为 8，重新计算损失和梯度。说明给每个 logit 加上 100 之后概率会如何变化。
2. 一位同事有 10,000 笔交易，其中 100 笔是欺诈。这位同事先用 SMOTE 使两个类别数量相等，再随机划分，并报告测试部分的召回率为 97%、精确率为 97%。随后，模型的输出被当作欺诈概率，用于计提准备金。指出三个问题并加以修正。某笔交易的输出为 0.90。假设平衡训练只改变了类别占比，估计它校正后的概率。
3. 对某位患者，一个未加权且校准良好的模型给出常规、加急、紧急的概率 `p̂ = (0.90, 0.07, 0.03)`。用脚本中的代价矩阵找出最佳行动。然后把这些概率乘以权重 `(0.392, 2.778, 11.111)` 并归一化，再应用同一条代价规则。解释你会采用哪个决策，以及部署前会要求提供哪些证据。

### 参考解答

1. 平移后的 logits 为 `(−1, 0, −2)`，指数分别为 0.3679、1 和 0.1353，总和为 1.5032。概率为 `(0.2447, 0.6652, 0.0900)`，损失为 `2 + log 1.5032 = 2.4076`，梯度为 `(0.2447, 0.6652, −0.9100)`。权重为 8 时，损失为 19.2608，梯度为 `(1.9578, 5.3219, −7.2798)`。给每个 logit 加上 100 不会改变任何结果。
2. 在划分之前做 SMOTE 会泄漏信息，所以应当先划分，再只对训练行重采样。测试集中有一半是欺诈，所以它的精确率不适用于欺诈占 1% 的总体；测试集应保持自然占比。模型的输出对应 50% 的占比，所以需要校正。输出 0.90 的几率为 9。乘以 `0.01/0.99` 得到几率 0.0909，概率为 0.083。
3. 常规、加急、紧急的期望代价分别为 1.55、1.20 和 1.87，所以最佳行动是加急。加权后的概率为 `(0.401, 0.221, 0.379)`，代价分别为 16.25、4.19 和 1.02，因此选择紧急。应当采用第一个决策，因为第二个把稀有性计算了两次。应要求提供在近期本地患者上的校准结果、按类别和子群体统计并附有案例数的召回率、临床人员对代价矩阵的批准，以及对标为常规的患者的抽查结果。

### 参考文献

- scikit-learn developers. [`LogisticRegression`](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html). API 参考，1.10 版。查阅内容为反比频率公式，该库称之为 `balanced`。
- scikit-learn developers. [Multiclass and multioutput algorithms](https://scikit-learn.org/stable/modules/multiclass.html). 用户指南。查阅内容为一对一分类器的数量，以及一对其余在多标签问题中的用法。

### 延伸阅读

- Christopher M. Bishop (2006). [*Pattern Recognition and Machine Learning*](https://www.microsoft.com/en-us/research/people/cmbishop/prml-book/), Springer. 第 4.1.2 节，Multiple Classes；第 4.3.4 节，Multiclass Logistic Regression。
- Trevor Hastie, Robert Tibshirani, and Jerome Friedman (2009). [*The Elements of Statistical Learning*](https://hastie.su.domains/ElemStatLearn/), 2nd edition, Springer. 第 4.4 节，Logistic Regression。
- N. V. Chawla, K. W. Bowyer, L. O. Hall, and W. P. Kegelmeyer (2002). [SMOTE: Synthetic Minority Over-sampling Technique](https://doi.org/10.1613/jair.953). *Journal of Artificial Intelligence Research* 16, 321–357.
- Charles Elkan (2001). [The Foundations of Cost-Sensitive Learning](https://cseweb.ucsd.edu/~elkan/rescale.pdf). *Proceedings of the 17th International Joint Conference on Artificial Intelligence*, 973–978.
- Marco Saerens, Patrice Latinne, and Christine Decaestecker (2002). [Adjusting the Outputs of a Classifier to New a Priori Probabilities: A Simple Procedure](https://doi.org/10.1162/089976602753284446). *Neural Computation* 14(1), 21–41.

softmax 回归通过对类别概率建模来画出线性边界。下一节《支持向量机与核方法》通过最大化边界到最近样本的间隔来确定边界，并用核函数构造非线性边界。
