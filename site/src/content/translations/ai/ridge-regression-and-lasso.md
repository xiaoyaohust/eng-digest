---
title: "岭回归与 Lasso"
description: "用 SVD 推导岭回归的收缩，用软阈值推导 Lasso 的精确零系数，在 NumPy 中实现两者，并在不泄漏数据的前提下用交叉验证选择惩罚强度。"
lang: zh-CN
socialTitle: "岭回归与 Lasso"
socialDescription: "理解 L2 惩罚为何收缩每个权重，L1 惩罚为何把部分权重变成精确的零，以及如何在两者之间选择。"
draft: false
---

某楼宇管理员根据 20 个记录通道预测每天的供暖能耗：两支并排安装的室外温度计、风速、日照时数、楼内人数，以及 15 个与供暖无关的日志通道。可用的记录只有 40 个冬日。普通最小二乘法（OLS）拟合这些天的均方误差（MSE）为 166 kWh²。在同一个合成数据生成器产生的 2,000 个新日子上，它的 MSE 为 818 kWh²。两支温度计携带的信息几乎相同，数据很难确定权重应该怎样在它们之间分配，而每个无关通道都得到一个拟合噪声的非零权重。

岭回归和 Lasso 通过对权重的大小收取代价来处理这些问题。本节以[线性回归与最小二乘法](/zh/ai/linear-regression-and-ordinary-least-squares/)和[正则化与模型选择](/zh/ai/regularization-and-model-selection/)为起点，前者说明了共线特征如何放大权重的方差，后者讲过如何调节惩罚强度。本节还要用到第二篇中的奇异值分解（SVD）和最大后验（MAP）估计。学完本节后，你应当能够完成以下四项任务。

- 建立带惩罚的回归，只用训练集做标准化，并且不惩罚截距。
- 推导岭回归的解，并用 SVD 解释它在每个方向上收缩多少。
- 从几何和代数两方面解释 Lasso 为什么产生精确的零，并用坐标下降计算这些解。
- 用交叉验证选择惩罚强度，并判断一个问题适合 OLS、岭回归还是 Lasso。

## 尺度与截距

惩罚项比较的是权重的大小，而权重的大小取决于单位。把风速从 m/s 改记为 km/h，这一列会乘以 3.6，权重则除以 3.6，因此该权重的绝对值惩罚缩小为原来的 1/3.6，平方惩罚缩小为约 1/13，预测却保持不变。把每一列标准化为均值 0、标准差 1，就能消除这种依赖。均值和标准差只由训练集的行计算，再用同一组数值变换验证集和测试集的行。在交叉验证中，每一折都要重新计算它们。

截距 `b` 不放进惩罚项。如果惩罚截距，给每个目标值加上一个常数，就不再等于给每个预测值加上同一个常数。设 `X ∈ ℝⁿˣᵈ` 为标准化后的训练特征，不含全 1 列；`y_raw ∈ ℝⁿ` 为目标值，均值为 `ȳ`；`Ω(w)` 为对权重 `w ∈ ℝᵈ` 的任意惩罚。由于 `X` 的每一列之和为零，对 `b` 的导数不含 `w`。

~~~math
\begin{gathered}
\min_{b,w}\ \tfrac12\lVert y_{\text{raw}}-b\mathbf 1-Xw\rVert_2^2+\lambda\,\Omega(w),\\
\frac{\partial}{\partial b}=-\mathbf 1^\top(y_{\text{raw}}-b\mathbf 1-Xw)=-n(\bar y-b),\\
\hat b=\bar y.
\end{gathered}
~~~

无论采用哪种惩罚，截距都等于训练均值。下文中 `y = y_raw − ȳ1` 是中心化后的目标向量，只剩下 `w` 需要求解。**惩罚强度** `λ ≥ 0` 是 `Ω` 的系数，`λ = 0` 时回到 OLS。

这里的损失是残差平方和的一半，是对各行求和，所以同一个 `λ` 相对于损失的作用会随 `n` 增大而减弱。各软件的约定并不相同。scikit-learn 中 `Ridge` 的 `alpha` 就等于这里的 `λ`，而它的 `Lasso` 把损失除以 `n`，因此对应 `alpha = λ/n`。前面讲正则化的那一节也对损失取了平均，所以那里的惩罚强度等于 `λ/n`。

## 岭回归

岭回归惩罚权重的欧几里得范数的平方。梯度是一个有 `d` 个分量的向量，令它为零得到一个线性方程组。

~~~math
\begin{aligned}
J_{\text{ridge}}(w)&=\tfrac12\lVert y-Xw\rVert_2^2+\tfrac{\lambda}{2}\lVert w\rVert_2^2,\\
\nabla J_{\text{ridge}}(w)&=-X^\top(y-Xw)+\lambda w=0\\
&\iff(X^\top X+\lambda I_d)\,w=X^\top y,\\
\hat w_{\text{ridge}}&=(X^\top X+\lambda I_d)^{-1}X^\top y.
\end{aligned}
~~~

