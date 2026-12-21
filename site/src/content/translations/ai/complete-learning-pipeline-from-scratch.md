---
title: "11.6 从头实现一个完整学习流程"
description: "把锁定的测试集划分、折内预处理、经过检验的岭回归目标函数、交叉验证、重训和唯一一次测试评估组装成一个可复现的 NumPy 流程。"
lang: zh-CN
socialTitle: "从头实现一个完整学习流程"
socialDescription: "用 NumPy 搭建一个折内预处理、梯度经过检验、带交叉验证且只做一次测试评估的学习流程。"
draft: false
---

某运维团队希望根据 60 个遥测列，预测一台服务器机柜每天的能耗，单位为千瓦时（kWh）。一位分析师先用列均值填充缺失读数，再对每一列做标准化，保留与能耗相关性最高的 8 列，最后对岭回归模型做五折交叉验证。每个预处理步骤都一次性使用了全部 120 行开发数据。在本节后面构建的合成实验中，这份笔记本报告的交叉验证均方误差（MSE）为 4.605 kWh²。把相同的步骤放进每一折内部执行后，估计值升到 5.408，而最终模型在 100,000 条新生成数据上的误差为 5.666。笔记本里的每个函数都没有错。偏乐观的数字来自调用的先后顺序，以及每次调用拿到了哪些行。

本节把前面各节的内容组装成一个程序，其中每个阶段的输入、拟合状态和输出都有明确定义。本节假定读者已学过[训练集、验证集与测试集](/ai/training-validation-and-test-sets/)和[数据泄漏为什么会让结果失真](/ai/why-data-leakage-distorts-evaluation/)中关于划分与泄漏的讨论、第 10 章的梯度下降、[正则化与模型选择](/zh/ai/regularization-and-model-selection/)中的岭回归目标函数，以及[交叉验证与超参数搜索](/zh/ai/cross-validation-and-hyperparameter-search/)中的 K 折交叉验证。学完本节后，你应当能够完成以下四项任务。

- 把学习流程划分为若干阶段，并说明每个阶段可以用哪些行来学习。
- 实现缺失值填充、标准化和特征筛选，使每个统计量都在 `fit` 中学得，并在 `transform` 中复用。
- 推导带 L2 正则化、截距不受惩罚的平方误差目标函数的梯度，并用有限差分和闭式解加以验证。
- 执行折内交叉验证，在全部开发数据上重训，只对测试集评估一次，并记录这次运行，使他人能够复现。

## 阶段、拟合状态与数据边界

**学习流程**是一个有序的程序，把原始数据行转换成预测和评估结果。其中若干阶段要从数据中学习某些量。我们把这些量称为**拟合状态**：填充值、列均值和标准差、所选列的索引，以及模型权重。带拟合状态的阶段提供两种操作。`fit` 根据一组行计算状态。`transform`（对模型而言是 `predict`）把已保存的状态应用到任意行上，不学习任何东西。

一条规则决定报告的分数是否可信。对于每个分数，产生预测所用的拟合状态必须来自被评分集合之外的行，被评分的行只能经过 `transform` 和 `predict`。图 1 展示了本节示例中各条边界的位置。

<figure>
  <img src="/images/ai/learning-pipeline/pipeline-boundaries-zh.svg" alt="150 行数据划分为 120 行开发数据和 30 行锁定的测试数据。在 5 折交叉验证中，预处理和岭回归模型在 96 行上拟合，再对另外 24 行评分。选定 λ 后，流程在 120 行上重训，测试集只评分一次，最后记录这次运行。" width="480" height="384">
  <figcaption>图 1。示例流程中的数据边界。测试行一直锁定，直到最终模型产生；交叉验证中的每个拟合步骤只看到所在折的 96 行训练数据。</figcaption>
</figure>

整个程序分为五个阶段。

1. **定义问题并锁定测试行。** 一行代表一台机柜一天的数据，标签是以 kWh 计的能耗，输入是按固定顺序排列的 60 个数值列，缺失读数记为 `NaN`。固定随机种子，在计算任何统计量之前划出测试行。
2. **预处理**，其中的填充值、缩放统计量和所选列都从训练行学得。
3. **训练**，即最小化带正则化的经验风险。
4. **选择惩罚强度**，在开发数据上做 K 折交叉验证。
5. **重训、只评估一次并记录**这次运行。

