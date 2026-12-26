---
title: "逻辑回归与概率预测"
description: "从对数几率推导 sigmoid，从伯努利似然推导交叉熵，用 NumPy 训练带正则化的模型，并根据错误代价选择决策阈值。"
lang: zh-CN
socialTitle: "逻辑回归与概率预测"
socialDescription: "把线性得分变成概率，用最大似然拟合模型，并理解线性可分的数据为何需要 L2 惩罚。"
draft: false
---

某订阅服务想知道每位客户在 30 天内取消订阅的概率。在一个虚构的小样本中，八位客户分别有 1 到 8 天没有登录，其中未登录 4、6、7、8 天的客户取消了订阅。把取消记为 1，用最小二乘法拟合一条直线，得到 `0.1667 · days − 0.25`。这条直线给未登录 1 天的客户的预测是 −0.083，给未登录 30 天的客户的预测是 4.750，而概率不可能取这两个值。

逻辑回归保留线性得分，改变的是得分所预测的量。本节以[线性回归与最小二乘法](/zh/ai/linear-regression-and-ordinary-least-squares/)以及[岭回归与 Lasso](/zh/ai/ridge-regression-and-lasso/) 中的惩罚项为基础，还要用到第二篇中的最大似然、交叉熵、凸性和梯度下降。学完本节后，你应当能够完成以下四项任务。

- 从对数几率的线性模型推导 sigmoid，并把系数解释为几率比。
- 从伯努利似然推导交叉熵损失及其梯度和 Hessian 矩阵。
- 解释权重为什么在线性可分的数据上发散，以及 `ℓ₂` 惩罚如何恢复有限解。
- 区分估计概率与决策阈值，并根据错误代价设定阈值。

## 直线在哪里失效

直线有三个问题，第一个是输出没有上下界。第二个是平方误差会惩罚有把握且正确的预测。假设样本中又加入三位客户，每人都有 30 天没有登录，并且都取消了订阅。原来的直线已经把他们放在取消的一侧，但它对标签 1 给出的预测是 4.750，每人的代价为 `(1 − 4.75)² = 14.06`。重新拟合时，直线变得更平，以此降低这项代价。未登录 6 天的客户的估计值从 0.750 降到 0.506，直线穿过 0.5 的位置从 4.50 天移到 5.73 天。

第三个问题与噪声有关。标签 `y ∈ {0, 1}` 以概率 `p` 取 1 时服从伯努利分布，方差为 `p(1 − p)`。`p = 0.5` 时方差为 0.25，`p = 0.95` 时为 0.0475，所以方差随输入变化。最小二乘法对所有行赋予相同的权重，这对应于噪声方差恒定的情形。图 1 展示了前两个问题，并列出下文推导的 sigmoid 函数。

<figure>
  <img src="/images/ai/logistic-regression/line-and-sigmoid-zh.svg" alt="两个面板。左图：标签 0 和 1 随未登录天数的分布。用八位客户拟合的虚线在两端都超出 0 到 1 的范围。在 30 天处加入三位取消订阅的客户后，重新拟合的直线平缓得多，在 30 天附近仍然大于 1。两个数据集共用的一条逻辑曲线始终介于 0 和 1 之间。右图：sigmoid 从 z = −6 处的接近 0 上升，在 z = 0 处经过 0.5，在 z = 6 处接近 1。" width="480" height="412">
  <figcaption>图 1。左图：30 天处三位已被正确划分的客户使最小二乘直线变平，而逻辑回归的拟合在三位小数内保持不变。阴影标出 [0, 1] 之外的取值。右图：sigmoid 把任意得分映射到 (0, 1)，在 z = 0 处取 0.5。</figcaption>
</figure>

## 从对数几率到 sigmoid

设 `x ∈ ℝᵈ` 为特征向量，`w ∈ ℝᵈ` 为权重，`b ∈ ℝ` 为偏置。**得分** `z = wᵀx + b` 可以是任意实数，因此应当让它对应一个取值范围相同的量。**几率** `p/(1 − p)` 把事件发生的概率与不发生的概率相比，取值从 0 到无穷大。它的对数称为**对数几率**或 **logit**，覆盖整个实数轴。逻辑回归假设对数几率是特征的线性函数。用 `p̂` 表示模型对 `P(y = 1 | x)` 的估计，解出它就得到 **sigmoid** 函数 `σ`。

~~~math
\begin{gathered}
\log\frac{\hat p}{1-\hat p}=z=w^\top x+b,\\
\frac{\hat p}{1-\hat p}=e^{z}\ \Rightarrow\ \hat p=\frac{e^{z}}{1+e^{z}},\\
\hat p=\frac{1}{1+e^{-z}}=\sigma(z).
\end{gathered}
~~~