矩阵 `XᵀX + λI_d` 的形状为 `d × d`。为了说明它可逆，任取非零的 `v ∈ ℝᵈ` 和 `λ > 0`。

~~~math
v^\top(X^\top X+\lambda I_d)v=\lVert Xv\rVert_2^2+\lambda\lVert v\rVert_2^2>0.
~~~

因此这个矩阵正定。它也是目标函数的 Hessian 矩阵，所以目标函数严格凸，最小值点唯一；即使存在重复的列，或者 `d > n` 使 `XᵀX` 奇异，结论依然成立。

SVD 能说明惩罚起了什么作用。写出瘦 SVD `X = UΣVᵀ`，左奇异向量为 `u_j ∈ ℝⁿ`，奇异值为 `σ_j ≥ 0`，右奇异向量为 `v_j ∈ ℝᵈ`。于是 `Xᵀy = VΣUᵀy`，对形如 `w = Va` 的向量，岭回归方程组的左边变为 `V(Σ² + λI)a`。令两边相等，得到 `a = (Σ² + λI)⁻¹ΣUᵀy`。方向 `j` 上的分量是 `σ_j u_jᵀy/(σ_j² + λ)`，下式把它写成 OLS 系数 `u_jᵀy/σ_j` 乘以一个**收缩因子**。

~~~math
\begin{gathered}
\hat w_{\text{ridge}}=\sum_{j:\,\sigma_j>0}\frac{\sigma_j^2}{\sigma_j^2+\lambda}\cdot\frac{u_j^\top y}{\sigma_j}\,v_j,\\
\operatorname{df}(\lambda)=\operatorname{tr}\!\left[X(X^\top X+\lambda I_d)^{-1}X^\top\right]\\
=\sum_j\frac{\sigma_j^2}{\sigma_j^2+\lambda}.
\end{gathered}
~~~

由于 `σ_j² = ‖Xv_j‖²`，每个奇异值的平方衡量训练输入沿 `v_j` 变化多大。`σ_j²` 远大于 `λ` 的方向几乎保留全部 OLS 系数，`σ_j² = λ` 的方向保留一半，`σ_j²` 远小于 `λ` 的方向被压到接近零。对两支读数几乎相同的温度计来说，强方向是两者之和，弱方向是两者之差。设噪声方差为 `σ_ε²`，沿 `v_j` 的 OLS 系数的方差为 `σ_ε²/σ_j²`。岭回归把这个方差乘以收缩因子的平方，从而消除弱方向上的大部分方差。代价是偏差，因为系数的期望也乘上了这个因子。

这些因子之和 `df(λ)` 称为**有效自由度**，也就是把 `y` 映射为拟合值的那个矩阵的迹。当 `X` 列满秩且 `λ = 0` 时它等于 `d`，并随 `λ` 增大趋向 0。对 `σ_j > 0` 的方向，任何有限的 `λ` 都不会使因子变为零，所以岭回归的权重平滑收缩，除巧合之外都保持非零。

## Lasso

Lasso 把范数的平方换成绝对值之和。

~~~math
\begin{gathered}
J_{\text{lasso}}(w)=\tfrac12\lVert y-Xw\rVert_2^2+\lambda\lVert w\rVert_1,\\
\lVert w\rVert_1=\sum_{j=1}^{d}\lvert w_j\rvert.
\end{gathered}
~~~

这个目标函数是凸的，只要有权重为零，它的惩罚项在那里就有一个尖点。从几何角度看，每个带惩罚的解同时也是在预算约束下使残差平方和最小的解，岭回归的约束为 `‖w‖₂ ≤ t`，Lasso 的约束为 `‖w‖₁ ≤ t`，其中 `t` 是该解的范数。约束问题的解，就是不断扩大的误差等高线首次碰到预算区域的那个点。图 1 针对同一个双特征问题画出了两种情形。

<figure>
  <img src="/images/ai/ridge-regression-lasso/constraint-geometry-zh.svg" alt="两个正方形面板，坐标轴为 w₁ 和 w₂，画有相同的椭圆误差等高线，中心是位于右上方的 OLS 估计。左图为岭回归：加粗的等高线与半径为 1 的圆盘相切于 (0.95, 0.32)。右图为 Lasso：加粗的等高线碰到菱形的顶点 (1, 0)，此处 w₂ 等于 0。" width="480" height="316">
  <figcaption>图 1。围绕同一个 OLS 估计 (2.3, 1.2) 的误差等高线与两种预算区域相遇。岭回归圆盘上的切点不在坐标轴上。Lasso 菱形的切点落在顶点，因此 w₂ 精确为零。</figcaption>
