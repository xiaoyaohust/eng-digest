---
title: "线性回归与最小二乘法"
description: "从平方误差推导最小二乘解，把它理解为正交投影和高斯噪声下的最大似然估计，并在 NumPy 中用 QR 与 SVD 稳定地求解。"
lang: zh-CN
socialTitle: "线性回归与最小二乘法"
socialDescription: "推导正规方程，从投影角度理解最小二乘，并实测共线性如何放大估计方差与数值误差。"
draft: false
---

某数据平台团队根据输入大小（GB）、分区数和缓存命中读取所占比例，预测每个夜间批处理作业要运行多少分钟。用上个月的作业拟合的线性模型，误差在几分钟以内。随后一位工程师加入了输入记录数，这一列几乎与输入大小成正比地增长。预测几乎没有变化，但下一次重新拟合后，记录数的权重变成了负数，就好像记录越多作业越快。这两种现象都来自普通最小二乘法，本节逐一解释它们。

本节是回归与分类模型这一章的第一节。它要用到[假设空间、损失函数与经验风险](/zh/ai/hypothesis-spaces-loss-functions-and-empirical-risk/)中的经验风险观点、[从头实现一个完整学习流程](/zh/ai/complete-learning-pipeline-from-scratch/)中划分训练集与测试集的规范，以及第二篇讲过的矩阵求导、秩、奇异值分解（SVD）和最大似然估计。学完本节后，你应当能够完成以下四项任务。

- 用矩阵形式写出线性回归，推导正规方程，并说明解在什么条件下唯一。
- 把拟合结果理解为正交投影和高斯最大似然估计，并推导权重的均值与协方差。
- 解释数值库为什么用 QR 或 SVD 求解最小二乘，并实测相关特征如何放大方差和舍入误差。
- 用留出数据上的 MAE、RMSE 和 R² 评估拟合结果，并检查算法本身从不检验的假设。

## 模型及其矩阵形式

每个样本 `i = 1, …, n` 有一个特征向量 `xᵢ ∈ ℝᵈ` 和一个实数目标值 `yᵢ`。在批处理作业数据中，`d = 3`：`xᵢ` 包含作业 `i` 的输入大小、分区数和缓存命中比例，`yᵢ` 是它以分钟计的运行时间。线性回归模型的预测等于截距 `w₀` 加上各特征的加权和。在每个特征向量前面补一个常数 1，就能把截距并入权重向量；把 `n` 个增广后的行堆叠起来，得到**设计矩阵** `X`。

~~~math
\begin{gathered}
\hat y_i=w_0+\sum_{j=1}^{d}w_j x_{ij},\\
X=\begin{bmatrix}1&x_1^\top\\ \vdots&\vdots\\ 1&x_n^\top\end{bmatrix}\in\mathbb R^{n\times(d+1)},\\
\hat y=Xw.
\end{gathered}
~~~

向量 `w ∈ ℝᵈ⁺¹` 包含截距和 `d` 个特征权重，`y ∈ ℝⁿ` 堆叠了全部目标值，`ŷ = Xw` 堆叠了 `n` 个预测值。“线性”指的是对参数线性：每个预测值都是 `w` 的线性函数。特征本身可以是原始输入的非线性变换。把 `xᵢ` 换成 `φ(xᵢ) = (xᵢ, xᵢ², log xᵢ)` 只改变 `X` 的列，下文的每个结论仍然成立，只需把 `d` 取为变换后的特征个数。像 `w₁ exp(w₂x)` 这样的模型对参数是非线性的，需要迭代方法求解，不在本节范围内。

## 平方误差与正规方程

对于候选的 `w`，**残差向量** `r = y − Xw` 为每个样本记录一个带符号的误差。普通最小二乘法（OLS）选择使残差平方和 `S(w)` 最小的 `w`。平方使正负误差都被计入，对大误差的惩罚重于小误差，并使 `S` 成为 `w` 的二次函数，其最小值点可以精确求出。

~~~math
\begin{aligned}
S(w)&=\lVert y-Xw\rVert_2^2=\sum_{i=1}^{n}(y_i-\hat y_i)^2\\
&=(y-Xw)^\top(y-Xw)\\
&=y^\top y-2w^\top X^\top y+w^\top X^\top Xw.
\end{aligned}
~~~

中间一项合并了 `yᵀXw` 和 `wᵀXᵀy`，这两个标量相等。矩阵 `XᵀX` 的形状为 `(d + 1) × (d + 1)`，`Xᵀy` 有 `d + 1` 个分量。按照法则 `∇(wᵀa) = a` 以及对称矩阵 `A` 的 `∇(wᵀAw) = 2Aw` 求导，再令梯度为零，就得到最小值点 `ŵ` 满足的条件。

