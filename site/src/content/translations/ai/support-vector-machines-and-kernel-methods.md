---
title: "支持向量机与核方法"
description: "推导硬间隔与软间隔支持向量机，手算验证核技巧，并用 NumPy 比较线性与 RBF 分类器在含噪同心环上的表现。"
lang: zh-CN
socialTitle: "支持向量机与核方法"
socialDescription: "推导硬间隔与软间隔支持向量机，手算验证核技巧，并用 NumPy 比较线性与 RBF 分类器在含噪同心环上的表现。"
socialImage:
  src: /images/ai/svm-kernel-methods/social-zh.png
  alt: "支持向量机与核方法，配有间隔、支持向量与松弛量示意图。"
  width: 1200
  height: 630
draft: false
---

一台相机根据两个测量尺寸判断零件是否合格。在一小批训练样本中，好几条直线都能分开合格品和不合格品。如果直线贴着某个零件的测量点，读数稍有变化，分类就可能反转。留出最大空隙的直线，在训练样本上能容许最大的这类变化。再设想合格读数落在内环上，不合格读数落在外环上。原始测量平面中的一条直线无法围住一个环。

**支持向量机**（SVM）通过权衡这片空隙的宽度与违反间隔要求的程度来选择边界。**核函数**让同一个优化过程可以采用另一种表示，使线性边界能够分开环形之类的结构。学完本节后，你应当能够完成以下四项任务。

- 从分隔超平面的几何关系推导硬间隔目标。
- 用合页损失和参数 `C` 解释训练类别重叠时模型会怎样变化。
- 推导 SVM 的对偶问题，并说明用有效的核函数替换内积为何能保持凸性。
- 在留出数据上比较线性 SVM 和 RBF 核 SVM，并解释特征缩放和核宽度如何影响结果。

## 留出空隙的分隔面

设每个训练输入为 `xᵢ ∈ ℝᵈ`，标签为 `yᵢ ∈ {−1, +1}`，其中 `i = 1, …, n`。把得分写成 `f(x) = wᵀx + b`，其中 `w ∈ ℝᵈ` 是非零法向量，`b ∈ ℝ` 是截距。得分的符号决定类别，超平面 `f(x) = 0` 是决策边界。沿单位法向量 `u = w/‖w‖₂` 从 `xᵢ` 走到该平面的有符号步长记为 `t`。把落点代入边界方程，就能算出距离。

~~~math
\begin{gathered}
0 = w^\top(x_i+tu)+b = f(x_i)+t\|w\|_2,\\
\operatorname{dist}(x_i,\{f=0\}) = |t| = \frac{|f(x_i)|}{\|w\|_2}.
\end{gathered}
~~~

对边界之外的正确分类样本，**函数间隔** `mᵢ = yᵢ f(xᵢ)` 为正。将它除以 `‖w‖₂`，就得到计入类别符号后的几何距离。将 `w` 和 `b` 同乘一个正数，边界和距离保持原样，每个函数间隔则乘以这个正数。如果两个类别都存在且严格可分，就可以缩放参数，使最小函数间隔等于 1。此时，`f = −1` 和 `f = +1` 两个平面位于边界两侧，得分各相差一个单位。两个平面到决策边界的距离各为 `1/‖w‖₂`，所以总宽度为 `2/‖w‖₂`。

最大化这个宽度等价于最小化法向量的平方范数。这就得到**硬间隔 SVM**，一个带仿射约束的凸二次规划。

~~~math
\begin{aligned}
\min_{w,b}\quad &\tfrac12\|w\|_2^2\\
\text{subject to}\quad &y_i(w^\top x_i+b)\ge 1\quad\text{for all }i.
\end{aligned}
~~~

严格落在间隔之外的点所对应的约束不起作用。位于间隔边界上且对偶系数为正的点决定解，称为**支持向量**。在退化情形下，一个点可能恰好落在间隔边界上但系数为零。移动约束未起作用的点时，只要它仍在本类别的间隔边界之外，原解的最优性条件就仍然成立，决策边界也保持原样。空隙宽度描述的是训练数据的几何关系。它对未来数据有多大帮助，还要看这些数据的分布。

