---
title: "正则化与模型选择"
description: "推导岭回归，用验证集选择惩罚强度，再用测试集评估选出的构建耗时模型。"
lang: zh-CN
socialTitle: "正则化与模型选择"
socialDescription: "比较同一个构建耗时模型在七种惩罚强度下的表现，用验证数据作出选择。"
draft: false
---

一个构建耗时模型，可以让拟合曲线准确穿过全部九个训练点。可在这些点之间，曲线拐得很急，预测一次新构建就容易偏离实际耗时。团队可以降低多项式的次数，也可以保留现有特征，调整系数的拟合方式。岭回归采用后一种办法，为过大的系数增加代价。以往构建的拟合误差可以略微上升，下一次构建的预测却可能更准。

[偏差、方差与模型复杂度](/zh/ai/bias-variance-and-model-complexity/) 展示了改变多项式次数后，多次拟合得到的预测会怎样变化。这一节固定次数，改变惩罚的强度。阅读前需要熟悉均方误差（MSE）、矩阵与向量相乘，以及平方项的求导。读完后，你可以做到三件事。

- 推导岭回归方程，并解释截距为什么不受惩罚。
- 用验证误差选择惩罚强度，再用新数据评估选出的模型。
- 在每次训练划分内拟合预处理参数，包括交叉验证的每一折。

## 给大系数增加代价

假设输入矩阵的每一行对应一次构建，每一列对应一个特征。每列先减去训练均值。如果训练标准差大于零，再除以它。处理后的训练矩阵是 `Z`，形状为 `n × p`，其中 `n` 是构建次数，`p` 是特征数。目标向量 `y` 有 `n` 个元素，斜率向量 `β` 有 `p` 个元素，截距 `a` 是标量。预测值组成向量 `a·1 + Zβ`，其中 `1` 是长度为 `n` 的全一向量。

```math
J(a,\beta)=\frac{1}{n}\left\|y-a\mathbf{1}-Z\beta\right\|_2^2+\lambda\|\beta\|_2^2,
\qquad \lambda\ge0.
```

第一项是训练数据上的平均平方预测误差。第二项是斜率的平方和，乘上惩罚强度 `λ`。当 `λ = 0` 时，目标函数就退回普通最小二乘。在拟合目标里加上对参数的惩罚，是正则化的一种做法。岭回归用的是斜率的平方惩罚。 `λ` 为正时，较大的斜率只有能充分降低第一项，才值得它带来的惩罚。截距无需承担惩罚，仍然可以对齐训练集的平均耗时。随着 `λ` 增大，斜率逐渐趋近零，预测值也趋近这个平均值。