~~~math
\begin{aligned}
\nabla_w S(w)&=-2X^\top y+2X^\top Xw\\
&=-2X^\top(y-Xw),\\
\nabla_w S(\hat w)=0&\iff X^\top X\,\hat w=X^\top y.
\end{aligned}
~~~

这 `d + 1` 个线性方程称为**正规方程**。只有当 `S` 沿每个方向 `v ∈ ℝᵈ⁺¹` 都向上弯曲时，梯度为零的点才是最小值点，常数 Hessian 矩阵说明了这一点。

~~~math
\begin{gathered}
H=\nabla_w^2 S=2X^\top X,\\
v^\top Hv=2\lVert Xv\rVert_2^2\ge 0,\\
\operatorname{rank}(X)=d+1\;\Rightarrow\;\hat w=(X^\top X)^{-1}X^\top y.
\end{gathered}
~~~

由于 `H` 半正定，`S` 是凸函数，正规方程的每个解都是全局最小值点。当且仅当所有 `v ≠ 0` 都满足 `Xv ≠ 0`，也就是 `X` 的各列线性无关、`rank(X) = d + 1` 时，上面的不等式对每个非零 `v` 严格成立。此时 `XᵀX` 正定且可逆，最小值点唯一。列满秩要求至少有 `d + 1` 个样本；只要某一列是其他列的线性组合，例如同一个温度同时以摄氏度和华氏度记录，列满秩就不成立。这时有无穷多个权重向量都取到 `S` 的最小值。

四个作业的输入大小为 1、2、3、4 GB，运行时间为 3、5、6、9 分钟。加上全 1 列后，`X` 为 `4 × 2` 矩阵，正规方程是一个 `2 × 2` 方程组。

~~~math
\begin{gathered}
X^\top X=\begin{bmatrix}4&10\\10&30\end{bmatrix},\qquad X^\top y=\begin{bmatrix}23\\67\end{bmatrix},\\
\hat w=\frac{1}{20}\begin{bmatrix}30&-10\\-10&4\end{bmatrix}\begin{bmatrix}23\\67\end{bmatrix}=\begin{bmatrix}1.0\\1.9\end{bmatrix}.
\end{gathered}
~~~

`XᵀX` 的元素是 `n = 4`、`Σxᵢ = 10` 和 `Σxᵢ² = 30`，`Xᵀy` 的元素是 `Σyᵢ = 23` 和 `Σxᵢyᵢ = 67`。行列式为 `4 · 30 − 10² = 20`。拟合直线 `ŷ = 1.0 + 1.9x` 给出的预测为 2.9、4.8、6.7、8.6 分钟，残差为 0.1、0.2、−0.7、0.4。残差之和为零，乘积 `xᵢrᵢ` 之和也为零（`0.1 + 0.4 − 2.1 + 1.6 = 0`），残差平方和为 0.70。

## 拟合的几何意义

这两个为零的和就是改写成 `Xᵀ(y − Xŵ) = 0` 的正规方程：残差与 `X` 的每一列都正交。把 `y` 看作 `ℝⁿ` 中的一个点。随着 `w` 变化，向量 `Xw` 铺满**列空间** `col(X)`，这是一个维数为 `rank(X)` 的子空间。OLS 选取 `col(X)` 中离 `y` 最近的点，也就是从 `y` 向该子空间所作垂线的垂足。图 1 画出了 `n = 3` 的情形，此时 `col(X)` 是一个过原点的平面。

<figure>
  <img src="/images/ai/linear-regression-ols/projection-geometry-zh.svg" alt="标为 col(X) 的平面包含原点和拟合向量 ŷ = Xŵ。目标向量 y 指向平面之外，虚线表示的残差向量 r = y − ŷ 从 y 垂直落到 ŷ，旁边标注 Xᵀr = 0。" width="480" height="320">
  <figcaption>图 1。目标向量空间中的最小二乘。拟合向量 ŷ 是 col(X) 中离 y 最近的点，因此残差 r 与平面垂直相交。</figcaption>
</figure>

当 `X` 列满秩时，从 `y` 到 `ŷ` 的映射是一个矩阵，称为**投影矩阵**，也叫帽子矩阵。

~~~math
\begin{gathered}
\hat y=X\hat w=P_X\,y,\\
P_X=X(X^\top X)^{-1}X^\top\in\mathbb R^{n\times n},\\
P_X^2=P_X=P_X^\top.
\end{gathered}
~~~

再投影一次不会改变结果，这就是 `P_X² = P_X` 的含义。全 1 列属于 `col(X)`，因此残差与这一列正交意味着残差均值为零，拟合值的均值也等于目标值的均值 `ȳ`。从 `y` 和 `ŷ` 中减去 `ȳ1` 后，得到一个以 `ŷ − ȳ1` 和 `r` 为直角边的直角三角形，勾股定理把总平方和（TSS）分解为解释平方和（ESS）与残差平方和（RSS）。决定系数 `R²` 就由这一分解定义。