## 对间隔违背加以惩罚

噪声和类别重叠会让硬间隔约束无法同时满足。**软间隔 SVM** 为每个训练样本引入一个松弛变量 `ξᵢ ≥ 0`。松弛量衡量函数间隔离要求还差多少。参数 `C > 0` 设定了每单位不足量的代价。

~~~math
\begin{aligned}
\min_{w,b,\xi}\quad &\tfrac12\|w\|_2^2+C\sum_{i=1}^n\xi_i\\
\text{subject to}\quad &m_i\ge 1-\xi_i,\qquad \xi_i\ge 0.
\end{aligned}
~~~

<figure>
  <img src="/images/ai/svm-kernel-methods/margin-and-slack-zh.svg" alt="中央的决策边界两侧各有一个平行的间隔平面。圈出的四个支持向量包括间隔边界上的两个负例和一个正例，以及间隔内的一个正例。间隔内正例的松弛量等于该点与本类别间隔边界的得分之差。" width="500" height="350">
  <figcaption>图 1。虚线平面划出间隔的范围。间隔内的正例满足 0 &lt; ξᵢ &lt; 1，仍被正确分类。它也参与决定软间隔的解，因此作为支持向量圈出。松弛箭头跨过的几何距离为 ξᵢ/‖w‖₂。</figcaption>
</figure>

固定 `w, b` 时，最小的可行松弛量是零与 `1 − mᵢ` 中较大的那个。代回后可以去掉所有显式约束，得到带**合页损失**的目标。

~~~math
\min_{w,b}\;\tfrac12\|w\|_2^2+C\sum_{i=1}^n\max(0,1-m_i).
~~~

松弛量在 0 与 1 之间时，点位于间隔内且分类正确。松弛量为 1 时，点落在决策边界上。松弛量大于 1 则表示误分。合页损失对 `mᵢ` 的导数在大于 1 时为零，在小于 1 时为 −1。在 1 处导数不存在，次梯度区间 `[−1, 0]` 包含零。这段平坦区间使支持向量可以只占样本的一小部分。[逻辑回归](/zh/ai/logistic-regression-and-probability-prediction/)的对数损失 `log(1 + exp(−mᵢ))` 的导数为 `−1/(1 + exp(mᵢ))`，在每个有限间隔上都非零。逻辑回归把得分经 sigmoid 转换后作为条件概率估计。SVM 给出的是取值范围无界的有符号间隔得分。

较大的 `C` 让间隔违背更昂贵。模型可以采用更窄的间隔来满足更多训练约束，在标签有噪声时，这可能增大模型的方差。较小的 `C` 使正则项相对于损失更强，允许更多间隔违背，也可能造成欠拟合。系数的范数还取决于输入单位。如果把某个输入分量乘以十，对应系数就能缩小为十分之一，同时对得分的贡献保持原样。这样一来，该方向在惩罚项里的代价就更低了。需要让各特征的计量单位受到同等对待时，用训练集的均值和标准差逐列进行标准化。随后对各个数据划分应用同一变换。

## 从约束到内积

给间隔约束分配乘子 `αᵢ ≥ 0`，给松弛量的非负约束分配乘子 `μᵢ ≥ 0`。**拉格朗日函数**把各约束的残差与其乘子的乘积加到原目标上。

~~~math
\begin{aligned}
L={}&\tfrac12\|w\|_2^2+C\sum_i\xi_i\\
   &+\sum_i\alpha_i(1-\xi_i-y_i f(x_i))\\
   &-\sum_i\mu_i\xi_i .
\end{aligned}
~~~

对 `w, b, ξ` 最小化拉格朗日函数需要满足驻点条件。分别对三者求导得到下面三个关系。最后一个关系与乘子的非负性一起，把各系数限制在 `C` 以内。