## 从训练行学习预处理

设训练矩阵 `X` 有 `m` 行、`p` 列，第 `i` 行第 `j` 列的元素为 `xᵢⱼ`。令 `Oⱼ` 表示第 `j` 列有观测值的训练行集合。填充值 `cⱼ` 是这些观测值的均值，`x̄ᵢⱼ` 是用 `cⱼ` 替换缺失值之后的元素。标准化随后减去训练均值 `μⱼ`，再除以训练标准差 `σⱼ`，二者都根据填充后的列计算。

~~~math
c_j=\frac{1}{|O_j|}\sum_{i\in O_j}x_{ij},\qquad
\tilde x_{ij}=\frac{\bar x_{ij}-\mu_j^{\text{train}}}{\sigma_j^{\text{train}}}.
~~~

上标记录统计量的来源。验证行和测试行使用同一组 `cⱼ`、`μⱼ` 和 `σⱼ` 做变换。常数列（例如卡住的传感器）满足 `σⱼ = 0`。代码把小于 `10⁻¹²` 的标准差替换为 1，于是该列变成全零，不携带任何信息。代码还假定每一列在每个训练折中至少有一个观测值，生产版本应当检查这一条件。

第三个拟合步骤是**相关性筛选**，它保留与目标变化最一致的 `q` 列。令 `ȳ` 和 `s_y` 分别为目标在训练行上的均值和标准差。由于每个标准化后的列在训练行上均值为 0、标准差为 1，对 `j = 1, …, p`，下式的得分等于第 `j` 列与目标之间 Pearson 相关系数的绝对值。常数列得分为 0。

~~~math
\rho_j=\frac{1}{s_y}\left|\frac{1}{m}\sum_{i=1}^{m}\tilde x_{ij}\,(y_i-\bar y)\right|.
~~~

筛选之后，训练矩阵 `Z` 的形状为 `m × q`。填充值、均值和标准差只用到输入，所以在全部开发数据上拟合它们，会让验证输入影响变换，但不会透露验证标签。筛选会读取标签。在 59 个候选列、120 行数据的情况下，一些纯噪声列会偶然与能耗相关。如果相关系数是在包含某个验证折的行上计算的，这些列被选中的部分原因，就是它们恰好与随后给它们评分的那些行的标签吻合。Ambroise 和 McLachlan（2002）在基因表达分类器中记录了这种选择偏差。图 2 对比了两种顺序。

<figure>
  <img src="/images/ai/learning-pipeline/preprocessing-leakage-zh.svg" alt="上半部分：在泄漏的顺序中，填充值、均值、标准差和保留的 8 列都在全部 120 行开发数据上拟合，然后同时应用到 96 行训练数据和 24 行验证数据。下半部分：在折内拟合的顺序中，同样的状态只在 96 行训练数据上拟合，24 行验证数据只经过 transform。" width="480" height="340">
  <figcaption>图 2。泄漏的顺序在全部开发数据上一次性拟合预处理，因此验证行参与了列的挑选。折内拟合的顺序在每一折内部重新拟合预处理。</figcaption>
</figure>

## 训练目标及其检验

模型的预测为 `ŷ = Zw + b1`，其中 `w` 包含 `q` 个权重，`b` 是标量截距，`1` 是由 `m` 个 1 组成的向量。把残差向量记为 `r = Zw + b1 − y`，它有 `m` 个元素。这里的目标函数是 11.4 节岭回归目标函数的一半。减半不改变最小值点，并能去掉梯度中的系数 2。

~~~math
\begin{aligned}
J(w,b;\lambda)
  &=\frac{1}{2m}\lVert Zw+b\mathbf 1-y\rVert_2^2\\
  &\quad+\frac{\lambda}{2}\lVert w\rVert_2^2.
\end{aligned}
~~~

给 `w` 加上一个小向量 `δ`，残差变为 `r + Zδ`，平方范数变为 `‖r‖² + 2δᵀZᵀr + ‖Zδ‖²`。其中关于 `δ` 的线性项给出数据项的梯度 `Zᵀr/m`，惩罚项贡献 `λw`。把 `b` 平移 `ε` 会让每个残差都加上 `ε`，所以关于 `b` 的导数就是残差的均值。