</figure>

菱形的顶点位于坐标轴上，而且等高线在相当大的位置范围内都会碰到同一个顶点。圆盘没有顶点，只有等高线恰好对准时才会得到零权重。Lasso 并不总是产生零：等高线也可能与菱形的一条边相切，这时两个权重都非零。

特征标准正交，即 `XᵀX = I_d` 时，代数推导最简单。此时 OLS 估计为 `z = Xᵀy`，目标函数拆成每个权重各自的一个小问题。当 `w_j ≠ 0` 时，`|w_j|` 的导数就是 `w_j` 的符号。在零点，斜率取 `[−1, 1]` 中任何值的直线都不会高过 `|w_j|`。这些斜率称为**次梯度**；只要 0 属于目标函数在某点的次梯度，该点就是最小值点。

~~~math
\begin{gathered}
\min_{w_j}\ \tfrac12(w_j-z_j)^2+\lambda\lvert w_j\rvert,\\
\hat w_j>0:\ \hat w_j=z_j-\lambda,\ \text{if } z_j>\lambda,\\
\hat w_j<0:\ \hat w_j=z_j+\lambda,\ \text{if } z_j<-\lambda,\\
\hat w_j=0:\ 0\in-z_j+\lambda[-1,1],\ \text{if } \lvert z_j\rvert\le\lambda.
\end{gathered}
~~~

三种情形合并为**软阈值**算子 `S_λ`，下面同时列出相同特征下岭回归的解。

~~~math
\begin{gathered}
\hat w_j^{\text{lasso}}=S_\lambda(z_j)=\operatorname{sign}(z_j)\max(\lvert z_j\rvert-\lambda,0),\\
\hat w_j^{\text{ridge}}=\frac{z_j}{1+\lambda}.
\end{gathered}
~~~

无论权重多小，绝对值惩罚的拉力始终等于 `λ`，因此在 `z_j` 较小时它能把权重压在零上。岭回归的拉力 `λw_j` 随 `w_j` 接近零而减弱，所以只要 `z_j` 非零，权重就非零。

下面做一次手算。取四行数据，目标值为 8、6、3、3，均值为 5，两个中心化的标准正交列为 `x₁ = ½(1, 1, −1, −1)` 和 `x₂ = ½(1, −1, 1, −1)`。于是 `z₁ = ½(8 + 6 − 3 − 3) = 4`，`z₂ = ½(8 − 6 + 3 − 3) = 1`。取 `λ = 1.5`，三种估计如下。

~~~math
\begin{gathered}
\hat w^{\text{ols}}=(4,\ 1),\\
\hat w^{\text{ridge}}=\left(\tfrac{4}{2.5},\ \tfrac{1}{2.5}\right)=(1.6,\ 0.4),\\
\hat w^{\text{lasso}}=(4-1.5,\ 0)=(2.5,\ 0).
\end{gathered}
~~~

岭回归把每个权重保留 40%，两者仍为 4 比 1。Lasso 从第一个权重中减去 1.5，并把第二个权重变成精确的零。图 2 在两条收缩函数上标出了这些值。

<figure>
  <img src="/images/ai/ridge-regression-lasso/shrinkage-functions-zh.svg" alt="惩罚后的估计随 OLS 估计 z 变化的折线图，z 从 −5 到 5，λ 为 1.5。OLS 是虚线对角线。岭回归是过原点、斜率为 0.4 的直线。Lasso 在 z 介于 −1.5 和 1.5 之间时恒为零，在此之外与对角线平行。z = 1 和 z = 4 处的圆点标出 OLS、岭回归和 Lasso 的取值：1、0.4、0 以及 4、1.6、2.5。" width="480" height="362">
  <figcaption>图 2。特征标准正交且 λ = 1.5 时，惩罚后的估计随 OLS 估计 z 的变化。圆点标出手算例子中的 z = 1 和 z = 4。岭回归按比例缩小每个估计，Lasso 平移较大的估计并把较小的估计置零。</figcaption>
</figure>

各列相关时，权重相互影响，没有类似的闭式解。**坐标下降**每次只更新一个权重，其余保持固定。把含有 `w_j` 的项合并，得到 `½‖x_j‖²w_j² − ρ_j w_j + λ|w_j|`，其中 `ρ_j` 是列 `x_j` 与不含特征 `j` 时的残差的内积。它的最小值点仍由软阈值给出。

~~~math
\begin{gathered}
\rho_j=x_j^\top\Bigl(y-\sum_{k\ne j}x_k w_k\Bigr),\\
w_j\leftarrow\frac{S_\lambda(\rho_j)}{\lVert x_j\rVert_2^2}.
\end{gathered}
~~~