~~~math
\begin{gathered}
w=\sum_i\alpha_i y_i x_i,\qquad \sum_i\alpha_i y_i=0,\\
C-\alpha_i-\mu_i=0.
\end{gathered}
~~~

此时每个松弛变量的系数以及 `b` 的系数都为零。剩下与 `w` 有关的两项合并为 `−½‖w‖₂²`，因为其中的线性项为 `−wᵀΣᵢ αᵢyᵢxᵢ`。展开这个平方范数，就得到关于 `α ∈ ℝⁿ` 的**对偶问题**。软间隔的原问题是凸的，并且存在使约束严格成立的松弛量，因此原问题与对偶问题的最优目标值相同。

~~~math
\begin{aligned}
\max_\alpha\quad &\sum_i\alpha_i\\
  &-\tfrac12\sum_{i,j}\alpha_i\alpha_j y_i y_j(x_i^\top x_j)\\
\text{s.t.}\quad &0\le\alpha_i\le C,\qquad\sum_i\alpha_i y_i=0 .
\end{aligned}
~~~

Karush–Kuhn–Tucker（KKT）条件中的互补松弛把系数与训练样本联系起来。

~~~math
\begin{gathered}
\alpha_i(1-\xi_i-m_i)=0,\\
(C-\alpha_i)\xi_i=0.
\end{gathered}
~~~

若 `mᵢ > 1`，则 `αᵢ = 0`。若 `0 < αᵢ < C`，则 `ξᵢ = 0`、`mᵢ = 1`，由此可以列出求截距的方程。若 `ξᵢ > 0`，则 `αᵢ = C`。去掉松弛变量可得硬间隔情形，此时 `αᵢ` 没有上界，间隔约束的互补松弛条件仍然成立。两种情形下，训练样本都通过内积进入对偶问题和对新样本的预测。记 `SV` 为系数为正的样本下标集合。

~~~math
f(x)=\sum_{i\in\mathrm{SV}}\alpha_i y_i(x_i^\top x)+b.
~~~

## 核函数改变数据表示

设 `φ: ℝᵈ → ℋ` 把输入映射到内积空间 `ℋ`。**核函数**直接根据两个原始输入算出内积 `K(x,z) = ⟨φ(x), φ(z)⟩`。在对偶和预测公式中将内积替换成 `K`，就能在 `ℋ` 中训练并应用线性分隔面。这称为**核技巧**。特征空间可以有很多坐标，甚至可以像高斯核一样具有无穷多个坐标。所得边界在输入空间中可以是曲线。

<figure>
  <img src="/images/ai/svm-kernel-methods/feature-map-zh.svg" alt="输入平面中的两个同心环在三维特征空间中变成两层。将半径的平方作为高度后，外环位于水平分隔面上方，内环位于下方。" width="500" height="302">
  <figcaption>图 2。示意图中的映射添加了第三个坐标 x₁² + x₂²。两层之间的水平面对应输入空间中的一条圆形边界。</figcaption>
</figure>

有效的实值核是对称的，并且对任意有限样本集合都必须得到半正定的 Gram 矩阵 `K ∈ ℝⁿˣⁿ`，其元素为 `Kᵢⱼ = K(xᵢ,xⱼ)`。讨论 Mercer 核时，这里所需的是这个有限矩阵条件。对任意系数向量 `v ∈ ℝⁿ`，`vᵀKv` 是 `Σᵢ vᵢφ(xᵢ)` 的平方范数，因此非负。设 `D = diag(y)`，则 `vᵀDKDv = (Dv)ᵀK(Dv) ≥ 0`。因此，对偶中的负二次项是凹的，最大化对偶目标仍然是一个凸优化问题。