惩罚取决于系数的大小，因此特征所用的单位会影响结果。一个用分钟表示的时长特征改用秒表示，为保持预测值相同，它的系数可以缩小到原来的六十分之一。对应的平方惩罚就只剩三千六百分之一。逐列标准化以后，每个斜率都对应其特征变化一个标准差时的预测变化。模型上线时也要带上训练时得到的缩放参数。[斯坦福大学 STATS 202，收缩方法](https://web.stanford.edu/class/stats202/notes/Model-selection/Shrinkage.html)

多项式特征往往一起变化。某一列很大的正权重，可能刚好和另一列很大的负权重在训练样本上抵消。样本稍有变化，这些权重就可能跟着变，训练点之间的预测也会变化。岭回归抑制这种相互抵消的大权重，可以减轻采样噪声带来的影响。收缩后的拟合也可能偏离真实关系，引入偏差。能不能改善预测，取决于预测的波动减少了多少。Lasso 采用绝对值惩罚 `λΣⱼ|βⱼ|`，部分斜率可以恰好变为零。这一节用平方惩罚，可以用最小二乘法求解。[斯坦福大学 STATS 202，岭回归与 Lasso](https://web.stanford.edu/class/stats202/notes/Model-selection/Shrinkage.html)

## 推导岭回归方程

`Z` 的每列均值为零，所以拟合值的均值等于 `a`。对目标函数求关于 `a` 的导数，得到 `2(a − ȳ)`，其中 `ȳ` 是训练目标的均值。令导数为零，得 `â = ȳ`。定义中心化后的目标 `y_c = y − ȳ·1`，然后求关于斜率的梯度，并令梯度为零。

```math
\nabla_\beta J=\frac{2}{n}Z^\top(Z\beta-y_c)+2\lambda\beta,
\qquad
(Z^\top Z+n\lambda I_p)\hat\beta=Z^\top y_c.
```

这里的 `I_p` 是 `p × p` 的单位矩阵。求解 `β̂` 的方程两边都是有 `p` 个元素的向量。假如两列特征完全相同，普通最小二乘可以在它们之间重新分配权重，预测值保持不变。 `λ > 0` 时，沿任意非零方向 `v` 的二次项系数都是 `‖Zv‖₂²/n + λ‖v‖₂² > 0`。所以即使特征列线性相关，岭回归的系数解仍然唯一。

看一个只有两行的例子。标准化后的单个特征取值为 `−1` 和 `1`，实际耗时为 `2` 分钟和 `6` 分钟。截距是 `4`，中心化后的目标是 `−2` 和 `2`。此时 `ZᵀZ = 2`，`Zᵀy_c = 4`，因此斜率为

```math
\hat\beta=\frac{4}{2+2\lambda}=\frac{2}{1+\lambda}.
```

不加惩罚时，预测耗时是 `2` 和 `6` 分钟。取 `λ = 1`，斜率从 `2` 降为 `1`，预测值向均值靠拢，变成 `3` 和 `5` 分钟。训练均方误差从零升到一平方分钟。此时依然沿用原来的斜率，会给目标函数增加四平方分钟的惩罚，因此带惩罚的目标函数更偏向较小的斜率。

## 拟合并比较七种惩罚强度

构建耗时模拟器使用归一化的负载 `x`，取值区间为 `[−1, 1]`，平均耗时为 `10 + 8x + 3x²` 分钟。每个观测值都加上独立的高斯噪声，均值为零，标准差为 `0.4` 分钟。训练集使用九个等间距负载，验证集在同一区间均匀抽取 120 个负载。回归模型使用模拟耗时和从 `x` 到 `x⁸` 的八个幂特征。模拟器里的系数只用于生成数据。七个候选都用相同的特征列、训练行和验证行。

代码通过增加 `p` 行，把岭回归写成一个最小二乘问题。先把原目标函数乘以 `n`，最小点保持不变。新增的行就对应乘过 `n` 的惩罚项 `nλ‖β‖₂²`。

```math
\left\|\begin{bmatrix}Z\\\sqrt{n\lambda}I_p\end{bmatrix}\beta-
\begin{bmatrix}y_c\\0_p\end{bmatrix}\right\|_2^2
=\|Z\beta-y_c\|_2^2+n\lambda\|\beta\|_2^2.
```

增广矩阵的形状为 `(n + p) × p`，增广后的目标向量有 `n + p` 个元素。把这个系统交给 `np.linalg.lstsq`，便可直接求解，无需显式构造 `ZᵀZ` 或对其求逆。随后，NumPy 的 `einsum` 计算每一行特征和拟合斜率向量的点积。[NumPy 最小二乘文档](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)

```python
import numpy as np


def simulate(rng, workloads):
    mean_duration = 10.0 + 8.0 * workloads + 3.0 * workloads**2
    return mean_duration + rng.normal(0.0, 0.4, size=workloads.size)


def features(workloads, degree):
    return np.vander(workloads, N=degree + 1, increasing=True)[:, 1:]


def fit_ridge(Z_train, y_centered, strength):
    n, p = Z_train.shape
    matrix = np.vstack((Z_train, np.sqrt(n * strength) * np.eye(p)))
    labels = np.concatenate((y_centered, np.zeros(p)))
    coefficients, *_ = np.linalg.lstsq(matrix, labels, rcond=None)
    return coefficients


def run():
    rng = np.random.default_rng(18)
    degree = 8
    strengths = np.array([0.0, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1, 1.0])
    x_train = np.linspace(-1.0, 1.0, 9)
    y_train = simulate(rng, x_train)
    x_val = rng.uniform(-1.0, 1.0, size=120)
    y_val = simulate(rng, x_val)

    # Fit preprocessing on training rows and reuse it on validation rows.
    X_train = features(x_train, degree)
    means = X_train.mean(axis=0)
    scales = X_train.std(axis=0)
    scales[scales == 0.0] = 1.0
    Z_train = (X_train - means) / scales
    Z_val = (features(x_val, degree) - means) / scales
    intercept = y_train.mean()
    y_centered = y_train - intercept

    # Score each candidate with ordinary MSE on the same validation rows.
    fits = []
    errors = []
    print("lambda    train_MSE  validation_MSE")
    for strength in strengths:
        coefficients = fit_ridge(Z_train, y_centered, strength)
        train_pred = intercept + np.einsum("ij,j->i", Z_train, coefficients)
        val_pred = intercept + np.einsum("ij,j->i", Z_val, coefficients)
        train_mse = np.mean((y_train - train_pred)**2)
        val_mse = np.mean((y_val - val_pred)**2)
        fits.append(coefficients)
        errors.append((train_mse, val_mse))
        print(f"{strength:>8g}  {train_mse:>9.3f}  {val_mse:>14.3f}")

    # Select once, then score only that fitted model on fresh test rows.
    chosen = int(np.argmin(np.array(errors)[:, 1]))
    x_test = rng.uniform(-1.0, 1.0, size=400)
    y_test = simulate(rng, x_test)
    Z_test = (features(x_test, degree) - means) / scales
    test_pred = intercept + np.einsum("ij,j->i", Z_test, fits[chosen])
    test_mse = np.mean((y_test - test_pred)**2)
    print(f"selected_lambda={strengths[chosen]:g}, test_MSE={test_mse:.3f}")
    return strengths, np.array(errors), chosen


if __name__ == "__main__":
    run()
```

这个例子需要 Python 和 NumPy，全程使用合成数据。用 NumPy 2.0.2 运行，得到以下结果。

```text
lambda    train_MSE  validation_MSE
       0      0.000           1.553
   1e-05      0.022           0.604
  0.0001      0.062           0.332
   0.001      0.090           0.270
    0.01      0.111           0.268
     0.1      0.519           0.541
       1      4.084           4.034
selected_lambda=0.01, test_MSE=0.238
```

<figure>
  <div class="figure-scroll" role="region" aria-label="岭回归验证曲线，可横向滚动" tabindex="0" style="overflow-x: auto;">
    <a href="/images/ai/regularization-model-selection/validation-curve-zh.webp">
      <img src="/images/ai/regularization-model-selection/validation-curve-zh.webp" width="1500" height="900" style="min-width: 640px;" alt="惩罚为零时，训练均方误差接近零，验证均方误差为 1.553。惩罚强度为 0.01 时，验证均方误差降到 0.268。继续加大惩罚，两种误差都会升高。" loading="lazy" decoding="async" />
    </a>
  </div>
  <figcaption>七种候选惩罚强度对应的训练和验证均方误差。高亮点是本次数据划分上的验证误差最小值。</figcaption>
</figure>

不加惩罚时，拟合曲线穿过所有训练观测点，但验证均方误差达到 1.553。惩罚强度取 0.01 时，训练误差升到 0.111，验证误差降到 0.268。惩罚强度加到 1 时，两种误差都超过 4，因为斜率受限太多，难以拟合耗时随负载的变化。0.001 和 0.01 之间的差距很小，只代表这一次划分的结果。换一组构建记录，两者的排名可能互换。

## 把选择和评估分开

在训练集上计算各特征的均值和标准差，并拟合截距和斜率。用验证集的普通均方误差选择超参数 `λ`，误差的单位是平方分钟。把惩罚也加到验证指标里，会改变不同候选分数的含义。我们关心的是耗时预测本身的误差。最后用测试集的 400 条新构建记录评估选中的模型，继续使用训练时确定的预处理参数。测试均方误差 0.238 对应的是这次拟合及这一批模拟测试数据。

样本较少时，一次划分得到的分数容易波动。做 k 折交叉验证时，把数据分成 k 份，每份轮流当一次验证集。各候选使用相同的划分，比较各折验证均方误差的平均值。每一折都在本折的训练数据上重新计算均值、标准差和其他需要从数据中学习的预处理参数，再用这些参数转换本折的验证数据。若同一个代码仓库的构建彼此相关，而任务是预测新仓库的构建耗时，就把同一个仓库的样本放在同一折。若任务是预测已知仓库未来的构建耗时，就用较早的构建训练，用较晚的构建验证。划分方式要贴合实际预测场景。[scikit-learn，数据泄漏](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage) · [scikit-learn，交叉验证](https://scikit-learn.org/stable/modules/cross_validation.html)

这个实验直接测试选出的那一次拟合。另一种做法是先用验证集选好训练方案，再把训练集和验证集合并，在合并后的数据上重新拟合一次，包括重新计算预处理参数，然后做测试。两种做法都要让测试数据独立于模型和预处理的选择。如果团队看过测试分数后又决定改动多项式次数或惩罚强度，就需要另一批独立的数据来评估修改后的方案。

## 本节要点

- 岭回归在训练均方误差上加了斜率平方惩罚，截距不受惩罚。
- 惩罚强度为正时，即使特征列线性相关，系数解也唯一。
- 合适的惩罚可以让训练误差上升、验证误差下降。收缩过度时，两种误差都可能上升。
- 在可用于训练的行上拟合预处理，用验证数据选择训练方案，对选中的模型做测试。

## 练习

1. 在两行数据的例子中取 `λ = 3`。求斜率、两个预测值和训练均方误差。
2. 一位同事先标准化所有特征行，再划分五折。应怎样调整流程？
3. 你想比较二次和八次多项式，而且还没有看过测试数据。怎样扩展模型选择流程？

## 参考答案

1. 斜率是 `2/(1 + 3) = 0.5`，截距仍为 `4`，所以预测值分别是 `3.5` 和 `4.5`。训练均方误差是 `(1.5² + 1.5²)/2 = 2.25` 平方分钟。
2. 先划分各折。每一折都用该折训练行计算均值和标准差，用这些参数转换训练和验证行，再拟合并评分。这样验证数据就不会参与拟合预处理参数。
3. 把每一组多项式次数和惩罚强度当作一个候选。各候选在相同的划分上拟合和评分，并用自己的特征拟合预处理参数。用验证分数选出一组，再用测试集评估选出的模型。