~~~math
\begin{gathered}
\nabla_w J=\frac{1}{m}Z^\top r+\lambda w\in\mathbb R^{q},\\
\frac{\partial J}{\partial b}=\frac{1}{m}\mathbf 1^\top r=\frac{1}{m}\sum_{i=1}^{m}r_i.
\end{gathered}
~~~

截距不进入惩罚项。如果惩罚 `b`，随着 `λ` 增大，每个预测都会被拉向 0 kWh，而对于均值约为 50 的目标，这个值没有意义。由于标准化后的训练列均值为 0，令 `∂J/∂b = 0` 可得最优点处 `b = ȳ`。

梯度下降反复执行 `θ ← θ − η∇J`，其中 `θ = (w, b)` 把 `q + 1` 个参数排成一个向量。令 `A = [Z 1]` 为在 `Z` 右侧添加一列 1 得到的 `m × (q + 1)` 矩阵。由于 `J` 是二次函数，它的曲率是下式中的常数矩阵 `H`。取步长 `η = 1/L`，其中 `L` 是 `H` 的最大特征值，那么对这个凸目标函数，每一步都会让它下降。令梯度为零，可以得到精确最小值点 `θ*` 满足的线性方程组。

~~~math
\begin{gathered}
H=\frac{1}{m}A^\top A+\begin{bmatrix}\lambda I_q&0\\0&0\end{bmatrix},\\
H\theta^\star=\frac{1}{m}A^\top y.
\end{gathered}
~~~

标准化对这两种求解方式都有影响。原始的有信息列标准差从 0.5 到 400 不等，方差相差 `(400/0.5)² = 640,000` 倍；对最宽的列足够小的步长，几乎推不动最窄那一列的权重。训练列中心化之后，`H` 的非对角块为零，截距块等于 1，任何 `λ > 0` 都能使 `H` 可逆。若 `λ = 0` 且存在两列完全相同（例如重复接入的传感器），`H` 是奇异矩阵，闭式求解会失败。

手写的梯度可能存在符号或缩放错误，而训练损失照样在下降。**中心有限差分**沿单位向量 `eⱼ` 取步长 `h`，用两次目标函数求值来估计每个偏导数。

~~~math
\begin{gathered}
\hat g_j=\frac{J(\theta+h e_j)-J(\theta-h e_j)}{2h},\\
\text{relative error}=\frac{\lVert g-\hat g\rVert_2}{\lVert g\rVert_2+\lVert\hat g\rVert_2}.
\end{gathered}
~~~

对 `J(θ ± heⱼ)` 做泰勒展开，相减时偶数阶项相互抵消，剩下的误差与 `h²` 乘以三阶导数成正比。二次函数的三阶导数为零，因此剩余的差异来自浮点舍入，量级大约是机器精度（约 `2.2 × 10⁻¹⁶`）乘以 `J` 的大小再除以 `h`。检验应在随机参数向量处进行，那里的梯度远离零，并且要把截距也包括在内。

## 交叉验证、重训与唯一一次测试评估

开发集有 `N` 行，划分为验证折 `V₁, …, V_K`。对第 `k` 折，`f̂₋ₖ,λ` 表示用惩罚强度 `λ`、在 `Vₖ` 之外的开发数据上拟合的整个流程，包括预处理和岭回归模型。用 `k(i)` 表示包含第 `i` 行的折。交叉验证估计汇总全部开发数据上的平方误差，每一行都由没有见过它的流程来预测，选中的惩罚强度使这个估计在候选集合 `Λ` 上取最小值。

~~~math
\begin{gathered}
\hat R_{\mathrm{CV}}(\lambda)=\frac{1}{N}\sum_{i=1}^{N}\bigl(y_i-\hat f_{-k(i),\lambda}(x_i)\bigr)^2,\\
\hat\lambda=\arg\min_{\lambda\in\Lambda}\hat R_{\mathrm{CV}}(\lambda).
\end{gathered}
~~~