- **线性核** `xᵀz` 保留原始表示。
- **多项式核** `(xᵀz + c)ᵖ` 包含特征的乘积。这里 `p` 是正整数，`c ≥ 0`。当 `c > 0` 时，较低次数的乘积也有贡献。
- **径向基函数核**（RBF），也称**高斯核**，为 `exp(−γ‖x − z‖₂²)`。两个输入相同时相似度为 1，之后随距离的平方衰减。正参数 `γ` 设定距离尺度。距离为 `1/√γ` 时，相似度为 `e⁻¹`。

`γ` 较大时，只有邻近训练点的贡献较大，边界可能在个别样本周围形成一小块区域。`γ` 为很小的正数时，相似度接近常数。由于 `Σᵢ αᵢyᵢ = 0`，常数项抵消。将指数函数展开到一阶，就在有界输入区域内得到一个仿射得分。`γ = 0` 时，得分是常数。改变一个坐标的计量单位，会改变它对每个 RBF 距离的平方贡献，因此预处理决定了 `γ` 对应的尺度。

## 两个手算例子

**最宽间隔的分隔面。** 取正例 `(2,1), (4,3)`，负例 `(0,1), (−2,−1)`。最近的一对点 `(2,1)` 与 `(0,1)` 要求 `2w₁ + w₂ + b ≥ 1` 和 `w₂ + b ≤ −1`。两式相减得 `w₁ ≥ 1`，所以每个可行法向量的范数至少为 1。选择 `w = (1,0)` 和 `b = −1` 恰好达到该下界。最近一对点的函数间隔为 1，外侧的两个点的间隔各为 3。因此最近一对点是支持向量，边界为 `x₁ = 1`，总宽度为 `2/‖w‖₂ = 2`。

**省去六个坐标的内积。** 对 `x = (1,2)` 和 `z = (2,−1)`，取 `c = 1` 的二次核，得到 `(2 − 2 + 1)² = 1`。展开平方可得一个常数项、两个一次项和三个二次项。把各项的系数对称地分给两个输入，就得到如下显式特征映射。

~~~math
\phi(x)=(1,\sqrt2 x_1,\sqrt2 x_2,x_1^2,\sqrt2 x_1 x_2,x_2^2).
~~~

由此得到 `φ(x) = (1, √2, 2√2, 1, 2√2, 4)` 和 `φ(z) = (1, 2√2, −√2, 4, −2√2, 1)`。六项对应相乘后相加，得到 `1 + 4 − 4 + 4 − 8 + 4 = 1`，与直接计算的核值完全相同。

## 在含噪同心环上的 NumPy 实验

这个演示实验用由两个含噪同心环组成的**合成数据集**，检验曲线边界能否改善分类。每个类别分别提供 60 条训练样本、20 条验证样本和 20 条测试样本。只有训练集用来估计各特征的均值和标准差。线性基线对带合页损失的原问题进行次梯度更新。RBF 求解器使用简化的**序列最小优化**（SMO），每次更新两个系数。

代码使用 Python 3 和 NumPy，无需外部数据。RBF 函数接收形状为 `(m, d)` 和 `(n, d)` 的数组，返回一个 `(m, n)` 矩阵。求解器保存有符号系数 `βᵢ = yᵢαᵢ`，所以把一个系数增加多少、另一个就减少多少，仍能满足 `Σᵢ βᵢ = 0`。对于可行的一对系数，两者的梯度之差是对偶目标沿该步进方向的斜率。用它除以这对系数的曲率，可确定该方向上的最大值位置，再将步长限制在可行范围内以满足上下界。曲率非正时，代码走完可行的整个步长。允许增加的最大梯度与允许减少的最小梯度之差给出了停止判据。最优解的截距位于这两个梯度之间，因此代码在收敛时取二者的中点。

~~~python
import numpy as np