~~~math
\begin{gathered}
\underbrace{\lVert y-\bar y\mathbf 1\rVert_2^2}_{\text{TSS}}=\underbrace{\lVert \hat y-\bar y\mathbf 1\rVert_2^2}_{\text{ESS}}+\underbrace{\lVert r\rVert_2^2}_{\text{RSS}},\\
R^2=1-\frac{\text{RSS}}{\text{TSS}}.
\end{gathered}
~~~

在手算例子中，`ȳ = 5.75`，TSS 为 18.75，RSS 为 0.70，`R² = 1 − 0.70/18.75 ≈ 0.963`，即目标值围绕均值的变化中被拟合解释的比例。它有三个局限。加入任何一列，哪怕是纯噪声，都不会增大训练 RSS，所以训练 `R²` 不会随特征增加而下降。`R²` 高并不说明存在因果关系，也不说明残差中没有遗漏的规律。在留出数据上，这一分解不再成立；模型预测得比训练均值还差时，`R²` 为负。

## 噪声的统计模型

为了描述 `ŵ` 可能离生成数据的权重有多远，假设一个**线性高斯模型** `y = Xw* + ε`，其中 `ε ~ N(0, σ²Iₙ)`。这里把 `X` 视为固定，`w* ∈ ℝᵈ⁺¹` 是未知的真实权重，`σ²` 是噪声方差，`n` 个噪声项相互独立且均值为零。`w` 和 `σ²` 的对数似然是 `n` 个正态密度乘积的对数。

~~~math
\begin{aligned}
\log p(y\mid X,w,\sigma^2)&=-\frac{n}{2}\log(2\pi\sigma^2)\\
&\quad-\frac{1}{2\sigma^2}\lVert y-Xw\rVert_2^2.
\end{aligned}
~~~

对任意固定的 `σ²`，唯一依赖 `w` 的项是 `−S(w)/(2σ²)`，所以对 `w` 最大化似然得到的就是 OLS 解。令对 `σ²` 的导数为零，得到 `σ̂² = S(ŵ)/n`。由于 `ŵ` 是在同一组噪声上拟合出来的，这个估计偏小；改为除以 `n − d − 1` 就得到无偏估计。把模型代入闭式解，可以把真实权重和噪声项分开。

~~~math
\begin{gathered}
\hat w=(X^\top X)^{-1}X^\top(Xw^\star+\varepsilon)\\
=w^\star+(X^\top X)^{-1}X^\top\varepsilon,\\
\mathbb E[\hat w]=w^\star,\qquad \operatorname{Cov}(\hat w)=\sigma^2(X^\top X)^{-1}.
\end{gathered}
~~~

期望由 `E[ε] = 0` 得到，所以 OLS 是无偏的。协方差由 `Cov(Aε) = A Cov(ε) Aᵀ` 得到，其中 `A = (XᵀX)⁻¹Xᵀ`，因为 `σ²AAᵀ = σ²(XᵀX)⁻¹`。这两个结论只要求噪声均值为零、互不相关且方差相同；高斯假设用于基于似然的区间和检验。在同样的条件下，高斯–马尔可夫定理指出，在关于 `y` 线性的无偏估计量中，OLS 的方差最小。

协方差公式表明，`ŵ` 的不确定性既取决于 `σ²`，也取决于设计矩阵。取两个样本相关系数为 `ρ` 的标准化特征。中心化使它们与截距分离，之后它们在 `XᵀX` 中对应的分块为 `n[[1, ρ], [ρ, 1]]`，对这个分块求逆得到下面的方差。

~~~math
\begin{gathered}
\operatorname{Var}(\hat w_1)=\operatorname{Var}(\hat w_2)=\frac{\sigma^2}{n}\cdot\frac{1}{1-\rho^2},\\
\operatorname{Var}(\hat w_1+\hat w_2)=\frac{2\sigma^2}{n(1+\rho)}.
\end{gathered}
~~~

因子 `1/(1 − ρ²)` 是这种双特征情形下的**方差膨胀因子**。当 `ρ = 0.99` 时它约为 50，因此每个权重的标准差扩大约 7 倍。两权重之和的方差随 `ρ` 增大而减小：数据充分反映了两个同步变化的特征的合计效应，却几乎没有说明这一效应该怎样在两者之间分配。开头那次符号翻转就是这个机制造成的。

## 在浮点运算中求解正规方程