选定之后，用 `λ̂` 在全部 `N` 行开发数据上重训整个流程，再对 `n_test` 行测试数据评分一次。令 `eᵢ` 为测试行 `i` 上的平方误差，`s_e` 为这些误差的样本标准差。如果测试行是从部署总体中独立抽取的，标准误描述的是：对这个固定模型而言，换一批同样大小的测试样本，测试 MSE 会有多大波动。

~~~math
\hat R_{\text{test}}=\frac{1}{n_{\text{test}}}\sum_{i\in T}e_i,\qquad
\widehat{\mathrm{SE}}=\frac{s_e}{\sqrt{n_{\text{test}}}}.
~~~

如果某个测试分数引出了又一次建模改动，它就成了又一个验证分数。每次测试评估都要记录下来，同时记录随机种子、划分的指纹、候选网格、选中的惩罚强度、拟合状态和各项指标。

## 算例：合成机柜数据

这个实验要回答：每种交叉验证估计与部署模型的实际误差相差多少。数据集是合成的：由下面的脚本生成 150 行、60 列。列编号沿用代码中从 0 开始的索引。第 0 到 3 列携带信号，原始单位下的均值分别为 2000、10、60 和 3，标准差分别为 400、2、15 和 0.5。若用 `zⱼ` 表示以第 `j` 列自身标准差为单位度量的值，目标为 `50 + 2.0z₀ − 1.5z₁ + 1.0z₂ + 0.8z₃` 加上标准差为 2 kWh 的高斯噪声。第 4 到 58 列是相互独立的噪声，第 59 列是固定为 1 的卡住的传感器，每个元素以 0.05 的概率缺失。即使模型知道真实系数并看到全部读数，期望 MSE 仍为 4 kWh²。噪声列远多于有信息的列，这让相关性筛选有很多机会偶然选中某一列。基线对每一行都预测开发数据的均值。由于数据是合成的，脚本还能在同一生成器产生的 100,000 条新数据上测量最终模型的误差。实际项目没有这样的参照。

脚本需要 Python 3 和 NumPy，不读取任何文件，也不需要网络连接。

~~~python
import hashlib
import json

import numpy as np

SEED = 7
N_TEST = 30                           # 在任何其他步骤之前隔离的行数
K_FOLDS = 5
N_KEEP = 8                            # 相关性筛选保留的列数
LAMBDAS = np.logspace(-3, 1, 9)       # 候选 L2 惩罚强度，0.001 ... 10


def make_data(n=150, p=60, seed=SEED):
    """合成机柜能耗数据：4 个有信息的列、55 个噪声列、1 个卡住的传感器。"""
    rng = np.random.default_rng(seed)
    center = np.array([2000.0, 10.0, 60.0, 3.0])      # 原始单位相差几个数量级
    spread = np.array([400.0, 2.0, 15.0, 0.5])
    X = rng.normal(size=(n, p))                       # (n, p)
    signal = X[:, :4] @ np.array([2.0, -1.5, 1.0, 0.8])
    X[:, :4] = center + spread * X[:, :4]
    X[:, -1] = 1.0                                    # 卡住的传感器方差为零
    y = 50.0 + signal + rng.normal(0.0, 2.0, n)       # 目标单位为 kWh，形状 (n,)
    X[rng.random((n, p)) < 0.05] = np.nan             # 随机缺失 5% 的读数
    return X, y


class Preprocessor:
    """缺失值填充、标准化与筛选。只有 fit() 会学习统计量。"""

    def __init__(self, n_keep):
        self.n_keep = n_keep

    def fit(self, X, y):
        self.fill_ = np.nanmean(X, axis=0)                      # (p,) 填充值
        X = np.where(np.isnan(X), self.fill_, X)
        self.mu_ = X.mean(axis=0)                               # (p,)
        sd = X.std(axis=0)
        self.sd_ = np.where(sd < 1e-12, 1.0, sd)                # 零方差保护
        Z = (X - self.mu_) / self.sd_
        yc = y - y.mean()
        corr = np.abs((Z * yc[:, None]).mean(axis=0)) / yc.std()  # |Pearson r|；常数列为 0
        self.keep_ = np.sort(np.argsort(-corr, kind="stable")[: self.n_keep])
        return self

    def transform(self, X):
        X = np.where(np.isnan(X), self.fill_, X)
        return ((X - self.mu_) / self.sd_)[:, self.keep_]      # (行数, n_keep)