def make_data():
    rng = np.random.default_rng(42)
    train, val, test = [], [], []
    for label, radius in [(-1, 0.75), (1, 1.35)]:
        angle = rng.uniform(0, 2 * np.pi, 100)
        r = radius + rng.normal(0, 0.16, 100)
        X = r[:, None] * np.column_stack((np.cos(angle), np.sin(angle)))
        X[:, 0] *= 10  # 将第一个坐标改用较小的单位。
        rows = np.column_stack((X, np.full(len(X), label)))
        a, b, c = np.split(rng.permutation(rows), [60, 80])
        train.append(a)
        val.append(b)
        test.append(c)

    train, val, test = map(np.vstack, (train, val, test))
    mean, scale = train[:, :2].mean(axis=0), train[:, :2].std(axis=0)
    return tuple(((rows[:, :2] - mean) / scale, rows[:, 2])
                 for rows in (train, val, test))


def fit_linear(X, y, C, steps=5000):
    w, b = np.zeros(X.shape[1]), 0.0
    for step in range(steps):
        active = y * (X @ w + b) < 1
        # 对除以 n 后的目标取次梯度。
        rate = 1 / (step + 1) ** 0.6
        w -= rate * (w - C * (X[active].T @ y[active])) / len(y)
        b += rate * C * y[active].sum() / len(y)
    return lambda Z: Z @ w + b


def rbf(X, Z, gamma):
    differences = X[:, None, :] - Z[None, :, :]
    return np.exp(-gamma * (differences**2).sum(axis=2))


def fit_rbf(X, y, C, gamma, tolerance=1e-6):
    K = rbf(X, X, gamma)
    beta = np.zeros(len(y))  # beta_i = y_i * alpha_i
    lower, upper = np.minimum(0, y * C), np.maximum(0, y * C)
    gradient = y.copy()  # y @ beta - beta @ K @ beta / 2 的梯度。

    for _ in range(50_000):
        i = np.argmax(np.where(beta < upper - 1e-12, gradient, -np.inf))
        j = np.argmin(np.where(beta > lower + 1e-12, gradient, np.inf))
        gap = gradient[i] - gradient[j]
        if gap <= tolerance:
            break
        # beta[i] 增加的量等于 beta[j] 减少的量。
        room = min(upper[i] - beta[i], beta[j] - lower[j])
        curvature = K[i, i] + K[j, j] - 2 * K[i, j]
        delta = min(room, gap / curvature) if curvature > 0 else room
        beta[i] += delta
        beta[j] -= delta
        gradient -= delta * (K[:, i] - K[:, j])
    else:
        raise RuntimeError("Dual solver reached its iteration limit")

    # 两个可行方向的梯度为最优截距给出上下界。
    b = (gradient[i] + gradient[j]) / 2
    support = np.abs(beta) > 1e-8

    def score(Z):
        return (rbf(Z, X[support], gamma) * beta[support]).sum(axis=1) + b

    return score, support


def accuracy(score, X, y):
    return np.mean(np.where(score(X) >= 0, 1, -1) == y)


(train, val, test) = make_data()
X, y = train
settings = [(0.01, 0.5), (1, 0.001), (1, 0.5), (1, 150)]
models = [("Linear C=1", fit_linear(X, y, C=1), None)]
for C, gamma in settings:
    score, support = fit_rbf(X, y, C, gamma)
    models.append((f"RBF C={C:g}, gamma={gamma:g}", score, support))

# 只根据验证集准确率选择 RBF 参数组合。
winner, selected_score, _ = max(
    models[1:], key=lambda model: accuracy(model[1], *val)
)
print(f"Selected: {winner}")
print("Model                         Train    Val   Test   SVs")
for name, score, support in models:
    sv = "—" if support is None else f"{support.sum()}/{len(y)}"
    print(f"{name:28} {accuracy(score, *train):6.1%} "
          f"{accuracy(score, *val):6.1%} {accuracy(score, *test):6.1%} {sv:>7}")

probes = np.array([[-1.5, 0.0], [0.0, 0.0], [1.5, 0.0]])
scores = ", ".join(f"{value:+.3f}" for value in selected_score(probes))
print(f"Probe scores: {scores}")
~~~

依据验证集准确率选择 RBF 参数组合。为便于学习，下面的输出展示了每个组合的测试得分。在模型选择流程中，应在选定模型后才查看这些得分，并报告入选模型在留出数据上的结果。