数值库避免构造并求逆 `XᵀX`，因为构造这个矩阵会把问题的敏感度平方。**条件数** `κ₂(X) = σ_max/σ_min` 是 `X` 最大奇异值与最小奇异值之比，它界定了输入的微小相对变化在解中最多被放大多少倍。设瘦 SVD 为 `X = UΣVᵀ`，其中 `U` 是列正交的 `n × (d + 1)` 矩阵，`Σ` 是正的对角矩阵，`V` 是正交矩阵，就能直接看出平方关系。

~~~math
\begin{gathered}
X^\top X=V\Sigma U^\top U\Sigma V^\top=V\Sigma^2V^\top,\\
\kappa_2(X^\top X)=\frac{\sigma_{\max}^2}{\sigma_{\min}^2}=\kappa_2(X)^2.
\end{gathered}
~~~

双精度浮点数大约有 16 位有效十进制数字，求解条件数为 `κ` 的方程组大约会损失其中 `log₁₀ κ` 位。因此构造 `XᵀX` 可能损失 `2 log₁₀ κ₂(X)` 位，当 `κ₂(X) = 10⁸` 时已经没有可靠的数字。

有两种方法直接作用于 `X`。**QR 分解**把 `X` 写成 `X = QR`，其中 `Q` 是列正交的 `n × (d + 1)` 矩阵，`R` 是 `(d + 1) × (d + 1)` 上三角矩阵。代入正规方程并用 `QᵀQ = I` 化简，得到一个三角方程组。

~~~math
R^\top Q^\top Q R\,\hat w=R^\top Q^\top y\;\Longrightarrow\;R\,\hat w=Q^\top y.
~~~

只有在 `R` 可逆，也就是列满秩时，才能消去 `Rᵀ`。三角方程组用回代求解，而且 `κ₂(R) = κ₂(X)`，没有任何平方。SVD 方法计算 `ŵ = VΣ⁺Uᵀy`，其中 `Σ⁺` 对高于阈值的奇异值取倒数，其余置零。`np.linalg.lstsq` 走的就是这条路线。在 NumPy 2 中，它的默认阈值是机器精度乘以 `max(n, d + 1)` 再乘以最大奇异值；当 `X` 秩亏时，它返回所有最小值点中范数 `‖w‖₂` 最小的那个。SVD 的计算量大于 QR，同时还给出奇异值，可以据此诊断接近秩亏的情况。残差较大时，最小二乘问题本身就含有 `κ₂(X)²` 的敏感度项，所以下面的实验采用精确拟合，以便单独考察算法的影响。

## 算例：合成的批处理作业运行时间

下面这个示意性实验使用脚本生成的合成数据，因此真实权重已知。它在良态数据上比较三种求解方法并检查正交性和留出误差，测量相关特征使权重在不同噪声抽样之间波动多少，并测量两列逐渐变得几乎相同时每种求解方法损失多少精度。

批处理作业生成器抽取 200 个作业，运行时间为 `6 + 1.2·size − 0.15·partitions − 20·cache` 分钟再加上标准差为 3 的高斯噪声，并在任何拟合之前划出 150 个训练作业和 50 个测试作业。方差实验固定一个 `n = 50`、特征相关系数 `ρ = 0` 或 `0.99` 的设计矩阵，然后在 `σ = 1`、真实权重为 `(0, 2, 1)` 的条件下用 2,000 次噪声抽样重新拟合。精度实验使用无噪声目标值 `y = Xw`，其中 `w = (1, 2, 3)`，因此所有误差都来自算术运算；它的第二个特征列等于第一列加上 `δ` 乘以高斯噪声。脚本需要 Python 3 和 NumPy，不读取任何文件。

~~~python
import numpy as np

SEED = 12


def design(features):
    """在最前面加一列 1，使 w[0] 成为截距。"""
    return np.column_stack([np.ones(len(features)), features])   # (n, d+1)


def fit_inverse(X, y):
    return np.linalg.inv(X.T @ X) @ (X.T @ y)                    # 显式计算 (X^T X)^{-1}，仅用于对比


def fit_qr(X, y):
    Q, R = np.linalg.qr(X)                                       # Q: (n, d+1)，R: (d+1, d+1) 上三角
    return np.linalg.solve(R, Q.T @ y)


def fit_svd(X, y):
    return np.linalg.lstsq(X, y, rcond=None)[0]                  # 基于 SVD 的最小二乘


def metrics(y, y_hat):
    r = y - y_hat
    sse = r @ r
    return np.mean(np.abs(r)), np.sqrt(sse / len(y)), 1.0 - sse / np.sum((y - y.mean()) ** 2)