训练需要它的导数。对 `(1 + e⁻ᶻ)⁻¹` 求导，再把结果拆成两个分式，就得到紧凑的形式，因为第二个分式等于 `1 − σ(z)`。

~~~math
\begin{aligned}
\sigma'(z)&=\frac{e^{-z}}{(1+e^{-z})^2}\\
&=\frac{1}{1+e^{-z}}\cdot\frac{e^{-z}}{1+e^{-z}}\\
&=\sigma(z)\bigl(1-\sigma(z)\bigr).
\end{aligned}
~~~

对数几率的形式说明了系数的含义。其他特征不变时，`x_j` 增加一个单位会使对数几率增加 `w_j`，使几率乘以 `exp(w_j)`，这个倍数称为**几率比**。概率的变化取决于起点。几率翻倍时，0.5 的概率变为 0.667，0.667 变为 0.8。`p̂` 关于 `x_j` 的斜率为 `w_j p̂(1 − p̂)`，其大小至多为 `w_j/4`。

条件 `p̂ = 0.5` 等价于 `wᵀx + b = 0`，这是特征空间中的一个超平面。任何其他分界值 `τ` 都给出平行的超平面 `wᵀx + b = log(τ/(1 − τ))`。因此，尽管概率曲线是弯曲的，逻辑回归仍是线性分类器。

## 最大似然与交叉熵

对单个样本，`y = 1` 时伯努利似然等于 `p̂`，`y = 0` 时等于 `1 − p̂`。一个表达式就能涵盖两种情形。假设有 `n` 个样本，给定特征后各标签相互独立。各样本的似然相乘，取负对数再求平均，就得到**二元交叉熵**，也称对数损失。

~~~math
\begin{gathered}
p(y\mid x;w,b)=\hat p^{\,y}(1-\hat p)^{1-y},\\
\mathcal L(w,b)=-\frac1n\log\prod_{i=1}^{n}\hat p_i^{\,y_i}(1-\hat p_i)^{1-y_i}\\
=-\frac1n\sum_{i=1}^{n}\bigl[y_i\log\hat p_i\\
\qquad\quad+(1-y_i)\log(1-\hat p_i)\bigr].
\end{gathered}
~~~

最大化似然与最小化 `ℒ` 是同一件事。每个样本的代价，是模型给实际出现的标签分配的概率的负对数，所以有把握的错误代价很高。图 2 画出了两种标签下的这一代价。

<figure>
  <img src="/images/ai/logistic-regression/cross-entropy-loss-zh.svg" alt="单个样本的损失（0 到 5）随预测概率（0 到 1）的变化。y = 1 的实线从概率 0.01 附近的 4.6 以上下降，在 0.5 处经过 0.69，在 0.9 处降到 0.11。y = 0 的虚线与它左右对称，在概率接近 1 时急剧上升。" width="480" height="362">
  <figcaption>图 2。两种标签下单个样本的损失。当 y = 1 时，预测 0.9 的代价为 0.11，预测 0.5 的代价为 0.69，预测 0.01 的代价为 4.61。当实际标签的预测概率趋近 0 时，损失没有上限。</figcaption>
</figure>

为了求梯度，设 `ℓ` 为单个样本的损失，依次通过 `p̂` 和 `z` 应用链式法则。来自 sigmoid 的因子 `p̂(1 − p̂)` 与分母相消。

~~~math
\begin{gathered}
\frac{\partial\ell}{\partial\hat p}=-\frac{y}{\hat p}+\frac{1-y}{1-\hat p}=\frac{\hat p-y}{\hat p(1-\hat p)},\\
\frac{\partial\ell}{\partial z}=\frac{\hat p-y}{\hat p(1-\hat p)}\cdot\hat p(1-\hat p)=\hat p-y,\\
\nabla_w\mathcal L=\frac1n X^\top(\hat p-y),\\
\frac{\partial\mathcal L}{\partial b}=\frac1n\sum_{i=1}^{n}(\hat p_i-y_i).
\end{gathered}
~~~

在最后两行中，`X ∈ ℝⁿˣᵈ` 的每一行是一个样本，`p̂` 和 `y` 是 `ℝⁿ` 中的向量。均方误差的一半，其梯度也具有同样的形式，只是用线性预测代替 `p̂`。令偏置的导数为零还可以看出，在最优点处，训练行上的平均预测概率等于观测到的正例比例。

再求一次导就得到 Hessian 矩阵。由于 `∂p̂_i/∂w = p̂_i(1 − p̂_i)x_i`，每一行贡献一个加权外积。