~~~text
Selected: RBF C=1, gamma=0.5
Model                         Train    Val   Test   SVs
Linear C=1                    55.0%  40.0%  50.0%       —
RBF C=0.01, gamma=0.5         93.3%  92.5%  90.0% 120/120
RBF C=1, gamma=0.001          53.3%  40.0%  55.0% 120/120
RBF C=1, gamma=0.5            95.0%  97.5%  95.0%  49/120
RBF C=1, gamma=150           100.0%  87.5%  72.5% 120/120
Probe scores: +0.572, -2.813, +0.752
~~~

<figure>
  <img src="/images/ai/svm-kernel-methods/ring-experiment-zh.svg" alt="比较一个线性 SVM 和四组 RBF 参数的验证集与测试集准确率。入选的 RBF 参数 C = 1、γ = 0.5 对应 97.5% 的验证集准确率、95.0% 的测试集准确率，120 个训练样本中保留了 49 个支持向量。γ 最大的一组测试集准确率为 72.5%。" width="500" height="438">
  <figcaption>图 3。准确率与支持向量个数来自本机 NumPy 运行。高亮行按验证集准确率选出。求解原问题的线性基线未计算对偶系数。</figcaption>
</figure>

入选模型在测试集上达到 95.0%，线性基线为 50.0%，入选模型在 120 个训练点中保留了 49 个支持向量。在三个等距的标准化输入 `(−1.5,0), (0,0), (1.5,0)` 上，入选模型的得分为 +0.572、−2.813 和 +0.752。仿射得分无法在两个端点都为正、却在二者的中点为负。两次符号变化表明，拟合的边界与这条直线至少相交两次。固定 `γ = 0.5`，把 `C` 降到 0.01，全部 120 个点仍然起作用，测试集准确率降到 90.0%。在 `C = 1` 时，较小的 `γ = 0.001` 得到欠拟合模型，测试集准确率为 55.0%。最大的 `γ = 150` 拟合了全部训练标签，测试集准确率为 72.5%，这个表现符合过拟合的特征。测试集有 40 条数据，每错一条，准确率就变动 2.5 个百分点。这些结果来自一个固定随机种子的划分，也说明了为何真实数据集需要重复验证。

## 选择模型与估算计算开销

稠密 Gram 矩阵占用 `O(n²)` 内存。对稠密 RBF 输入，构造矩阵的开销为 `O(n²d)`。经典的稠密对偶求解器往往需要大致关于 `n` 的二次到三次方时间，具体取决于求解器和数据。分解方法可以只缓存矩阵的一部分，运行时间取决于更新和核函数求值的次数。一次 RBF 预测需要计算 `n_SV` 个核项，稠密输入下的开销为 `O(n_SV d)`。线性模型在原问题上完整遍历一次的代价为 `O(nd)`，每次预测需要 `O(d)`。

<div class="table-scroll" role="region" aria-label="按数据条件和计算开销比较分类器" tabindex="0">
  <table>
    <thead><tr><th scope="col">模型</th><th scope="col">特征与样本量</th><th scope="col">得分与稀疏性</th><th scope="col">计算开销</th></tr></thead>
    <tbody>
      <tr><th scope="row">线性 SVM</th><td>在给定特征中形成线性边界。适合样本多或特征高维稀疏的场景。</td><td>间隔得分。间隔外的样本没有合页损失。部署模型只需 w 和 b。</td><td>对稠密数据，原问题每遍历一次为 O(nd)，每次预测为 O(d)。</td></tr>
      <tr><th scope="row">RBF 核 SVM</th><td>距离有意义时可以形成曲线边界。适合训练和部署开销可承受的数据规模。</td><td>间隔得分。保存支持向量，并将新输入与它们比较。</td><td>完整 Gram 矩阵占用 O(n²) 内存，每次预测为 O(n<sub>SV</sub>d)。</td></tr>
      <tr><th scope="row">逻辑回归</th><td>对数几率是给定特征的线性函数。适合样本多或特征高维稀疏的场景。</td><td>条件概率估计。每个有限间隔都对损失梯度有贡献。</td><td>对稠密数据，一阶方法每遍历一次为 O(nd)，每次预测为 O(d)。</td></tr>
    </tbody>
  </table>