def objective(w, b, Z, y, lam):
    r = Z @ w + b - y                                           # 残差，(m,)
    return 0.5 * np.mean(r**2) + 0.5 * lam * (w @ w)            # b 不受惩罚


def gradient(w, b, Z, y, lam):
    r = Z @ w + b - y
    return Z.T @ r / len(y) + lam * w, r.mean()                 # (q,)，标量


def curvature(Z, lam):
    """目标函数关于 (w, b) 的 Hessian；最后一行和最后一列对应 b。"""
    A = np.column_stack([Z, np.ones(len(Z))])                   # (m, q+1)
    H = A.T @ A / len(Z)
    H[:-1, :-1] += lam * np.eye(Z.shape[1])
    return A, H


def fit_ridge(Z, y, lam, tol=1e-10, max_steps=20_000):
    _, H = curvature(Z, lam)
    step = 1.0 / np.linalg.eigvalsh(H).max()                    # 步长 1/L 保证每步下降
    w, b = np.zeros(Z.shape[1]), 0.0
    for _ in range(max_steps):
        gw, gb = gradient(w, b, Z, y, lam)
        if np.sqrt(gw @ gw + gb * gb) < tol:
            break
        w, b = w - step * gw, b - step * gb
    return w, b


def gradient_check(Z, y, lam, h=1e-6):
    rng = np.random.default_rng(SEED)
    w, b = rng.normal(size=Z.shape[1]), 0.3
    gw, gb = gradient(w, b, Z, y, lam)
    numeric = []
    for j in range(len(w) + 1):                                 # 中心差分，每次扰动一个坐标
        e = np.zeros(len(w) + 1)
        e[j] = h
        f_plus = objective(w + e[:-1], b + e[-1], Z, y, lam)
        f_minus = objective(w - e[:-1], b - e[-1], Z, y, lam)
        numeric.append((f_plus - f_minus) / (2 * h))
    analytic = np.append(gw, gb)
    numeric = np.array(numeric)
    return np.linalg.norm(analytic - numeric) / (np.linalg.norm(analytic) + np.linalg.norm(numeric))


def kfold(n, k, seed):
    return np.array_split(np.random.default_rng(seed).permutation(n), k)


def cv_mse(X, y, lam, folds, leaky):
    shared = Preprocessor(N_KEEP).fit(X, y) if leaky else None  # 泄漏版：拟合时也用了验证行
    total = 0.0
    for i, valid in enumerate(folds):
        train = np.concatenate(folds[:i] + folds[i + 1:])
        prep = shared if leaky else Preprocessor(N_KEEP).fit(X[train], y[train])
        w, b = fit_ridge(prep.transform(X[train]), y[train], lam)
        total += np.sum((prep.transform(X[valid]) @ w + b - y[valid]) ** 2)
    return total / len(y)