~~~math
\begin{gathered}
H=\frac1n X^\top S X,\\
S=\operatorname{diag}\bigl(\hat p_i(1-\hat p_i)\bigr),\\
v^\top H v=\frac1n\sum_{i=1}^{n}\hat p_i(1-\hat p_i)(x_i^\top v)^2\ge0.
\end{gathered}
~~~

这个不等式对每个 `v ∈ ℝᵈ` 都成立，所以 `H` 是半正定的。给 `X` 添加一列 1，同样的论证就覆盖了偏置。因此损失关于 `(w, b)` 是凸的，每个局部极小值都是全局最小值。由于 sigmoid 的存在，梯度方程关于 `w` 是非线性的，一般没有闭式解，要用迭代方法求解。梯度下降只使用梯度。牛顿法在这里称为**迭代重加权最小二乘**（IRLS），每一步求解一个以 `H` 为系数矩阵的线性方程组，在 `d` 适中时通常只需很少的步数。L-BFGS 用最近几次的梯度近似曲率，适合较大的 `d`。

先计算 `p̂` 再取对数可能会出错。在双精度下 `σ(40)` 被舍入为 1，于是 `log(1 − p̂)` 变成负无穷。代入 `log σ(z) = z − log(1 + eᶻ)` 和 `log(1 − σ(z)) = −log(1 + eᶻ)`，就能用得分表示损失，再提出较大的指数项即可防止溢出。

~~~math
\begin{aligned}
\ell&=\log(1+e^{z})-yz\\
&=\max(z,0)-yz+\log\bigl(1+e^{-\lvert z\rvert}\bigr).
\end{aligned}
~~~

当 `z = 40` 且 `y = 0` 时，它返回正确的损失 40。

## 手算一步梯度更新

取四位客户，`x₁` 为未登录的周数，`x₂` 为未解决的投诉数。从 `w = (log 2, log 3)` 和 `b = −log 2` 开始，于是每多一周几率翻倍，每多一次投诉几率变为三倍，几率为 `2^(x₁ − 1) · 3^(x₂)`。

<div class="table-scroll" role="region" aria-label="四位客户的得分、概率与残差" tabindex="0">

| 客户 | <code style="text-transform: none">x₁</code> | <code style="text-transform: none">x₂</code> | <code style="text-transform: none">y</code> | 几率 <code style="text-transform: none">eᶻ</code> | <code style="text-transform: none">z</code> | <code style="text-transform: none">p̂</code> | <code style="text-transform: none">p̂ − y</code> |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 0 | 0 | 0 | 1/2 | −0.693 | 1/3 | 1/3 |
| B | 1 | 0 | 1 | 1 | 0 | 1/2 | −1/2 |
| C | 2 | 0 | 0 | 2 | 0.693 | 2/3 | 2/3 |
| D | 1 | 1 | 1 | 3 | 1.099 | 3/4 | −1/4 |

</div>

模型给实际标签分配的概率为 2/3、1/2、1/3 和 3/4，乘积为 1/12。损失等于这个乘积的负对数除以 4。随后以学习率 1 走一步，即减去梯度。

~~~math
\begin{gathered}
\mathcal L=\tfrac14\log12=0.6212,\\
\tfrac{\partial\mathcal L}{\partial w_1}=\tfrac14\bigl(0-\tfrac12+\tfrac43-\tfrac14\bigr)=\tfrac{7}{48}=0.1458,\\
\tfrac{\partial\mathcal L}{\partial w_2}=\tfrac14\bigl(-\tfrac14\bigr)=-0.0625,\\
\tfrac{\partial\mathcal L}{\partial b}=\tfrac14\bigl(\tfrac13-\tfrac12+\tfrac23-\tfrac14\bigr)=0.0625,\\
w\leftarrow(0.5473,\ 1.1611),\quad b\leftarrow-0.7556.
\end{gathered}
~~~

损失降到 0.5977。客户 C 在两周未登录后仍然留下，这使每周的几率比从 2 降到 `exp(0.5473) = 1.729`。唯一的投诉来自一位取消订阅的客户，所以投诉的几率比从 3 升到 3.193。

## 线性可分的数据与 `ℓ₂` 惩罚

如果存在某个超平面，使所有正例位于一侧、所有负例位于另一侧，就称数据**线性可分**。定义间隔 `m_i = (2y_i − 1)(wᵀx_i + b)`，第 `i` 行位于正确一侧时它为正。用间隔表示，第 `i` 行的损失为 `log(1 + exp(−m_i))`。把一组能够分开数据的 `(w, b)` 乘以 `c > 0`，超平面位置不变，每个间隔都乘以 `c`。