</div>

有数十万条训练样本时，可以从线性基线开始。如果错误呈现非线性结构，可比较用有限维特征向量近似平移不变核内积的随机傅里叶特征，也可以在表格数据上尝试梯度增强树（GBDT），或在数据与算力充足时考虑神经网络。除了训练开销，也要测量预测延迟，尤其是大多数样本都成为支持向量时。

调参前先检查特征尺度，再通过验证集或交叉验证联合搜索 `C` 和 `γ`。较大的 `C` 与高度局部化的核搭配时，可能拟合个别带噪标签。类别严重不平衡时，应分开检查各类别的错误，并在训练时留出的数据上拟合概率校准模型。对诊断或欺诈筛查之类的决策，应使用有代表性的数据验证，评估相关群体上的校准表现，并将判断有疑义或后果重大的个案交给具备资质的人员复核。

## 学习检查

- 硬间隔 SVM 将最小函数间隔归一化为 1，再最小化法向量的平方范数。
- 软间隔 SVM 通过合页损失为间隔不足量付出代价。`C` 控制该代价相对于范数惩罚的大小。
- 对偶问题使用内积和支持向量的系数。半正定核使对偶目标保持凹性。
- 训练 RBF 核 SVM 时，应缩放特征、联合调整 `C` 和 `γ`，并在估算部署开销时考虑支持向量的数量。

### 练习

1. 在最宽间隔的算例中增加一个负例 `(−3,4)`。求其函数间隔和几何距离，并判断加入它是否会改变最优解。
2. 两个点之差为 `(1,1)`，且 `γ = 0.5`。分别计算第一个坐标乘以 10 前后的 RBF 相似度。解释只用训练集拟合的标准化如何处理这种单位变化。
3. 某团队看到实验中最大 `γ` 对应的训练集准确率为 100%，测试集准确率为 72.5%。说明继续调参时应参考哪个数据划分，以及看到这次测试结果之后，怎样获得一次独立的最终估计。

### 参考解答

1. 得分为 −4，乘以负类标签得到函数间隔 4。法向量的范数为 1，因此距离为 4。原来的最优点满足新约束，所以解保持原样。
2. 相似度分别为 `exp(−1)` 和 `exp(−50.5)`。训练集标准差和均值随单位变化而变换，因此减去均值再除以标准差，会得到与原来相同的标准化差值。
3. 使用验证数据，或在开发数据内部做交叉验证。如果已公布的测试结果影响了开发，就保留一批新的独立样本作为测试集。

### 参考文献

- 查阅了软间隔与核 SVM。Corinna Cortes 和 Vladimir Vapnik（1995），[*Support-Vector Networks*](https://homepages.math.uic.edu/~lreyzin/papers/cortes95.pdf)。
- 查阅了成对的对偶系数更新。John C. Platt（1998），[*Sequential Minimal Optimization: A Fast Algorithm for Training Support Vector Machines*](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/tr-98-14.pdf)。
- 查阅了核近似。Ali Rahimi 和 Benjamin Recht（2007），[*Random Features for Large-Scale Kernel Machines*](https://papers.nips.cc/paper_files/paper/2007/hash/013a006f03dbc5392effeb8f18fda755-Abstract.html)。
- 关于核方法与优化的延伸阅读。Bernhard Schölkopf 和 Alexander J. Smola，[*Learning with Kernels*](https://mitpress.mit.edu/9780262194754/learning-with-kernels/)。

下一节《评价指标、决策阈值与概率校准》将从 SVM 这类模型的得分出发，说明怎样评估得分的排序效果、选择决策阈值和估计概率。