算法依次循环各个坐标，直到没有坐标发生明显移动。这种做法有效，是因为目标函数中带尖点的部分是单坐标项之和，所以任何单坐标改动都无法改进的点就是全局最小值点。次梯度条件为结果提供了独立的检验。

~~~math
\begin{aligned}
x_j^\top(y-X\hat w)&=\lambda\operatorname{sign}(\hat w_j)&&\text{if }\hat w_j\ne0,\\
\lvert x_j^\top(y-X\hat w)\rvert&\le\lambda&&\text{if }\hat w_j=0.
\end{aligned}
~~~

在第二行中令 `ŵ = 0`，可知当 `λ ≥ λ_max = max_j |x_jᵀy|` 时所有权重都为零。这个值是惩罚强度网格的自然上端。

## 相关特征与先验信念

假设两列完全相同。预测只取决于两者之和 `s = w₁ + w₂`。对固定的 `s`，两个权重相等时 `w₁² + w₂²` 最小，所以岭回归把权重平均分配。只要两个权重符号相同，`|w₁| + |w₂|` 总等于 `|s|`，所以 Lasso 有许多个解。两列近似相同时，Lasso 往往保留其中一个并把另一个置零，数据的微小变化就可能改变这一选择。当 `d > n` 时，总存在一个至多有 `n` 个非零权重的 Lasso 解，因此当有用的特征超过 `n` 个时，其中一些可能被丢弃。**弹性网络**同时加入两种惩罚，既保留零系数，又使相关特征的权重彼此靠近。

两种惩罚也都可以由 MAP 估计得到。假设 `y = Xw + ε`，其中 `ε ~ N(0, σ_ε²Iₙ)`，各权重的先验相互独立。把负对数后验乘以 `σ_ε²`，就得到上面的两个目标函数。

~~~math
\begin{gathered}
-\log p(w\mid X,y)=\frac{1}{2\sigma_\varepsilon^2}\lVert y-Xw\rVert_2^2\\
-\sum_{j=1}^{d}\log p(w_j)+\text{const},\\
p(w_j)\propto e^{-w_j^2/(2\tau^2)}\ \Rightarrow\ \lambda=\sigma_\varepsilon^2/\tau^2\ \text{(ridge)},\\
p(w_j)\propto e^{-\lvert w_j\rvert/\beta}\ \Rightarrow\ \lambda=\sigma_\varepsilon^2/\beta\ \text{(Lasso)}.
\end{gathered}
~~~

标准差为 `τ` 的高斯先验对应岭回归，尺度为 `β` 的拉普拉斯先验对应 Lasso。数据噪声越大或先验越窄，`λ` 越大。精确的零是后验众数的性质；在拉普拉斯先验下，某个权重等于零的后验概率仍然是零。

## 算例：合成的供暖数据

这个示意性实验使用合成数据集，因此已知哪些通道相关。能耗为 `500 − 9·outdoor + 6·wind − 5·sun − 0.2·people` kWh，再加上标准差为 20 的高斯噪声。室外温度本身从未被记录；两支温度计各自以标准差为 0.7 °C 的独立误差读取它。实验要回答的问题是，与 OLS 基线相比，两种惩罚如何改变测试误差和权重。在 40 个训练日上做五折交叉验证来选择每个 `λ`，2,000 个测试日只用于评分。脚本随后在 200 次自助重采样上重新拟合 Lasso，并在 40 份新的训练集上重复整个比较。它需要 Python 3 和 NumPy，不读取任何文件。

~~~python
import numpy as np

SEED = 12
NAMES = ["temp_a", "temp_b", "wind", "sun", "people"] + [f"log_{k:02d}" for k in range(1, 16)]


def make_days(n, rng):
    """合成的冬日数据：以 kWh 计的供暖能耗和 20 个记录通道。"""
    outdoor = rng.normal(2.0, 5.0, n)                            # 真实室外温度，从未被记录
    temp_a = outdoor + rng.normal(0.0, 0.7, n)                   # 两支温度计读取同一处空气
    temp_b = outdoor + rng.normal(0.0, 0.7, n)
    wind, sun = rng.gamma(4.0, 1.5, n), rng.uniform(0.0, 8.0, n) # m/s，小时
    people = rng.normal(300.0, 60.0, n)
    logs = rng.normal(size=(n, 15)) * np.geomspace(0.1, 1000.0, 15)   # 无关通道，单位各异
    energy = 500.0 - 9.0 * outdoor + 6.0 * wind - 5.0 * sun - 0.2 * people + rng.normal(0.0, 20.0, n)
    return np.column_stack([temp_a, temp_b, wind, sun, people, logs]), energy   # (n, 20), (n,)