def hand_example():
    X = design(np.array([1.0, 2.0, 3.0, 4.0]))                   # 输入大小（GB），形状 (4, 2)
    y = np.array([3.0, 5.0, 6.0, 9.0])                           # 运行时间（分钟）
    w = np.linalg.solve(X.T @ X, X.T @ y)                        # 2 x 2 的正规方程组
    r = y - X @ w
    print("hand example: w =", np.round(w, 6), "residuals =", np.round(r, 6))
    print(f"hand example: RSS = {r @ r:.4f}, R^2 = {metrics(y, X @ w)[2]:.4f}")


def make_jobs(n, rng):
    """合成的夜间批处理作业：由三个作业属性得到以分钟计的运行时间。"""
    size_gb = rng.uniform(5, 50, n)
    partitions = rng.integers(4, 33, n).astype(float)
    cache_hit = rng.uniform(0.0, 0.9, n)
    noise = rng.normal(0.0, 3.0, n)                              # sigma = 3 分钟
    runtime = 6.0 + 1.2 * size_gb - 0.15 * partitions - 20.0 * cache_hit + noise
    return np.column_stack([size_gb, partitions, cache_hit]), runtime


def worked_example():
    rng = np.random.default_rng(SEED)
    F, y = make_jobs(200, rng)
    order = rng.permutation(len(y))
    train, test = order[:150], order[150:]                       # 在任何拟合之前划分
    X_train, X_test = design(F[train]), design(F[test])          # (150, 4), (50, 4)
    w = fit_svd(X_train, y[train])
    print("w (svd) =", np.round(w, 3))
    print("max |w_inverse - w_svd| = %.1e, max |w_qr - w_svd| = %.1e" % (
        np.abs(fit_inverse(X_train, y[train]) - w).max(), np.abs(fit_qr(X_train, y[train]) - w).max()))
    r = y[train] - X_train @ w
    scale = np.linalg.norm(X_train, axis=0) * np.linalg.norm(r)  # 每个 |x_j^T r| 的柯西-施瓦茨上界
    print(f"max |X^T r| / (|x_j| |r|) = {np.max(np.abs(X_train.T @ r) / scale):.1e}, "
          f"mean residual = {r.mean():.1e}, cond(X_train) = {np.linalg.cond(X_train):.1f}")
    for name, X_part, y_part in [("train", X_train, y[train]), ("test", X_test, y[test])]:
        print("%-5s MAE = %.3f, RMSE = %.3f, R^2 = %.3f" % (name, *metrics(y_part, X_part @ w)))
    print("mean-only baseline, test: MAE = %.3f, RMSE = %.3f, R^2 = %.3f"
          % metrics(y[test], np.full(len(test), y[train].mean())))


def variance_experiment(rho, n=50, sigma=1.0, repeats=2000):
    """固定设计矩阵，在新噪声下重新拟合，测量每个权重的波动幅度。"""
    rng = np.random.default_rng(SEED + 1)
    z1, z2 = rng.normal(size=(2, n))
    X = design(np.column_stack([z1, rho * z1 + np.sqrt(1 - rho**2) * z2]))   # (n, 3)
    w_true = np.array([0.0, 2.0, 1.0])
    W = np.array([fit_svd(X, X @ w_true + rng.normal(0.0, sigma, n)) for _ in range(repeats)])
    theory = sigma * np.sqrt(np.diag(np.linalg.inv(X.T @ X)))    # sigma^2 (X^T X)^{-1} 对角元的平方根
    print(f"rho = {rho}: sample corr = {np.corrcoef(X[:, 1], X[:, 2])[0, 1]:.3f}, "
          f"cond(X) = {np.linalg.cond(X):.1f}")
    print("  sd of w1, w2: measured", np.round(W[:, 1:].std(axis=0), 3), "theory", np.round(theory[1:], 3))
    print(f"  sd of w1 + w2 = {np.std(W[:, 1] + W[:, 2]):.3f}, share of fits with w2 < 0 = {np.mean(W[:, 2] < 0):.3f}")
    return X, W


def precision_experiment():
    """目标值无噪声，因此精确的最小二乘解就是 w_true。"""
    rng = np.random.default_rng(SEED + 2)
    t, u = rng.uniform(0.0, 1.0, 100), rng.normal(size=100)
    w_true = np.array([1.0, 2.0, 3.0])
    print("delta   cond(X)   cond(X^T X)  err_inverse  err_qr   err_svd")
    for delta in [1e-1, 1e-3, 1e-5, 1e-7]:
        X = design(np.column_stack([t, t + delta * u]))          # 第二列几乎复制第一列
        y = X @ w_true
        errs = [np.linalg.norm(fit(X, y) - w_true) / np.linalg.norm(w_true)
                for fit in (fit_inverse, fit_qr, fit_svd)]
        print(f"{delta:<7.0e} {np.linalg.cond(X):8.2e} {np.linalg.cond(X.T @ X):10.2e}"
              f"   {errs[0]:9.1e} {errs[1]:9.1e} {errs[2]:9.1e}")