~~~math
\begin{gathered}
m_i>0\ \text{for all } i\ \Rightarrow\\
\mathcal L(cw,cb)=\frac1n\sum_{i=1}^{n}\log\bigl(1+e^{-c\,m_i}\bigr)\to0\\
\text{as } c\to\infty.
\end{gathered}
~~~

损失趋近 0 却永远达不到 0，所以不存在有限的最大似然估计。梯度下降会不断增大 `‖w‖₂`，概率则趋向 0 和 1。训练数据不足以支持这样的确定性，而当 `d` 相对于 `n` 较大时，很容易出现可分的情况。平方惩罚使大权重付出代价。

~~~math
\begin{gathered}
J(w,b)=\mathcal L(w,b)+\frac{\lambda}{2}\lVert w\rVert_2^2,\\
\nabla_wJ=\frac1n X^\top(\hat p-y)+\lambda w.
\end{gathered}
~~~

当 `λ > 0` 时，在 `(w, b)` 空间中任取一个非零方向 `(u, c)`。沿该方向的二阶导数为 `(1/n)Σ p̂_i(1 − p̂_i)(x_iᵀu + c)² + λ‖u‖²`。若 `u ≠ 0`，它为正；若 `u = 0`，则由于 `c ≠ 0`，第一项为正。因此目标函数严格凸。当训练集同时包含两个类别时，`J` 沿每个方向都无界增大，所以恰好存在一个有限的最小值点。

与岭回归一样，偏置不放进惩罚项，特征则用只由训练行计算的均值和标准差做标准化。MAP 视角同样适用：各权重相互独立的 `N(0, s²)` 先验对应 `λ = 1/(ns²)`。这里的 `ℒ` 是平均值。scikit-learn 1.10 使用同样的平均值，惩罚系数为 `alpha/n`，所以它的 `alpha` 等于 `nλ`，并且在未另行指定时采用 `alpha = 1`。

## 从概率到决策

模型输出概率，再由一条单独的规则把概率变成行动。假设把挽留优惠浪费在本来就会留下的客户身上，代价为 `C_FP`；漏掉一次取消，代价为 `C_FN`；正确的决策没有额外代价。提供优惠的期望代价为 `(1 − p̂)C_FP`，不提供的期望代价为 `p̂C_FN`。概率高于阈值 `τ` 时，提供优惠的代价更低。

~~~math
\begin{gathered}
\hat p\,C_{FN}>(1-\hat p)\,C_{FP}\\
\iff\ \hat p>\tau=\frac{C_{FP}}{C_{FP}+C_{FN}}.
\end{gathered}
~~~

代价为 10 和 40 时，`τ = 0.2`。如果代价发生变化，只需改变 `τ`，无需重新训练。这条规则依赖于**校准**：在预测概率接近 0.2 的客户中，应当有约 20% 取消订阅。后面关于评价的一节会完整介绍校准方法和阈值曲线。

## 算例：40 位合成客户

这个示意性实验使用合成数据集，因此真实概率是已知的。每位客户有 12 个单位各异的测量值，其中只有两个影响取消订阅。实验要回答的问题是，当 40 个训练行恰好线性可分时，`ℓ₂` 惩罚如何改变概率估计和决策。基线是 `λ = 0` 的同一模型。由 100 位客户组成的验证集用来选择 `λ`，10,000 位测试客户只用于评分。除对数损失外，脚本还报告 **Brier 分数**，即 `(p̂ − y)²` 的平均值。它需要 Python 3 和 NumPy，不读取任何文件。

~~~python
import numpy as np

SEED = 0
TRUE_W = np.r_[2.0, 1.5, np.zeros(10)]                       # 12 个测量值中只有 2 个起作用
GRID = [0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0]
COST_FP, COST_FN = 10.0, 40.0                                # 浪费的优惠，漏掉的取消


def sigmoid(z):
    return np.exp(-np.logaddexp(0.0, -z))                    # 不会溢出的 1 / (1 + exp(-z))


def log_loss(z, y):
    """由形状为 (n,) 的得分 z 和取值为 {0, 1} 的标签 y 计算平均交叉熵。"""
    return np.mean(np.maximum(z, 0.0) - y * z + np.log1p(np.exp(-np.abs(z))))


def gradient(X, y, w, b, lam):
    residual = sigmoid(X.dot(w) + b) - y                     # (n,)
    return X.T.dot(residual) / len(y) + lam * w, residual.mean()   # (d,)，标量