def main():
    X, y = make_data()
    test, dev = np.split(np.random.default_rng(SEED).permutation(len(y)), [N_TEST])
    X_dev, y_dev = X[dev], y[dev]
    assert X_dev.shape == (120, 60) and X[test].shape == (30, 60)
    assert not set(test) & set(dev)

    # 在任何模型比较之前，先用前 96 行开发数据做自检。
    prep = Preprocessor(N_KEEP).fit(X_dev[:96], y_dev[:96])
    Z = prep.transform(X_dev[:96])
    assert Z.shape == (96, N_KEEP) and np.allclose(Z.mean(axis=0), 0)
    rel = gradient_check(Z, y_dev[:96], lam=0.1)
    A, H = curvature(Z, 0.1)
    exact = np.linalg.solve(H, A.T @ y_dev[:96] / len(Z))       # 闭式解
    w, b = fit_ridge(Z, y_dev[:96], 0.1)
    gap = np.abs(np.append(w, b) - exact).max()
    print(f"gradient check relative error: {rel:.1e}")
    print(f"max |gradient descent - closed form|: {gap:.1e}")
    assert rel < 1e-6 and gap < 1e-6

    folds = kfold(len(y_dev), K_FOLDS, SEED + 1)
    scores = {name: np.array([cv_mse(X_dev, y_dev, lam, folds, leaky) for lam in LAMBDAS])
              for name, leaky in [("leaky", True), ("fold-local", False)]}
    print("lambda    leaky CV  fold-local CV")
    for lam, s_leak, s_fold in zip(LAMBDAS, scores["leaky"], scores["fold-local"]):
        print(f"{lam:<9.3g} {s_leak:8.3f} {s_fold:14.3f}")
    best = {name: float(LAMBDAS[np.argmin(s)]) for name, s in scores.items()}
    print(f"selected lambda: leaky={best['leaky']:g}, fold-local={best['fold-local']:g}")

    # 用全部开发数据按折内选出的 λ 重训，然后对测试集只评分一次。
    lam = best["fold-local"]
    prep = Preprocessor(N_KEEP).fit(X_dev, y_dev)
    w, b = fit_ridge(prep.transform(X_dev), y_dev, lam)
    train_mse = float(np.mean((prep.transform(X_dev) @ w + b - y_dev) ** 2))
    sq_err = (prep.transform(X[test]) @ w + b - y[test]) ** 2
    test_mse, test_se = float(sq_err.mean()), float(sq_err.std(ddof=1) / np.sqrt(N_TEST))
    baseline = float(np.mean((y_dev.mean() - y[test]) ** 2))
    X_new, y_new = make_data(n=100_000, seed=SEED + 100)       # 只有合成数据才能这样做
    fresh_mse = float(np.mean((prep.transform(X_new) @ w + b - y_new) ** 2))
    record = {
        "seed": SEED, "n_dev": len(dev), "n_test": len(test), "k_folds": K_FOLDS,
        "test_ids_sha256": hashlib.sha256(np.sort(test).tobytes()).hexdigest()[:12],
        "n_keep": N_KEEP, "lambda": lam, "kept_columns": prep.keep_.tolist(),
        "cv_mse": {name: round(float(s.min()), 3) for name, s in scores.items()},
        "train_mse": round(train_mse, 3), "test_mse": round(test_mse, 3),
        "test_se": round(test_se, 3), "baseline_test_mse": round(baseline, 3),
        "fresh_mse": round(fresh_mse, 3),
        "numpy": np.__version__,
    }
    for key, value in record.items():                          # 每行一个 JSON 值
        print(f"{key}: {json.dumps(value)}")


if __name__ == "__main__":
    main()
~~~

泄漏版与折内版两次运行共用同一组折、同一个候选网格和同一份模型代码，因此二者唯一的差别是预处理的顺序。用 Python 3.11.4 和 NumPy 2.4.6 运行脚本，输出如下。NumPy 2.0.2 输出的数值相同，只有版本号那一行不同。

~~~text
gradient check relative error: 2.0e-09
max |gradient descent - closed form|: 6.0e-11
lambda    leaky CV  fold-local CV
0.001        4.657          5.408
0.00316      4.654          5.409
0.01         4.644          5.414
0.0316       4.620          5.433
0.1          4.605          5.532
0.316        4.876          6.018
1            6.339          7.546
3.16         9.160          9.969
10          11.545         11.900
selected lambda: leaky=0.1, fold-local=0.001
seed: 7
n_dev: 120
n_test: 30
k_folds: 5
test_ids_sha256: "affa3e409698"
n_keep: 8
lambda: 0.001
kept_columns: [0, 1, 2, 17, 27, 28, 29, 44]
cv_mse: {"leaky": 4.605, "fold-local": 5.408}
train_mse: 3.976
test_mse: 6.619
test_se: 1.563
baseline_test_mse: 10.254
fresh_mse: 5.666
numpy: "2.4.6"
~~~

两项自检都在任何比较开始之前通过。梯度的相对误差 `2.0 × 10⁻⁹` 与舍入误差的量级相符，梯度下降与闭式解的差距在 `6.0 × 10⁻¹¹` 以内。