if __name__ == "__main__":
    hand_example()
    worked_example()
    variance_experiment(0.0)
    variance_experiment(0.99)
    precision_experiment()
    print("numpy", np.__version__)
~~~

用 Python 3.11.4 和 NumPy 2.0.2 运行该脚本，输出如下。

~~~text
hand example: w = [1.  1.9] residuals = [ 0.1  0.2 -0.7  0.4]
hand example: RSS = 0.7000, R^2 = 0.9627
w (svd) = [  6.939   1.198  -0.196 -20.513]
max |w_inverse - w_svd| = 8.0e-14, max |w_qr - w_svd| = 3.6e-14
max |X^T r| / (|x_j| |r|) = 6.7e-15, mean residual = -1.7e-14, cond(X_train) = 164.2
train MAE = 2.311, RMSE = 2.922, R^2 = 0.973
test  MAE = 2.576, RMSE = 3.368, R^2 = 0.964
mean-only baseline, test: MAE = 15.452, RMSE = 17.770, R^2 = -0.004
rho = 0.0: sample corr = 0.051, cond(X) = 1.3
  sd of w1, w2: measured [0.135 0.151] theory [0.138 0.15 ]
  sd of w1 + w2 = 0.201, share of fits with w2 < 0 = 0.000
rho = 0.99: sample corr = 0.992, cond(X) = 16.0
  sd of w1, w2: measured [1.07 1.07] theory [1.067 1.062]
  sd of w1 + w2 = 0.135, share of fits with w2 < 0 = 0.184
delta   cond(X)   cond(X^T X)  err_inverse  err_qr   err_svd
1e-01   1.89e+01   3.57e+02     3.8e-14   9.8e-16   7.9e-16
1e-03   1.87e+03   3.48e+06     5.8e-12   4.8e-14   3.8e-14
1e-05   1.87e+05   3.48e+10     2.3e-06   6.6e-12   4.7e-14
1e-07   1.87e+07   3.47e+14     1.9e-02   7.0e-11   6.0e-12
numpy 2.0.2
~~~

手算例子重现了 `ŵ = (1.0, 1.9)` 和 RSS 0.70。在批处理作业数据上，`κ₂(X) = 164.2`，三种求解方法的结果相差不超过 `8.0 × 10⁻¹⁴`。`Xᵀr` 的每个分量除以对应列的范数和 `r` 的范数后，最大为 `6.7 × 10⁻¹⁵`，残差均值为 `−1.7 × 10⁻¹⁴`：正交性在舍入误差范围内成立。拟合权重（6.939、1.198、−0.196、−20.513）接近生成数据所用的值（6、1.2、−0.15、−20）。训练 RMSE 2.922 和测试 RMSE 3.368 都接近 3 分钟的噪声标准差，这是任何模型在这份数据上期望误差的下限。测试 `R²` 为 0.964，而只预测均值的基线为 −0.004，基线的测试 MAE 为 15.452 分钟，是模型 2.576 分钟的六倍。

特征不相关时（样本相关系数 0.051），`ŵ₁` 和 `ŵ₂` 在 2,000 次重新拟合中的标准差为 0.135 和 0.151，与 `σ²(XᵀX)⁻¹` 给出的 0.138 和 0.150 相差不到 3%。样本相关系数为 0.992 时，两者都升到 1.07，理论值为 1.067 和 1.062，`ŵ₁` 的标准差扩大约 7.9 倍。这个设计矩阵的条件数只有 16.0，舍入误差不起作用，但仍有 18.4% 的拟合给出负的 `ŵ₂`，而它的真实值是 1。`ŵ₁ + ŵ₂` 的标准差从 0.201 降到 0.135，接近理想标准化设计下公式给出的 0.200 和 0.142。图 2 把其中 300 次拟合画在损失等高线上。

<figure>
  <img src="/images/ai/linear-regression-ols/collinearity-contours-zh.svg" alt="两个正方形面板，坐标轴 w₁ 和 w₂ 的范围都是 −2 到 5。左图样本相关系数为 0.05：三条接近圆形的小等高线，估计值紧密分布在真实点 (2, 1) 周围。右图样本相关系数为 0.99：三条细长椭圆沿 w₁ + w₂ 不变的直线延伸，估计值从约 (−1, 4) 分布到 (5, −2)。" width="480" height="384">
  <figcaption>图 2。2,000 次重新拟合中 300 次的实测权重估计，背景椭圆表示无噪声损失比最小值高出 1、4、9 的位置。σ = 1 时，它们也是估计值的一倍、两倍和三倍标准差等高线。相关特征使两者都沿 ŵ₁ + ŵ₂ 保持不变的方向拉长。</figcaption>
</figure>