def fit(X, y, lam=0.0, steps=10_000, keep=()):
    """对 log_loss + lam / 2 * ||w||^2 做批量梯度下降；不惩罚 b。"""
    w, b, saved = np.zeros(X.shape[1]), 0.0, {}
    augmented = np.column_stack([X, np.ones(len(y))])
    rate = 1.0 / (np.linalg.norm(augmented, 2) ** 2 / (4 * len(y)) + lam)   # 1 / 曲率上界
    for step in range(1, steps + 1):
        g_w, g_b = gradient(X, y, w, b, lam)
        w, b = w - rate * g_w, b - rate * g_b
        if step in keep:
            saved[step] = (w, b)
    return w, b, saved


def line_versus_sigmoid():
    days, canceled = np.arange(1.0, 9.0), np.array([0, 0, 0, 1, 0, 1, 1, 1.0])
    for name, x, y in (("8 customers ", days, canceled),
                       ("plus 3 at 30", np.r_[days, 30, 30, 30], np.r_[canceled, 1, 1, 1])):
        slope, base = np.polyfit(x, y, 1)
        mean, scale = x.mean(), x.std()
        w, b, _ = fit(((x - mean) / scale)[:, None], y)
        w, b = w[0] / scale, b - w[0] * mean / scale         # 换算回原始天数
        print(f"{name} line {slope:.4f} x {base:+.4f}, at 1, 6, 30 days: {slope + base:.3f} {6 * slope + base:.3f} "
              f"{30 * slope + base:.3f}, crosses 0.5 at {(0.5 - base) / slope:.2f} | "
              f"logistic w {w:.3f}, b {b:.3f}, crosses at {-b / w:.2f}")


def hand_example():
    X, y = np.array([[0, 0], [1, 0], [2, 0], [1, 1.0]]), np.array([0, 1, 0, 1.0])
    w, b = np.log([2.0, 3.0]), -np.log(2.0)
    g_w, g_b = gradient(X, y, w, b, 0.0)
    print("hand p", sigmoid(X.dot(w) + b).round(4), f"loss {log_loss(X.dot(w) + b, y):.4f} grad", g_w.round(4), round(g_b, 4))
    w, b = w - g_w, b - g_b
    print("updated w", w.round(4), f"b {b:.4f} loss {log_loss(X.dot(w) + b, y):.4f} odds ratios", np.exp(w).round(3))
    with np.errstate(divide="ignore"):
        print("y = 0, z = 40: naive", -np.log(1.0 - sigmoid(40.0)), "stable", log_loss(np.array([40.0]), 0.0))


def make_customers(n, rng):
    """合成客户：12 个单位各异的测量值、标签和真实概率。"""
    latent = rng.normal(size=(n, 12))
    p = sigmoid(latent.dot(TRUE_W) - 1.0)
    return 50.0 + latent * np.geomspace(0.1, 100.0, 12), (rng.random(n) < p).astype(float), p


def threshold_costs(p, y):
    cells = []
    for tau in (0.2, 0.5, 0.8):
        wasted, missed = 1000 * np.mean((p > tau) & (y == 0)), 1000 * np.mean((p <= tau) & (y == 1))
        cells.append(f"{wasted:5.0f}{missed:5.0f}{COST_FP * wasted + COST_FN * missed:7.0f}")
    return " |".join(cells)