def standardize(X_fit):
    """只用参与拟合的行计算均值和标准差。"""
    mean, scale = X_fit.mean(axis=0), X_fit.std(axis=0)
    return lambda X: (X - mean) / scale


def ridge(Z, y_c, lam):
    U, s, Vt = np.linalg.svd(Z, full_matrices=False)             # U: (n, r)，s: (r,)，Vt: (r, d)
    return Vt.T @ (s / (s**2 + lam) * (U.T @ y_c))


def soft_threshold(z, lam):
    return max(z - lam, 0.0) - max(-z - lam, 0.0)                # sign(z) * max(|z| - lam, 0)


def lasso(Z, y_c, lam, w=None, tol=1e-7, max_sweeps=10_000):
    """对 0.5 * ||y_c - Z w||^2 + lam * ||w||_1 做循环坐标下降。"""
    w = np.zeros(Z.shape[1]) if w is None else w.copy()
    columns, norms, r = list(Z.T), (Z**2).sum(axis=0), y_c - Z.dot(w)   # r 始终等于 y_c - Z w
    for _ in range(max_sweeps):
        largest = 0.0
        for j, z_j in enumerate(columns):
            new = soft_threshold(z_j.dot(r) + norms[j] * w[j], lam) / norms[j]
            if new != w[j]:
                r -= z_j * (new - w[j])
                largest = max(largest, abs(new - w[j]))
                w[j] = new
        if largest < tol * np.abs(y_c).max():                    # 没有坐标发生明显移动
            return w
    raise RuntimeError("coordinate descent did not converge")


def path(method, Z, y_c, grid):
    """从最大的惩罚开始计算每个系数向量；Lasso 以上一个解为起点。"""
    W, w = [], np.zeros(Z.shape[1])
    for lam in grid:
        w = ridge(Z, y_c, lam) if method == "ridge" else lasso(Z, y_c, lam, w)
        W.append(w)
    return np.array(W)                                           # (len(grid), d)


def cross_validate(method, X, y, grid, folds):
    errors = np.zeros((len(folds), len(grid)))
    for k, held_out in enumerate(folds):
        fit = np.setdiff1d(np.arange(len(y)), held_out)
        scaler, b = standardize(X[fit]), y[fit].mean()           # 在折内重新拟合预处理
        W = path(method, scaler(X[fit]), y[fit] - b, grid * len(fit) / len(y))   # 每行对应的惩罚相同
        predictions = b + scaler(X[held_out]).dot(W.T)           # (留出行数, len(grid))
        errors[k] = ((y[held_out][:, None] - predictions) ** 2).mean(axis=0)
    return errors.mean(axis=0)


GRIDS = {"ridge": np.logspace(4, -2, 31), "lasso": np.logspace(3.4, 0.4, 31)}


def fit_all(X, y, rng):
    folds = np.array_split(rng.permutation(len(y)), 5)
    scaler, b = standardize(X), y.mean()
    Z, y_c = scaler(X), y - b
    fits = {"ols": (0.0, np.linalg.lstsq(Z, y_c, rcond=None)[0], "-")}
    for method, grid in GRIDS.items():
        cv = cross_validate(method, X, y, grid, folds)
        best = int(np.argmin(cv))
        fits[method] = (grid[best], path(method, Z, y_c, grid)[best], f"{cv[best]:.1f}")
    return scaler, b, fits


def hand_example():
    Z = 0.5 * np.array([[1, 1], [1, -1], [-1, 1], [-1, -1]])     # 标准正交且中心化的列
    y_c = np.array([8.0, 6.0, 3.0, 3.0]) - 5.0
    print("hand example: ols", Z.T @ y_c, "ridge", ridge(Z, y_c, 1.5), "lasso", lasso(Z, y_c, 1.5))