在精度表中，`δ = 10⁻¹` 时三种求解方法恢复 `w` 的误差都小于 `10⁻¹³`。`δ = 10⁻⁷` 时，`κ₂(XᵀX) = 3.47 × 10¹⁴`，显式求逆的相对误差达到 `1.9 × 10⁻²`，约 2%，而 QR 保持在 `7.0 × 10⁻¹¹`，SVD 保持在 `6.0 × 10⁻¹²`。图 3 画出了这些误差。这么小的误差取决于 NumPy 背后的线性代数库，换一个安装环境，误差列的数字可能不同。

<figure>
  <img src="/images/ai/linear-regression-ols/solver-precision-zh.svg" alt="实测相对误差折线图，纵轴为对数刻度，从 10 的 −16 次方到 1，横轴为 δ 等于 10 的 −1、−3、−5、−7 次方。显式求 XᵀX 的逆从 3.8e-14 升到 1.9e-2，QR 从 9.8e-16 升到 7.0e-11，SVD 从 7.9e-16 升到 6.0e-12。" width="480" height="324">
  <figcaption>图 3。无噪声目标值下拟合权重的实测相对误差。显式求 XᵀX 的逆随 κ₂(X)² 增大而失去精度，QR 和 SVD 离精确解则近许多个数量级。</figcaption>
</figure>

这两个实验分离出相关列造成的两种不同效应。方差膨胀属于统计问题：在 `ρ = 0.99`、`κ₂(X) = 16.0` 时，每种求解方法都返回同样不稳定的权重，补救办法是增加数据、改变设计或对权重施加惩罚。舍入误差属于数值问题：它随 `κ₂(X)` 增长，稳定的求解方法可以消除其中大部分。

## 假设、失效模式与检查方法

OLS 总是返回 `y` 在 `col(X)` 上的投影。所得权重和预测是否有用，取决于算法从不检查的条件。

<div class="table-scroll" role="region" aria-label="最小二乘的假设、失效症状与检查方法" tabindex="0">

| 条件 | 会出什么问题 | 如何检查 |
| --- | --- | --- |
| 目标值与所选特征呈非线性关系 | 误差在 `x` 的某些区间内呈系统性偏差，每个权重只描述一个很差的平均斜率 | 画残差对拟合值以及残差对每个特征的图，查看是否有弯曲或条带 |
| 强共线性或秩亏 | 权重很大，且在重新拟合之间改变符号；`XᵀX` 奇异或接近奇异 | 检查标准化各列的奇异值或 `κ₂(X)`，计算方差膨胀因子，并在自助重采样上重新拟合 |
| 方差不恒定或误差相关 | `ŵ` 仍然无偏，但 `σ²(XᵀX)⁻¹` 错估了它的不确定性 | 画残差绝对值对拟合值的图；对按时间排列的数据，画残差对时间的图 |
| 离群点和特征取值极端的样本 | 单个样本就能拉动拟合，因为残差 10 对 `S` 的贡献是残差 1 的 100 倍 | 计算帽子值 `hᵢᵢ = (P_X)ᵢᵢ`，其平均值为 `(d + 1)/n`，去掉被标记的样本后重新拟合 |
| 查询超出训练范围 | 预测依赖一条从未被数据检验过的线性趋势 | 把每个查询与每个特征的训练范围比较，并标记超出范围的输入 |
| 把权重当作因果效应 | 权重衡量的是在数据中固定其他列时的关联 | 把关于干预的结论当作有待对照实验检验的假设 |
| `d + 1 ≥ n` | 训练 RSS 可以降到零，最小值点不唯一，留出误差增大 | 比较参数个数与样本个数，并依据验证误差判断模型 |

</div>

当预测会影响与人或安全相关的决策时，例如信用额度、用药剂量或关键服务的容量余量，测试 `R²` 高并不构成充分证据。应在测试评估之前确定验收标准，按相关子群体和特征空间的不同区域报告误差，只在经过验证的特征范围内使用模型，部署后持续监测残差，并让具备资格的人员拥有推翻预测的权限和所需信息。一个看起来能用来改变结果的权重，在任何人据此行动之前都需要经过对照实验。

## 学习检查

- OLS 最小化 `‖y − Xw‖²`。正规方程 `XᵀXŵ = Xᵀy` 总有解，当且仅当 `X` 列满秩时解唯一。
- 拟合向量是 `y` 在 `col(X)` 上的正交投影。含截距时，训练残差均值为零，且 TSS = ESS + RSS。
- 若噪声均值为零、互不相关且方差相同，`ŵ` 无偏，协方差为 `σ²(XᵀX)⁻¹`。相关特征会放大单个权重的方差，而它们的合计效应仍然可以确定得很好。
- 用 QR 或 SVD 求解最小二乘。构造 `XᵀX` 会使条件数平方；实验中在 `κ₂(X) ≈ 1.9 × 10⁷` 时，显式求逆的精度比 SVD 差九个以上数量级。