def main():
    rng = np.random.default_rng(SEED)
    X, y, _ = make_customers(40, rng)
    X_val, y_val, _ = make_customers(100, rng)
    X_test, y_test, p_test = make_customers(10_000, rng)
    mean, scale = X.mean(axis=0), X.std(axis=0)              # 只由 40 个训练行计算
    Z, Z_val, Z_test = ((A - mean) / scale for A in (X, X_val, X_test))

    fits = {lam: fit(Z, y, lam, keep=(10, 100, 1000, 10_000)) for lam in [0.0, *GRID]}
    val = {lam: log_loss(Z_val.dot(w) + b, y_val) for lam, (w, b, _) in fits.items()}
    best = min(GRID, key=val.get)
    print("validation log-loss:", ", ".join(f"{lam:g}: {v:.3f}" for lam, v in val.items()), "| chosen", best)
    print("model     steps  ||w||_2  train_loss  test_loss  test_brier")
    for lam in (0.0, best):
        for step, (w, b) in fits[lam][2].items():
            z = Z_test.dot(w) + b
            print(f"lam={lam:<4g}{step:7d}{np.linalg.norm(w):9.2f}{log_loss(Z.dot(w) + b, y):12.4f}"
                  f"{log_loss(z, y_test):11.3f}{np.mean((sigmoid(z) - y_test) ** 2):12.3f}")
    score = lambda p: f"{-np.mean(np.log(np.where(y_test == 1, p, 1 - p))):.3f} {np.mean((p - y_test) ** 2):.3f}"
    print("loss, brier of the training rate", score(np.full(len(y_test), y.mean())), "| of the true probabilities", score(p_test))
    margin = {lam: np.min((2 * y - 1) * (Z.dot(fits[lam][0]) + fits[lam][1])) for lam in (0.0, best)}
    g_w, g_b = gradient(Z, y, *fits[best][:2], best)
    print(f"smallest training margin: lam=0 {margin[0.0]:.2f}, lam={best} {margin[best]:.2f} | "
          f"gradient norm at lam={best}: {np.hypot(np.linalg.norm(g_w), g_b):.1e}")

    print("per 1,000 test customers: wasted offers, missed cancellations, cost at tau = 0.2 | 0.5 | 0.8")
    for name, p in [(f"lam={lam:g}", sigmoid(Z_test.dot(fits[lam][0]) + fits[lam][1])) for lam in (0.0, best)] + [("true p", p_test)]:
        high = p > 0.9
        print(f"{name:<8}{threshold_costs(p, y_test)} || p > 0.9: {high.sum()} rows, mean p {p[high].mean():.3f}, "
              f"canceled {y_test[high].mean():.3f}")
    print(f"offer to everyone costs {1000 * COST_FP * np.mean(y_test == 0):.0f}, to nobody {1000 * COST_FN * y_test.mean():.0f}")

    losses, separated = [], 0                                # 40 份新的训练集，惩罚不变
    for _ in range(40):
        X, y, _ = make_customers(40, rng)
        mean, scale = X.mean(axis=0), X.std(axis=0)
        Z, Z_test = (X - mean) / scale, (X_test - mean) / scale
        models = [fit(Z, y, lam)[:2] for lam in (0.0, best)]
        separated += np.min((2 * y - 1) * (Z.dot(models[0][0]) + models[0][1])) > 0
        losses.append([log_loss(Z_test.dot(w) + b, y_test) for w, b in models])
    losses = np.array(losses)
    print(f"40 training sets: {separated} separated, median test loss {np.median(losses[:, 0]):.3f} vs {np.median(losses[:, 1]):.3f}, "
          f"penalty better in {np.sum(losses[:, 1] < losses[:, 0])}")
    print("numpy", np.__version__)


if __name__ == "__main__":
    line_versus_sigmoid()
    hand_example()
    main()
~~~

用 Python 3.11.4 和 NumPy 2.0.2 运行该脚本，输出如下。

~~~text
8 customers  line 0.1667 x -0.2500, at 1, 6, 30 days: -0.083 0.750 4.750, crosses 0.5 at 4.50 | logistic w 1.282, b -5.770, crosses at 4.50
plus 3 at 30 line 0.0238 x +0.3633, at 1, 6, 30 days: 0.387 0.506 1.078, crosses 0.5 at 5.73 | logistic w 1.282, b -5.770, crosses at 4.50
hand p [0.3333 0.5    0.6667 0.75  ] loss 0.6212 grad [ 0.1458 -0.0625] 0.0625
updated w [0.5473 1.1611] b -0.7556 loss 0.5977 odds ratios [1.729 3.193]
y = 0, z = 40: naive inf stable 40.0
validation log-loss: 0: 8.045, 0.001: 2.166, 0.003: 1.352, 0.01: 0.860, 0.03: 0.641, 0.1: 0.556, 0.3: 0.569, 1: 0.626 | chosen 0.1
model     steps  ||w||_2  train_loss  test_loss  test_brier
lam=0        10     2.52      0.2325      0.526       0.171
lam=0       100     6.53      0.1137      1.023       0.222
lam=0      1000    17.12      0.0313      2.610       0.254
lam=0     10000    34.70      0.0037      5.299       0.266
lam=0.1      10     1.33      0.3419      0.490       0.162
lam=0.1     100     1.36      0.3376      0.490       0.162
lam=0.1    1000     1.36      0.3376      0.490       0.162
lam=0.1   10000     1.36      0.3376      0.490       0.162
loss, brier of the training rate 0.660 0.234 | of the true probabilities 0.387 0.125
smallest training margin: lam=0 3.74, lam=0.1 -0.73 | gradient norm at lam=0.1: 2.6e-17
per 1,000 test customers: wasted offers, missed cancellations, cost at tau = 0.2 | 0.5 | 0.8
lam=0     151  126   6565 |  142  133   6760 |  134  141   6997 || p > 0.9: 3565 rows, mean p 0.997, canceled 0.636
lam=0.1   355   23   4462 |  103  142   6695 |    8  298  11993 || p > 0.9: 248 rows, mean p 0.934, canceled 0.964
true p    214   30   3338 |   76  106   4985 |   14  218   8868 || p > 0.9: 943 rows, mean p 0.955, canceled 0.955
offer to everyone costs 6281, to nobody 14876
40 training sets: 22 separated, median test loss 2.958 vs 0.516, penalty better in 40
numpy 2.0.2
~~~