def main():
    rng = np.random.default_rng(SEED)
    X, y = make_days(40, rng)
    X_test, y_test = make_days(2000, rng)
    scaler, b, fits = fit_all(X, y, rng)
    Z, y_c = scaler(X), y - b
    print(f"corr(temp_a, temp_b) = {np.corrcoef(X[:, 0], X[:, 1])[0, 1]:.3f}, cond(Z) = {np.linalg.cond(Z):.1f}, "
          f"lambda_max = {np.abs(Z.T @ y_c).max():.1f}")
    print("model   lambda  cv_mse  train_mse  test_mse  ||w||_2  nonzero |  temp_a  temp_b    wind     sun  people")
    for name, (lam, w, cv) in fits.items():
        mse = [np.mean((t - b - scaler(F).dot(w)) ** 2) for F, t in ((X, y), (X_test, y_test))]
        print(f"{name:<6}{lam:8.2f}{cv:>8}{mse[0]:11.1f}{mse[1]:10.1f}{np.linalg.norm(w):9.2f}"
              f"{np.count_nonzero(w):9d} |" + "".join(f"{v:8.2f}" for v in w[:5]))
    lam_r, lam_l, w_l = fits["ridge"][0], fits["lasso"][0], fits["lasso"][1]
    s2 = np.linalg.svd(Z, compute_uv=False) ** 2
    print(f"ridge shrink factors: largest {s2[0] / (s2[0] + lam_r):.3f}, smallest {s2[-1] / (s2[-1] + lam_r):.3f}, "
          f"df = {np.sum(s2 / (s2 + lam_r)):.1f}")
    corr = Z.T @ (y_c - Z @ w_l)                                 # 最优性条件：= lam * sign(w_j) 或 |.| <= lam
    active = w_l != 0
    print(f"lasso check: active gap {np.abs(corr - lam_l * np.sign(w_l))[active].max():.1e}, "
          f"inactive max {np.abs(corr[~active]).max():.2f} <= {lam_l:.2f}")
    lasso_path = path("lasso", Z, y_c, GRIDS["lasso"])
    print("largest lambda with a nonzero weight:",
          ", ".join(f"{n} {GRIDS['lasso'][np.argmax(lasso_path[:, j] != 0)]:.0f}" for j, n in enumerate(NAMES[:5])),
          f"| log channels {GRIDS['lasso'][np.argmax((lasso_path[:, 5:] != 0).any(axis=1))]:.0f}")
    print("lasso keeps:", ", ".join(np.array(NAMES)[active]))

    counts, one_thermometer = np.zeros(len(NAMES)), 0            # 对日期重采样，惩罚不变
    for _ in range(200):
        rows = rng.integers(0, len(y), len(y))
        w = lasso(standardize(X[rows])(X[rows]), y[rows] - y[rows].mean(), lam_l)
        counts += w != 0
        one_thermometer += (w[0] != 0) != (w[1] != 0)
    share = counts / 200
    print("bootstrap selection share:", ", ".join(f"{n} {p:.2f}" for n, p in zip(NAMES[:5], share)),
          f"| log channels {share[5:].min():.2f} to {share[5:].max():.2f} | one thermometer {one_thermometer / 200:.2f}")

    scores = []                                                  # 在新的训练集上重复全部步骤
    for _ in range(40):
        X_new, y_new = make_days(40, rng)
        scaler, b, fits = fit_all(X_new, y_new, rng)
        scores.append([np.mean((y_test - b - scaler(X_test).dot(w)) ** 2) for _, w, _ in fits.values()])
    scores = np.array(scores)
    print("40 training sets, mean test MSE: ols %.1f, ridge %.1f, lasso %.1f" % tuple(scores.mean(axis=0)))
    print(f"ridge beats ols in {np.mean(scores[:, 1] < scores[:, 0]):.2f}, "
          f"lasso beats ridge in {np.mean(scores[:, 2] < scores[:, 1]):.2f}")
    print("numpy", np.__version__)


if __name__ == "__main__":
    hand_example()
    main()
~~~

用 Python 3.11.4 和 NumPy 2.0.2 运行该脚本，输出如下。

~~~text
hand example: ols [4. 1.] ridge [1.6 0.4] lasso [2.5 0. ]
corr(temp_a, temp_b) = 0.977, cond(Z) = 16.2, lambda_max = 1504.4
model   lambda  cv_mse  train_mse  test_mse  ||w||_2  nonzero |  temp_a  temp_b    wind     sun  people
ols       0.00       -      165.6     818.2    45.90       20 |  -21.89  -16.33   22.80  -10.85  -21.04
ridge     6.31   706.8      210.0     729.2    37.58       20 |  -16.28  -16.98   17.88   -7.24  -17.71
lasso   125.89   507.7      298.4     521.9    38.48        8 |  -11.47  -25.19   20.70   -4.31  -16.14
ridge shrink factors: largest 0.946, smallest 0.063, df = 15.3
lasso check: active gap 4.8e-04, inactive max 125.69 <= 125.89
largest lambda with a nonzero weight: temp_a 794, temp_b 1259, wind 794, sun 200, people 794 | log channels 200
lasso keeps: temp_a, temp_b, wind, sun, people, log_01, log_02, log_03
bootstrap selection share: temp_a 0.68, temp_b 0.95, wind 1.00, sun 0.82, people 1.00 | log channels 0.11 to 0.64 | one thermometer 0.37
40 training sets, mean test MSE: ols 922.1, ridge 776.4, lasso 610.7
ridge beats ols in 0.78, lasso beats ridge in 1.00
numpy 2.0.2
~~~