### 练习

1. 三个作业的输入大小为 0、1、2 GB，运行时间为 1、2、4 分钟。手工求解正规方程，拟合 `ŷ = w₀ + w₁x`。给出 `ŵ`、残差、RSS 和 `R²`，并验证两个正交条件。
2. 一位同事用截距、以摄氏度计的室外温度、以华氏度计的同一温度和服务器负载来预测机房的制冷功率。调用 `np.linalg.inv(X.T @ X) @ X.T @ y` 没有报错并返回了四个权重，但只多加一天的数据，权重就剧烈变化。说明 `X` 有什么问题，指出 `np.linalg.lstsq` 会报告怎样的秩和最小奇异值，并修正设计矩阵。
3. 一个团队拟合了批处理作业模型，报告训练 `R²` 为 0.97。团队提出两项决定：(a) 把每个作业的缓存命中比例提高 0.1，并因为缓存权重约为 −20.5 而预期运行时间减少约 2 分钟；(b) 用该模型为一个新的 200 GB 作业排期。用本节内容评估这两项提议，并说明你会要求提供哪些证据。

### 参考解答

1. `XᵀX = [[3, 3], [3, 5]]`，`Xᵀy = (7, 10)`，行列式为 6，所以 `ŵ = (1/6)[[5, −3], [−3, 3]](7, 10) = (5/6, 3/2) ≈ (0.833, 1.5)`。拟合值为 0.833、2.333、3.833，残差为 `1/6`、`−1/3`、`1/6`。残差之和为零，且 `0 · (1/6) + 1 · (−1/3) + 2 · (1/6) = 0`。RSS 为 `1/36 + 4/36 + 1/36 = 1/6 ≈ 0.167`。由 `ȳ = 7/3` 得 TSS 为 `42/9 ≈ 4.667`，所以 `R² = 1 − (1/6)/(42/9) = 1 − 9/252 ≈ 0.964`。
2. 华氏度等于摄氏度乘以 1.8 再加 32，所以华氏度列等于摄氏度列的 1.8 倍加上截距列的 32 倍。`X` 有四列但秩为 3，因此在精确算术下 `XᵀX` 是奇异的。舍入误差使它变成接近奇异，所以 `inv` 可能返回数值而不抛出 `LinAlgError`，这些数值主要由舍入误差决定。`lstsq` 会报告秩为 3、最小奇异值相对最大奇异值低于默认阈值，并返回最小范数解，把温度效应分摊到两个温度列上。删去其中一个温度列即可。列空间保持不变，所以拟合值不变，剩下的权重变得唯一。
3. (a) 约 −20.5 的权重衡量的是在训练数据中固定其他特征时的关联。在真实的作业日志里，缓存命中率高的作业可能在模型未包含的方面与其他作业不同，例如输入格式或启动时间，而改变缓存行为是一种干预。应要求做对照实验，把缓存改动随机分配给一部分作业，并要求提供留出数据上的 MAE 和 RMSE，因为训练 `R²` 只描述模型对训练作业的拟合。在这个合成数据集中，生成数据所用的权重是 −20，因此因果解读按构造恰好成立。真实数据没有这样的保证。(b) 训练数据中的大小范围是 5 到 50 GB，200 GB 是模型见过的最大值的四倍。线性趋势在那里从未被检验过，内存压力等效应可能改变斜率。应要求提供大作业的运行时间，或者为该作业留出较宽的时间余量，并安排专人监控运行。

### 参考文献

- NumPy Developers. [`numpy.linalg.lstsq`](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html). NumPy 参考文档。查阅了默认的奇异值阈值以及秩亏情况下的最小范数解。

### 延伸阅读

- Trevor Hastie, Robert Tibshirani, and Jerome Friedman (2009). [*The Elements of Statistical Learning*](https://hastie.su.domains/ElemStatLearn/), 2nd edition, Springer. 第 3 章，Linear Methods for Regression。
- Lloyd N. Trefethen and David Bau III (1997). *Numerical Linear Algebra*. SIAM. 其中关于最小二乘以及最小二乘算法的条件数与稳定性的各讲。
- Gene H. Golub and Charles F. Van Loan (2013). *Matrix Computations*, 4th edition. Johns Hopkins University Press. 第 5 章，Orthogonalization and Least Squares。

当各列高度相关或 `d + 1` 接近 `n` 时，`(XᵀX)⁻¹` 的对角元变大，最小二乘权重会随每一份新样本大幅摆动。下一节《岭回归与 Lasso》在平方误差上加入对 `w` 大小的惩罚，以少量偏差换取这一方差的大幅下降。