开头几行复现了图 1 和手算结果。不加惩罚时最小的训练间隔为 3.74，这证实 40 行数据线性可分。从第 10 步到第 10,000 步，训练损失从 0.2325 降到 0.0037，测试损失却从 0.526 升到 5.299。对每个人都预测训练集中的取消比例，损失为 0.660。权重范数达到 34.70，并且仍在增长。采用验证集选出的 `λ = 0.1` 时，范数稳定在 1.36，测试损失稳定在 0.490。真实概率的损失为 0.387，这部分损失来自标签的随机性。图 3 画出了两次训练过程。

<figure>
  <img src="/images/ai/logistic-regression/separable-training-zh.svg" alt="两幅随梯度步数变化的折线图，横轴从 1 到 10,000，采用对数刻度。左图为对数损失：不加惩罚时，测试损失先降到 0.5 附近，再升到 5.30，训练损失则趋近 0；λ 为 0.1 时，测试损失稳定在 0.49，训练损失稳定在约 0.34。右图为权重范数：不加惩罚时升到 34.7；λ 为 0.1 时稳定在 1.36。" width="480" height="390">
  <figcaption>图 3。脚本两次训练中实测的对数损失和权重范数。不加惩罚时，范数和测试损失持续上升。λ = 0.1 时，两者在 100 步以内趋于稳定。</figcaption>
</figure>

在 `τ = 0.5` 处两个模型看起来相近：每 1,000 位客户分别有 275 个和 245 个错误。两者的概率相差要大得多。不加惩罚时，3,565 位测试客户的 `p̂ > 0.9`，均值为 0.997，其中 63.6% 取消了订阅。加惩罚时，这样的客户有 248 位，均值为 0.934，其中 96.4% 取消了订阅，所以该模型在这一段略显信心不足。

阈值的结果由此而来。由于几乎每个概率都接近 0 或 1，把 `τ` 从 0.5 移到 0.2，不加惩罚的模型的代价只从 6,760 降到 6,565，高于向所有人提供优惠的代价 6,281。加惩罚的模型的代价则从 6,695 降到 4,462，并且无需重新训练。使用真实概率的代价为 3,338。

一个样本说明不了多少问题，所以脚本在 40 份新的训练集上重复拟合。梯度下降把其中 22 份完全分开。测试损失的中位数在不加惩罚时为 2.958，加惩罚时为 0.516，40 次比较都是加惩罚的模型更好。不加惩罚的数值取决于步数上限。提前停止也会限制权重，第 10 步的损失 0.526 就说明了这一点。

## 选择并检验模型

<div class="table-scroll" role="region" aria-label="选择二分类模型的条件" tabindex="0">

| 条件 | 逻辑回归 | 线性回归加阈值 | 非线性模型 |
| --- | --- | --- | --- |
| 输出 | (0, 1) 内的概率 | 没有上下界的数 | 得分或概率，取决于方法 |
| 适用情形 | 对数几率与特征接近线性关系 | 只需要一个快速的标签基线 | 交互或弯曲边界很重要，且数据充足 |
| 拟合 | 凸优化，迭代求解 | 闭式解 | 通常非凸或采用贪心算法，调参更多 |
| 解读模型 | 几率比 | 拟合值的变化 | 通常需要单独的解释工具 |
| 主要风险 | 遗漏非线性，不加惩罚时发散 | 取值超出 [0, 1]，受远处的点牵引 | 数据少时过拟合 |

</div>

有几种失效情形经常出现。线性边界无法表示异或模式或交互作用，除非加入 `x₁x₂` 这样的特征；按特征取值分组查看残差，可以发现这种缺口。大的系数描述的是给定其他特征时的关联。在共线性下，它的符号可能随样本改变，而且它并不衡量干预的效果。只有两类错误的代价相同时，0.5 才是最优阈值。模型也可能对客户的排序完全正确，概率却错得很远，因为对 `p̂` 做任何递增变换都保持顺序不变。

概率还会过时。如果部署后正例的比例发生变化，`p̂` 可能出现偏差，而排序仍然有用。在医疗、信贷或风控中，应当在近期的本地数据上以及相关子群体内比较预测比例与观测比例。记录由谁选定阈值、依据哪些代价，定期复查阈值，并把不确定或影响重大的案例交给有权推翻模型结果的人员。

## 学习检查