条件数只有 16.2，舍入误差可以忽略，OLS 的问题属于统计问题。从 OLS 到岭回归再到 Lasso，训练 MSE 从 165.6 升到 210.0 再升到 298.4，测试 MSE 从 818.2 降到 729.2 再降到 521.9。噪声方差 400 加上温度计误差，使误差下限约为 420。岭回归的收缩因子介于 0.946 和 0.063 之间，20 个权重只用了 15.3 个有效自由度。Lasso 的解在求解器容差范围内满足最优性条件。

温度计的权重符合前面的预期。岭回归给出的两个值几乎相等，为 −16.28 和 −16.98，Lasso 给出的是 −11.47 和 −25.19。图 3 画出了完整的路径。

<figure>
  <img src="/images/ai/ridge-regression-lasso/coefficient-paths-zh.svg" alt="两幅标准化系数随 log₁₀ λ 变化的折线图。左图为岭回归，横轴从 −2 到 4：所有曲线平滑地收缩到零附近，两支温度计的曲线在 −17 附近汇合。右图为 Lasso，横轴从 0.4 到 3.4：无关通道的灰色曲线和日照在约 2.4 之前精确变为零，温度计 A、风速和人数在略低于 3 处变为零，温度计 B 最后在约 3.2 处变为零。" width="480" height="392">
  <figcaption>图 3。40 个训练日上的实测系数路径。竖直虚线标出交叉验证选出的惩罚强度，岭回归为 6.31，Lasso 为 125.89。岭回归的权重一起减弱，Lasso 的权重依次精确变为零。</figcaption>
</figure>

随着 `λ` 增大，Lasso 去掉温度计 A 而保留温度计 B：在脚本的网格上，`λ` 为 1,000 和 1,259 时 B 是唯一的非零权重。在交叉验证选出的惩罚强度下，它保留了全部五个相关通道和三个无关通道。没有哪个网格值能把两组分开，因为日照通道与最早出现的日志通道在同一个惩罚强度 200 处进入模型。交叉验证按预测误差做选择，这可能倾向于保留几个噪声特征。

选择结果也不稳定。在各次重采样中，风速和人数每次都被选中，温度计 A 在 68% 的拟合中被选中，单个日志通道的比例为 11% 到 64%。在 37% 的拟合中，恰好只有一支温度计留下。在 40 份新的训练集上，平均测试 MSE 为 OLS 922.1、岭回归 776.4、Lasso 610.7，Lasso 每次都优于岭回归。这一排序反映了生成器的设定：20 个通道中有 15 个无关。如果存在许多微小但确实有效的影响，岭回归可能胜出。

## 选择方法并加以检验

<div class="table-scroll" role="region" aria-label="选择 OLS、岭回归或 Lasso 的条件" tabindex="0">

| 条件 | OLS | 岭回归 | Lasso |
| --- | --- | --- | --- |
| 信号 | 特征少，且都可能相关 | 许多微小或中等的影响 | 大量无关特征中有少数强影响 |
| 共线性 | 方差大；秩亏时解不唯一 | 解唯一；在一组特征间分摊权重 | 可能只保留一组中的一个，且选择会变化 |
| `d` 与 `n` 的关系 | 需要 `d` 远小于 `n` | `d > n` 时可用 | `d > n` 时可用；至多 `n` 个非零权重 |
| 解读权重 | 线性模型成立时无偏 | 有偏；保留所有特征 | 有偏；特征清单较短 |
| 计算 | QR 或 SVD | 一次 SVD 适用于所有 `λ` | 迭代求解；沿 `λ` 网格热启动 |

</div>

有几种错误经常出现。省略标准化会使结果依赖于单位。先标准化再划分数据，会让验证集的行影响预处理。两种惩罚都使权重偏向零，所以 OLS 的标准误和 p 值对它们不适用；在 Lasso 选出的特征上计算 OLS 的 p 值，则忽略了选出这些特征的搜索过程。被选中的特征在这个样本中是有用的预测变量。它未必是原因，未被选中的特征也可能同样重要：这里两支温度计只是测量那个决定供暖需求的温度，把温度计搬进室内并不会让大楼变暖。

当模型用于支持医疗、信贷或安全方面的决策时，应报告各特征在重采样中的入选频率，以及相关子群体的留出误差。在任何人据此行动之前，应请领域专家审查选出的特征，用较晚时期或其他地点的数据做验证，并保留一名有权推翻模型结果的人员。

## 学习检查

- 用训练集的统计量做标准化，不惩罚截距，并在比较 `λ` 的取值之前说明损失的归一化方式。
- 岭回归把每个奇异方向上的 OLS 系数乘以 `σ_j²/(σ_j² + λ)`。对每个 `λ > 0`，它的解都唯一。
- Lasso 执行软阈值操作：它的拉力在零附近仍为 `λ`，所以较弱的系数精确变为零。坐标下降每次对一个权重应用这条规则。
- 岭回归在相关特征之间分摊权重。Lasso 可能只选其中一个，重采样能显示这一选择有多稳定。