<figure>
  <img src="/images/ai/learning-pipeline/cv-leakage-curves-zh.svg" alt="折线图，横轴为对数刻度的 λ，从 0.001 到 10，纵轴为实测的交叉验证 MSE。泄漏的曲线在每个 λ 处都低于折内曲线，最小值 4.605 出现在 λ 为 0.1 处。折内曲线的最小值 5.408 出现在 λ 为 0.001 处。5.666 处的虚线表示最终模型在 10 万条新数据上的误差。" width="480" height="318">
  <figcaption>图 3。根据脚本输出绘制的交叉验证 MSE 实测值。在每个惩罚强度下，泄漏的曲线都位于折内曲线下方，两条曲线的最小值都低于最终模型在新数据上的误差。</figcaption>
</figure>

图 3 画出了上面的表格。泄漏的估计比最终模型在新数据上的误差低 1.061 kWh²（5.666 − 4.605），折内估计低 0.258。仅凭一份合成开发样本，无法判断剩下的 0.258 中有多少来自偶然。泄漏还把选中的惩罚强度从 0.001 变成了 0.1，所以泄漏的笔记本会报告错误的数字，并用另一个惩罚强度重训。

折内选出的值位于网格的下边界。曲线在那里是平的，另外用 `λ` 等于 `10⁻⁴`、`10⁻⁵` 和 `10⁻⁶` 调用 `cv_mse`，返回的也都是 5.408。如果曲线更陡，选中边界值就意味着网格可能漏掉了最小值。保留的列包括 4 个有信息列中的 3 个，以及 5 个噪声列。真实系数最小的第 3 列被漏选。训练 MSE 为 3.976，低于噪声下限 4，说明拟合出的模型吸收了一部分噪声。

测试 MSE 为 6.619，标准误为 1.563。两倍标准误的粗略区间约为 3.5 到 9.7，包含新数据上的误差 5.666，所以 30 行测试数据无法区分 5.4 和 5.7。在同样这些行上，模型的误差比基线的 10.254 低 3.635 kWh²。测试集确认了模型优于基线，而交叉验证表格基于四倍的行数，展示了惩罚强度如何影响误差。

## 工程判断

亲手编写流程，可以看清每个阶段负责什么，还能得到一份参考实现，用来测试库中的流程。在生产环境中，使用维护良好的流程抽象，把预处理和模型打包在一起，并在每一折内重新拟合整个包，可以减少连接错误。手写阶段适合教学、库中没有提供的预处理，以及排查两种实现之间的差异。下表中的错误都会产生看似合理的数字，而且不会抛出异常。

<div class="table-scroll" role="region" aria-label="流程中的静默错误、表现与检查方法" tabindex="0">

| 错误 | 你会观察到 | 能发现它的检查 |
| --- | --- | --- |
| 目标以形状 `(m, 1)` 存储 | 残差广播成 `m × m` 矩阵，损失仍是一个正数 | 断言 `y.ndim == 1` 且 `r.shape == (m,)` |
| 截距被纳入惩罚 | 随着 `λ` 增大，预测向 0 收缩 | 用很大的 `λ` 拟合，检查预测是否趋近 `ȳ` |
| 在划分之前拟合预处理 | 交叉验证误差低于后续数据上的误差 | 并排运行泄漏版和折内版，如图 3 所示 |
| 用测试集在多个版本中做选择 | 报告的测试误差随每次修改而下降 | 记录每次测试评估，每个最终候选只允许一次 |
| 拟合状态与权重分开保存 | 相同输入下，线上预测与线下预测不一致 | 把 `fill_`、`mu_`、`sd_`、`keep_`、`w` 和 `b` 一起保存，并重放一批已存储的数据 |

</div>

最后一行描述的是**训练与服务偏差**：如果服务根据线上流量重新计算均值，或按另一种顺序加载列，模型收到的输入就与它拟合时的输入不同。应把拟合状态与权重放在一起做版本管理，并在发布前用一批固定数据比较服务预测与线下流程的预测。

对于高风险用途，例如留有安全余量的电力供应规划、药物剂量或信贷决策，应在测试评估之前确定验收阈值，用来自部署总体和部署时段的数据评估，检查错误代价高的子群体中的误差，在发布后持续监控误差，并把输入超出开发数据范围的预测交给人工复核。没有泄漏的流程，能让每个报告的数字估计它所声称的量，适用范围是产生这些数据的总体。它无法证明历史数据能代表未来的情况。

## 学习检查