- 逻辑回归关于对数几率是线性的。`x_j` 增加一个单位会使几率乘以 `exp(w_j)`，概率的变化取决于起始值。
- 由伯努利似然得到交叉熵，其梯度为 `Xᵀ(p̂ − y)/n`。损失是凸的，用迭代方法最小化。
- 在线性可分的数据上，不加惩罚的权重会发散。当两个类别都出现时，`ℓ₂` 惩罚给出唯一的有限解。
- 模型估计概率，错误代价决定阈值。这两步都依赖校准。

### 练习

1. 使用手算例子中的 `w = (log 2, log 3)` 和 `b = −log 2`。一位客户已有三周未登录，并有一次未解决的投诉。计算几率和 `p̂`。在投诉解决之后重新计算。如果该客户留下，求第一个预测的损失。然后在 `C_FP = 45` 且 `C_FN = 5` 时，判断两种情形下是否应当提供优惠。
2. 一位同事对 500 行数据做标准化，再划出 50 行用于训练，特征有 60 个，并在不加惩罚的情况下最小化 `-np.log(1 - p)` 和 `-np.log(p)`。在 `y = 0`、`z = 40` 的一行上，损失为 `inf`。修复之后，训练损失趋向 0，`‖w‖₂` 随每一步继续增大，验证损失上升。指出三个问题并加以修正。计算该行的稳定损失，以及 `y = 1`、`z = −3` 的一行的稳定损失。
3. 一个再入院模型在某医院训练，该医院有 20% 的患者在一个月内再次入院。另一家医院的这一比例为 5%，它打算：(a) 因为 0.5 是默认值而保留这个阈值；(b) 因为家访的系数为 0.6 而取消家访；(c) 因为排名最高的患者确实最常再次入院而向家属展示 `p̂`。评估每项计划，并说明你会要求提供哪些证据。

### 参考解答

1. 几率为 `2² · 3 = 12`，所以 `p̂ = 12/13 = 0.923`。没有投诉时几率为 4，所以 `p̂ = 0.8`。如果客户留下，损失为 `−log(1/13) = 2.565`。阈值为 `45/50 = 0.9`：第一种情形提供优惠，第二种情形不提供。
2. 先标准化再划分会泄漏验证集的信息，所以应当在 50 个训练行上计算均值和标准差。取对数时 `p` 已经被舍入为 1，所以应当由 `z` 计算损失。60 个特征配 50 行数据，可分是意料之中的，权重会发散，所以应当加入 `ℓ₂` 惩罚，并在验证数据上选择 `λ`。稳定损失分别为 40 和 `3 + log(1 + e⁻³) = 3.049`。
3. (a) 根据漏掉一次再入院的代价和一次不必要随访的代价推导阈值，再用本地数据检验。(b) 几率比 `exp(0.6) = 1.82` 是一种关联，接受家访的可能正是病情较重的患者。在改变护理方式之前，应要求提供随机试验或精心设计的因果研究。(c) 排序不能说明数值是否准确。基础比例较低时，`p̂` 可能偏高。应要求提供第二家医院按概率分组和按患者子群体统计的预测比例与观测比例，两者不一致时重新校准，并请临床医生审查这些数字的使用方式。

### 参考文献

- scikit-learn developers. [`LogisticRegression`](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html). API 参考，1.10 版。查阅内容为损失的归一化方式和默认惩罚。

### 延伸阅读

- D. R. Cox (1958). [The Regression Analysis of Binary Sequences](https://doi.org/10.1111/j.2517-6161.1958.tb00292.x). *Journal of the Royal Statistical Society, Series B* 20(2).
- A. Albert and J. A. Anderson (1984). [On the Existence of Maximum Likelihood Estimates in Logistic Regression Models](https://doi.org/10.1093/biomet/71.1.1). *Biometrika* 71(1), 1–10.
- Glenn W. Brier (1950). [Verification of Forecasts Expressed in Terms of Probability](https://doi.org/10.1175/1520-0493(1950)078%3C0001:VOFEIT%3E2.0.CO;2). *Monthly Weather Review* 78(1), 1–3.
- Christopher M. Bishop (2006). [*Pattern Recognition and Machine Learning*](https://www.microsoft.com/en-us/research/people/cmbishop/prml-book/), Springer. 第 4.3 节，Probabilistic Discriminative Models。
- Trevor Hastie, Robert Tibshirani, and Jerome Friedman (2009). [*The Elements of Statistical Learning*](https://hastie.su.domains/ElemStatLearn/), 2nd edition, Springer. 第 4.4 节，Logistic Regression。

区分两个类别只需要一个得分。下一节《多分类与类别不平衡》为每个类别给出各自的得分，用 softmax 函数把它们归一化，并考察某个类别很少出现时的训练与评价。