### 练习

1. 特征标准正交，OLS 估计为 `z = (−3, 0.5, 2)`。计算 `λ = 1` 时的岭回归估计和 Lasso 估计。然后求出使所有 Lasso 权重都为零的最小 `λ`，并解释为什么岭回归不存在这样的有限值。
2. 一位同事先对数据集的所有行做标准化，再划分成五折，加上一列 1，然后求解 `(XᵀX + λI)w = Xᵀy`，其中单位矩阵也覆盖了全 1 列。把目标值加上 273.15、从 °C 换算成开尔文后，预测值的增量小于这个数。指出两处错误。对 `n = 40`、特征已中心化且 `λ = 10` 的一次拟合，计算拟合出的截距增加多少。
3. 对 300 名患者和 2,000 个生物标志物拟合的 Lasso 选出了 12 个生物标志物。团队打算：(a) 把这 12 个描述为疾病的成因；(b) 停止测量其余 1,988 个；(c) 把所选 `λ` 处的交叉验证误差当作新患者上的预期误差来报告。评估每项提议，并说明你会要求提供哪些证据。

### 参考解答

1. 岭回归除以 `1 + λ = 2`，得到 `(−1.5, 0.25, 1)`。Lasso 得到 `(−2, 0, 1)`，因为 `|0.5| ≤ 1`。从 `λ = max_j |z_j| = 3` 起，所有 Lasso 权重都为零。只要 `z_j ≠ 0`，岭回归的权重 `z_j/(1 + λ)` 对每个有限的 `λ` 都非零。
2. 第一处错误是数据泄漏：均值和标准差的计算用到了验证集的行，应当在每一折的训练行上重新计算。第二处错误是惩罚了截距。特征中心化后，截距满足方程 `(n + λ)b = nȳ`，所以 `b = 40ȳ/50 = 0.8ȳ`。给每个目标值加上 273.15，`b` 只增加 `0.8 × 273.15 = 218.52`，少了 54.63。把全 1 列移出惩罚项，或者先中心化 `y` 再加回 `ȳ`，都能修正这个问题。
3. (a) 入选说明在给定其他已测生物标志物时存在预测上的关联。因果结论需要实验或专门的因果研究设计。(b) 相关的生物标志物可以相互替代，未入选的标志物可能携带同样的信息。应要求提供重采样中的入选频率，以及逐一去掉入选标志物后的重新拟合结果，并检查相关标志物构成的组。(c) 所选的 `λ` 使该误差在网格上最小，因此这个最小值往往偏乐观。应要求提供嵌套交叉验证或未动用过的测试集上的结果，然后在另一家医院做验证，按患者子群体报告结果，并在使用前经过临床审查。

### 参考文献

- scikit-learn developers. [`sklearn.linear_model.Ridge`](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Ridge.html) 和 [`sklearn.linear_model.Lasso`](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Lasso.html)。API 参考文档。查阅了两个目标函数对损失和惩罚项的归一化方式。

### 延伸阅读

- Arthur E. Hoerl and Robert W. Kennard (1970). [Ridge Regression: Biased Estimation for Nonorthogonal Problems](https://doi.org/10.1080/00401706.1970.10488634). *Technometrics* 12(1), 55–67.
- Robert Tibshirani (1996). [Regression Shrinkage and Selection via the Lasso](https://doi.org/10.1111/j.2517-6161.1996.tb02080.x). *Journal of the Royal Statistical Society, Series B* 58(1), 267–288.
- Hui Zou and Trevor Hastie (2005). [Regularization and Variable Selection via the Elastic Net](https://doi.org/10.1111/j.1467-9868.2005.00503.x). *Journal of the Royal Statistical Society, Series B* 67(2), 301–320.
- Jerome Friedman, Trevor Hastie, and Robert Tibshirani (2010). [Regularization Paths for Generalized Linear Models via Coordinate Descent](https://doi.org/10.18637/jss.v033.i01). *Journal of Statistical Software* 33(1).
- Trevor Hastie, Robert Tibshirani, and Jerome Friedman (2009). [*The Elements of Statistical Learning*](https://hastie.su.domains/ElemStatLearn/), 2nd edition, Springer. 第 3.4 节，Shrinkage Methods。

岭回归和 Lasso 改变的是线性模型权重的估计方式，模型的输出仍然是一个没有上下界的实数。下一节《逻辑回归与概率预测》把同样的线性得分送入一个函数，得到某个离散类别的概率，这两种惩罚在那里同样适用。