- 每个拟合得到的量，从填充值到所选列的索引，都必须来自使用它的那次评估的训练行。被评分的行只经过 `transform` 和 `predict`。
- 依赖标签的预处理泄漏得最直接。在合成示例中，在折外做筛选使最终模型的误差被低估了 1.061 kWh²，折内估计则只低估 0.258。
- 在随机点上用中心差分检验手写梯度；如果存在闭式解，把优化器的结果与它比较。
- 在计算任何统计量之前锁定测试行，只对它们评分一次，并把随机种子、划分指纹、超参数、拟合状态和各项指标一起保存。

### 练习

1. 某个训练折的一列取值为 2、4、6、8，一个验证行在该列的取值为 9。用训练折的统计量（总体标准差）对这个验证值做标准化。再用全部五个值计算的统计量重新标准化一次，并解释二者的差异。
2. 一位同事用 `y_train = data[:, -1:]` 加载目标，因此 `y_train` 的形状为 `(96, 1)`，然后计算 `r = Z @ w + b - y_train`，再计算 `loss = 0.5 * np.mean(r**2)`。写出 `r` 的形状，解释为什么计算损失的那一行不会报错，并给出一种修正方法和一条断言。
3. 某团队在全部 120 行开发数据上筛选列，然后做交叉验证、重训，并对测试集评分一次。(a) 判断交叉验证 MSE 和测试 MSE 中哪一个有偏。(b) 看到测试 MSE 之后，团队想把 `N_KEEP` 从 8 改为 20，并报告新的测试 MSE。说明问题所在，并提出一套做法。

### 参考解答

1. 用训练统计量时，`μ = 5`，`σ = √((9 + 1 + 1 + 9)/4) = √5 ≈ 2.236`，该值变为 `(9 − 5)/2.236 ≈ 1.789`。用全部五个值时，`μ = 5.8`，`σ = √(32.8/5) ≈ 2.561`，该值变为 `(9 − 5.8)/2.561 ≈ 1.249`。把验证值纳入计算，会把均值拉向它并扩大离散程度，所以与没有用它训练的模型相比，这一行看起来少了约 0.54 个标准单位的异常程度。
2. `Z @ w` 的形状为 `(96,)`，减去一个 `(96, 1)` 的数组会广播成 `(96, 96)`。每个预测都与每个目标配对，这些平方值的均值是一个有限且看似合理的数。用 `data[:, -1]` 加载目标或调用 `ravel()`，并断言 `y_train.ndim == 1` 且 `r.shape == (96,)`。
3. (a) 交叉验证 MSE 偏乐观，选出的惩罚强度也可能有误。测试行没有影响任何拟合状态，所以测试 MSE 对被评分的那个模型仍是公平的估计。(b) 根据测试结果修改 `N_KEEP`，会把测试集变成验证集。应把 `N_KEEP` 当作超参数，在开发数据上用折内交叉验证与 `λ` 联合搜索（`N_KEEP` 取两个值时共 9 × 2 = 18 个候选、90 次拟合），重训胜出的设置，再在没有参与任何决策的测试行上评分一次。如果原测试集已经影响过选择，在给出最终结论之前，需要收集新的测试数据。

### 参考文献

- Christophe Ambroise 与 Geoffrey J. McLachlan（2002）。[Selection bias in gene extraction on the basis of microarray gene-expression data](https://doi.org/10.1073/pnas.102102699)。*Proceedings of the National Academy of Sciences*，99(10)，6562–6566。
- Shachar Kaufman、Saharon Rosset、Claudia Perlich 与 Ori Stitelman（2012）。[Leakage in data mining: Formulation, detection, and avoidance](https://doi.org/10.1145/2382577.2382579)。*ACM Transactions on Knowledge Discovery from Data*，6(4)，1–21。

### 延伸阅读

- Trevor Hastie、Robert Tibshirani 与 Jerome Friedman（2009）。[*The Elements of Statistical Learning*](https://hastie.su.domains/ElemStatLearn/)，第 2 版，Springer。第 7 章 Model Assessment and Selection。

12.1 节《线性回归与最小二乘法》将单独研究这个流程核心的模型：最小化平方误差在几何上意味着什么，以及最小二乘解何时存在且唯一。
