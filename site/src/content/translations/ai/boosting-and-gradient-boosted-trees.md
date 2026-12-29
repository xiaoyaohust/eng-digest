---
title: "Boosting 与梯度提升树"
description: "推导 AdaBoost 和梯度提升的更新公式，手算两棵树，并用 NumPy 根据验证损失选择停止轮次。"
lang: zh-CN
socialTitle: "Boosting 与梯度提升树"
socialDescription: "推导 AdaBoost 和梯度提升的更新公式，手算两棵树，并用 NumPy 根据验证损失选择停止轮次。"
socialImage:
  src: /images/ai/boosting-gradient-boosted-trees/social-zh.png
  alt: "Boosting 与梯度提升树，图中标出了验证误差曲线的最低点。"
  width: 1200
  height: 630
draft: false
---

一个电池实验室希望根据充电温度预测容量损失。假设平均损失随温度逐渐增加。决策树桩是一棵只划分一次的树，它只能给出两个预测值。它可能在温度较高的一端低估损失，也可能在靠近划分点的位置高估损失。如果各棵树桩的划分点不同，对 Bootstrap 样本上拟合出的树桩取平均可以让变化更平滑，但它们共有的系统误差可能仍然存在。可以让第二棵树桩拟合第一棵留下的带符号修正量。第二棵树桩可以在不同温度处划分，使两棵树的和多出一级台阶。

学完本节后，你应当能够完成以下四项任务。

- 解释 AdaBoost 和梯度提升每轮各自拟合的目标。
- 推导平方误差和二分类对数损失的伪残差，并计算两种损失下的叶节点更新值。
- 手算回归集成的前两轮，并复现一项 NumPy 实验。
- 根据验证曲线选择停止轮次，并解释收缩和树深度对结果的影响。

## 每次拟合一个修正项

Bagging 在原始目标值的重采样数据上独立拟合各棵树，在回归任务中对预测取平均。深树本身就能描述复杂关系，取平均可以降低划分不稳定所带来的方差。Boosting 依次构建各棵树，并将它们相加。每棵新树都依赖当前集成，因此能修正共有误差，降低浅树的偏差。随着修正项增多，集成对噪声也可能更加敏感。

设训练集包含 n 个输入与目标值对 (xᵢ, yᵢ)，L(y, F) 表示目标值为 y、原始分数为 F 时的损失。从使训练总损失最小的常数开始。第 m 轮加入修正项 hₘ(x)，并用学习率 ν 缩放。总共进行 M 轮，且 0 < ν ≤ 1。拟合新树时，已有的树保持固定。这个过程称为**前向分步加法建模**。

~~~math
\begin{aligned}
F_0(x)&=\arg\min_\gamma\sum_{i=1}^n L(y_i,\gamma),\\
F_m(x)&=F_{m-1}(x)+\nu h_m(x),\\
m&=1,\ldots,M.
\end{aligned}
~~~

<figure>
  <img src="/images/ai/boosting-gradient-boosted-trees/parallel-vs-sequential-zh.svg" alt="Bagging 并行拟合两棵树，目标值来自对原始目标值的重采样，随后对两棵树的预测取平均。梯度提升依次拟合当前的伪残差，并将缩放后的修正项加到初始分数上。" width="460" height="520">
  <figcaption>Bagging 反复拟合原始目标值。梯度提升在每次更新后重新计算拟合目标。</figcaption>
</figure>

### AdaBoost 改变各样本的权重

在二分类 AdaBoost 中，标签和基分类器的预测均取 {−1, +1} 中的值。将初始分数设为零，并在 m = 1 时将每个样本的权重 wᵢ⁽ᵐ⁾ 设为 1/n。每轮拟合一个分类器，使加权分类误差最小。加权误差 εₘ 决定该分类器的投票权重 αₘ。将 αₘhₘ(x) 加到分数上，再根据总分数的符号分类。条件成立时，指示函数 𝕀 等于一。样本权重更新式中的正比关系表示更新后仍需归一化，使权重之和等于一。

~~~math
\epsilon_m=\sum_i w_i^{(m)}\mathbb I[y_i\ne h_m(x_i)]
~~~

~~~math
\alpha_m=\tfrac12\ln\frac{1-\epsilon_m}{\epsilon_m}
~~~

~~~math
w_i^{(m+1)}\propto w_i^{(m)}e^{-\alpha_m y_i h_m(x_i)}
~~~

逐轮最小化指数损失 L(y, F) = exp(−yF)，也会得到相同的更新。固定分类器后，分类正确的样本对总损失的贡献等于当前指数损失乘以 e⁻ᵅ，分类错误的样本则乘以 eᵅ。将当前损失归一化为权重后，试探投票权重 α 的目标函数如下所示。令导数为零，得到 e²ᵅ = (1 − εₘ)/εₘ，由此得到上面的投票权重。

~~~math
\begin{aligned}
Q(\alpha)&=(1-\epsilon_m)e^{-\alpha}+\epsilon_m e^\alpha,\\
Q'(\alpha)&=-(1-\epsilon_m)e^{-\alpha}+\epsilon_m e^\alpha.
\end{aligned}
~~~

当 0 < εₘ < 1/2 时，投票权重为正，因此错分样本的相对权重增大。当误差正好为 1/2 时，投票权重为零。误差超过 1/2 时，需要更换学习器，或在允许的情况下翻转它的预测。误差为零时，没有有限的投票权重能使损失最小，因此实现可以停止训练。标签有误的样本可能持续被错分，因而积累很大的权重，因为带符号间隔 yF 越负，指数损失增长越快。梯度提升保留逐步加法模型，并允许选择其他可微损失，改变模型对这类误差的反应。

## 沿预测空间中的梯度更新

普通参数梯度下降对向量 θ ∈ ℝᵏ 沿 −∇θℒ 方向更新，步长为 η（θ ← θ − η∇θℒ）。在梯度提升中，先将训练样本的预测写成向量 **F** = (F(x₁), …, F(xₙ))ᵀ ∈ ℝⁿ。训练损失是各样本损失之和，改变第 i 个坐标只会改变第 i 项。当前集成下这一项的负导数称为**伪残差** rᵢₘ。由这些值组成的向量给出了训练分数在一阶近似下的更新方向。

~~~math
\begin{aligned}
\mathcal L(\mathbf F)&=\sum_{i=1}^n L(y_i,F(x_i)),\\
r_{im}&=-\left.\frac{\partial L(y_i,s)}{\partial s}
          \right|_{s=F_{m-1}(x_i)} .
\end{aligned}
~~~

如果独立更新每个训练分数，就无法得到对新输入的预测规则。Friedman 的梯度提升方法以 n 个伪残差为目标，用最小二乘拟合回归树。得到的函数近似于负梯度方向，也能在未见过的输入上求值。树将输入空间划分为 Jₘ 个叶区域 Rⱼₘ。划分完成后，为每个区域选择一个常数 γⱼₘ，精确或近似地求出原损失沿该叶方向的最小值。下式用求和表示修正项。每个输入只落入一个叶节点，因此只会获得这棵树的一个叶值。

~~~math
\begin{aligned}
Q_j(\gamma)&=\sum_{i:x_i\in R_{jm}} L(y_i,F_{m-1}(x_i)+\gamma),\\
h_m(x)&=\sum_{j=1}^{J_m}\gamma_{jm}\mathbb I[x\in R_{jm}].
\end{aligned}
~~~

### 平方误差给出普通残差

对于 L(y, s) = ½(y − s)²，对平方项求导得到因子 (y − s)，再对括号内的表达式求导得到 −1。因此，伪残差等于目标值减去当前预测值。常数预测 γ 对应的损失导数为 nγ − ∑ᵢyᵢ，所以初始预测是样本均值 ȳ。在一个叶节点内，用同样的方法对修正量求导，此时目标值换成残差。若 nⱼₘ 是叶内的训练样本数，使损失最小的修正量就是这些样本的残差均值。

~~~math
\begin{aligned}
\partial_s L(y,s)&=-(y-s),\\
r_{im}&=y_i-F_{m-1}(x_i),\\
Q'_j(\gamma)&=\sum_{i:x_i\in R_{jm}}(\gamma-r_{im}),\\
\gamma_{jm}&=\frac{1}{n_{jm}}\sum_{i:x_i\in R_{jm}}r_{im}.
\end{aligned}
~~~

<figure>
  <img src="/images/ai/boosting-gradient-boosted-trees/stagewise-fit-zh.svg" alt="四幅图将同一条正弦曲线与第 0、1、5、20 轮得到的阶梯预测曲线进行比较。残差均方根从 1.2649 降至 0.1728。" width="460" height="500">
  <figcaption>在一条无噪声合成曲线上，树桩逐步增加台阶。残差均方根在第 0、1、5、20 轮依次下降。</figcaption>
</figure>

### 二分类对数损失给出概率误差

这里使用 {0, 1} 标签。原始分数 s 是对数几率，p = σ(s) = 1/(1 + e⁻ˢ) 是预测概率。二分类对数损失为 −[y ln p + (1 − y) ln(1 − p)]。先对 p 求导，再乘以 sigmoid 函数的导数。一阶导数化简为 p − y，再求一次导数得到曲率 p(1 − p)。单个样本的梯度绝对值至多为一。

~~~math
\begin{aligned}
\partial_p L &= -y/p+(1-y)/(1-p),\\
\partial_s p &= p(1-p),\\
\partial_s L &= -y(1-p)+(1-y)p=p-y,\\
\partial_s^2 L &= p(1-p).
\end{aligned}
~~~

使用常数分数时，p 等于 ȳ 会使梯度之和为零。当 0 < ȳ < 1 时，初始分数为 ln[ȳ/(1 − ȳ)]。如果样本只有一个类别，截距没有有限的最优值。样本包含两个类别时，回归树依然拟合连续目标 rᵢₘ = yᵢ − pᵢ,ₘ₋₁，其中 pᵢ,ₘ₋₁ 是本轮更新前的概率。

在一个叶节点内，用 pᵢ 表示 pᵢ,ₘ₋₁。Qⱼ 在零点的一阶、二阶导数分别是上面各样本导数之和。牛顿法的一步更新将负的一阶导数除以曲率，使损失的局部二次近似最小。严格的叶节点最优值可能与之不同，也可能无界，例如叶内只有一个类别时。当概率接近零或一时，曲率可能很小，因此实现可以对分母做稳定化处理，或限制更新量。最后通过收缩缩放对数几率的变化量。

~~~math
\begin{aligned}
Q'_j(0)&=\sum_{i:x_i\in R_{jm}}(p_i-y_i),\\
Q''_j(0)&=\sum_{i:x_i\in R_{jm}}p_i(1-p_i),\\
\gamma_{jm}&\approx-\frac{Q'_j(0)}{Q''_j(0)}
=\frac{\sum_{x_i\in R_{jm}}(y_i-p_i)}
{\sum_{x_i\in R_{jm}}p_i(1-p_i)} .
\end{aligned}
~~~

损失函数在某点不可微时，梯度提升也可以使用次梯度。对于绝对误差，伪残差为 sign(yᵢ − Fₘ₋₁(xᵢ))，两者相等时可以取零。Huber 损失在误差接近零时使用普通残差，并将超出阈值的残差幅度截在阈值处。很大的误差可能主导平方误差拟合。这两种损失都能限制单个极端目标值对拟合方向的影响。

## 手算两棵树桩

取六个合成观测，x = (1, 2, 3, 4, 5, 6)，y = (0, 0, 2, 2, 4, 4)。使用平方误差和 ν = 0.5。初始分数 F₀ 是目标值的均值 2。每棵树桩在相邻 x 值的中点处尝试划分，选择令当前残差的叶内平方误差总和最小的阈值。若误差相同，选择较小的阈值。

在阈值 1.5、2.5、3.5、4.5、5.5 处，第一轮划分误差分别为 11.2、4、16/3、4、11.2。选择 2.5，两叶的残差均值分别为 −2 和 1。用各自的一半更新预测值。第二轮在同一组阈值处的划分误差分别为 5.8、4、17/6、0.25、4.3。选择 4.5，两叶的残差均值分别为 −0.75 和 1.5。下表列出各次预测，以及用于拟合的各轮残差。

<div class="table-scroll" role="region" aria-label="手算的两轮更新" tabindex="0">

| x | y | F₀ | rᵢ₁ | F₁ | rᵢ₂ | F₂ |
|---|---|---|---|---|---|---|
| 1 | 0 | 2 | −2 | 1 | −1 | 0.625 |
| 2 | 0 | 2 | −2 | 1 | −1 | 0.625 |
| 3 | 2 | 2 | 0 | 2.5 | −0.5 | 2.125 |
| 4 | 2 | 2 | 0 | 2.5 | −0.5 | 2.125 |
| 5 | 4 | 2 | 2 | 2.5 | 1.5 | 3.25 |
| 6 | 4 | 2 | 2 | 2.5 | 1.5 | 3.25 |

</div>

训练均方误差（MSE）等于预测误差的平方和除以六。三次预测的平方和分别为 16、7、1.9375，对应 MSE 为 2.6667、1.1667、0.3229。选树桩时的划分误差衡量收缩前树桩对残差的拟合程度，训练 MSE 则衡量应用缩放后的更新后整个集成的预测误差。

## 控制拟合程度

Boosting 的轮数控制模型容量。训练损失可以持续下降，但当集成开始拟合噪声时，验证损失可能回升。对于 Bagging 或随机森林，在树的生长规则固定时，增加树的数量主要使平均预测更稳定。在 Boosting 中，每增加一棵树都会改变预测函数，以修正当前集成的误差。

- **收缩与轮数。** 较小的 ν 通常需要较大的 M。减小每轮的更新量可能降低验证损失，代价是需要更多轮。改变 ν 也可能改变下一棵树的划分，所以按固定倍数增加轮数只适合作为起点。
- **早停。** 在验证集上跟踪损失。选择观测到的损失最低的轮次，并保留该轮的预测。训练较长时，可以设定容许轮数，让训练在连续几轮没有改善时继续一段时间。在模型选择完成前保留测试集。
- **树结构。** 一条深度为 d 的路径最多检查 d 个不同特征，这给出了树能表示的特征交互阶数上限。树桩之和表示的是各特征的加性效应。用 `max_depth` 或 `max_leaf_nodes` 限制结构，用 `min_samples_leaf` 防止单个修正量仅依赖少数观测。
- **随机梯度提升。** 每轮按小于 1 的 `subsample` 比例无放回地抽取样本。列采样则限制候选特征。两者都可能降低树的修正项之间的相关性，并减少划分搜索的计算量。每轮数据过少可能削弱拟合效果，尤其是对少见的模式。

## 复现验证曲线

这项示例实验只需要 Python 和 NumPy。合成特征矩阵的形状为 (1180, 6)。两列通过正弦项和交互项决定信号，其余四列是噪声特征，目标值另加标准差为 0.8 的独立高斯噪声。将样本分成 180 条训练数据、400 条验证数据和 600 条测试数据。回归实验对比四种 Boosting 配置，每个叶节点至少有三条训练样本。基线包括一棵深度为六的树，以及两个各由 100 棵同深度树取平均而成的集成。随机森林在每次划分时抽取两个候选特征，两个集成使用相同的 Bootstrap 样本。

每次调用 `boost` 都会返回一个原始分数矩阵。行对应各轮，包含第零轮，列对应各待评估样本。树根据伪残差选择划分。在叶节点内，用伪残差之和除以曲率之和，得到残差均值或二分类的牛顿更新量。二分类示例根据无噪声信号经过 sigmoid 函数得到的概率，另行抽取标签。脚本还会拟合一个一维无噪声切片，用于前面的图。

~~~python
import numpy as np


def fit_tree(x, target, curvature, depth, rng=None, max_features=None):
    # 根据给定目标的平方误差搜索 CART 划分。
    leaf = (target.sum() / curvature.sum(),)
    if depth == 0 or len(target) < 6:
        return leaf
    features = range(x.shape[1])
    if max_features is not None:
        features = rng.choice(x.shape[1], max_features, replace=False)
    best_gain = 0.0
    split = None
    for feature in features:
        order = np.argsort(x[:, feature], kind="stable")
        values = x[order, feature]
        counts = np.arange(1, len(target))
        sums = np.cumsum(target[order])
        # 减去父节点的得分，得到平方误差的下降量。
        gain = (
            sums[:-1] ** 2 / counts
            + (sums[-1] - sums[:-1]) ** 2 / (len(target) - counts)
            - sums[-1] ** 2 / len(target)
        )
        valid = (values[:-1] < values[1:]) & (counts >= 3)
        valid &= len(target) - counts >= 3
        gain[~valid] = -np.inf
        cut = gain.argmax()
        if gain[cut] > best_gain:
            best_gain = gain[cut]
            split = feature, (values[cut] + values[cut + 1]) / 2
    if split is None:
        return leaf
    feature, threshold = split
    left = x[:, feature] <= threshold
    children = [
        fit_tree(x[mask], target[mask], curvature[mask], depth - 1, rng, max_features)
        for mask in (left, ~left)
    ]
    return feature, threshold, *children


def predict(tree, x):
    if len(tree) == 1:
        return np.full(len(x), tree[0])
    feature, threshold, left, right = tree
    mask = x[:, feature] <= threshold
    result = np.empty(len(x))
    result[mask] = predict(left, x[mask])
    result[~mask] = predict(right, x[~mask])
    return result


def sigmoid(score):
    return np.exp(-np.logaddexp(0, -score))


def boost(x, y, evaluation, rate, depth, rounds, binary=False):
    # 保存每轮的原始预测值，包括初始常数。
    mean = y.mean()
    initial = np.log(mean / (1 - mean)) if binary else mean
    train = np.full(len(y), initial)
    history = np.empty((rounds + 1, len(evaluation)))
    history[0] = initial
    for m in range(1, rounds + 1):
        probability = sigmoid(train) if binary else train
        curvature = probability * (1 - probability) if binary else np.ones(len(y))
        # 在此教学实现中，为二分类的近零曲率设下限。
        tree = fit_tree(x, y - probability, np.maximum(curvature, 1e-8), depth)
        train += rate * predict(tree, x)
        history[m] = history[m - 1] + rate * predict(tree, evaluation)
    return history


def signal(x):
    return 1.7 * np.sin(2.8 * x[:, 0]) + 1.3 * x[:, 0] * x[:, 1]


def mse(y, prediction):
    return np.mean((prediction - y) ** 2, axis=-1)


rng = np.random.default_rng(23)
x = rng.uniform(-1, 1, (1180, 6))
y = signal(x) + rng.normal(0, 0.8, len(x))
train_x, val_x, test_x = np.split(x, [180, 580])
train_y, val_y, test_y = np.split(y, [180, 580])
evaluation = np.concatenate([train_x, val_x, test_x])
curves = {}
print("rate depth round train_MSE val_MSE final_val_MSE test_MSE")
for rate in (0.5, 0.1):
    for depth in (1, 3):
        history = boost(train_x, train_y, evaluation, rate, depth, 300)
        train, val, test = np.split(history, [180, 580], axis=1)
        train_error, val_error = mse(train_y, train), mse(val_y, val)
        best = val_error.argmin()
        curves[rate, depth] = train_error, val_error
        print(f"{rate:.1f} {depth} {best:3d} {train_error[best]:.4f} "
              f"{val_error[best]:.4f} {val_error[-1]:.4f} {mse(test_y, test[best]):.4f}")

unit = np.ones(len(train_y))
single = fit_tree(train_x, train_y, unit, depth=6)
print(f"single tree test MSE {mse(test_y, predict(single, test_x)):.4f}")
draws = rng.integers(len(train_y), size=(100, len(train_y)))
for name, features in (("bagging", None), ("random forest", 2)):
    trees = [fit_tree(train_x[i], train_y[i], unit, 6, rng, features) for i in draws]
    average = np.mean([predict(tree, test_x) for tree in trees], axis=0)
    print(f"{name} test MSE {mse(test_y, average):.4f}")

# 拟合一维无噪声切片，用于绘制各阶段的图。
grid = np.linspace(-1, 1, 161)[:, None]
truth = 1.7 * np.sin(2.8 * grid[:, 0])
stages = boost(grid, truth, grid, rate=0.5, depth=1, rounds=20)
print("slice round residual_RMS")
for m in (0, 1, 5, 20):
    print(f"{m:2d} {np.sqrt(mse(truth, stages[m])):.4f}")

# 沿用相同的特征划分，并单独抽取二分类标签。
labels = rng.binomial(1, sigmoid(signal(x)))
label_train, label_val, _ = np.split(labels, [180, 580])
scores = boost(train_x, label_train, val_x, 0.1, 2, 25, binary=True)
log_loss = np.mean(np.logaddexp(0, scores) - label_val * scores, axis=1)
print(f"binary validation log-loss at rounds 0 and 25: {log_loss[0]:.4f} {log_loss[25]:.4f}")
~~~

下表报告各配置在第 0 至 300 轮内的最低验证 MSE、第 300 轮的验证 MSE，以及所选轮次的测试 MSE。只根据验证 MSE 选择配置，完成选择后，再用留出的测试集比较已固定的配置和基线。

<div class="table-scroll" role="region" aria-label="合成数据上的回归实测误差" tabindex="0">

| 模型 | 所选轮次 | 训练 MSE | 验证 MSE | 第 300 轮验证 MSE | 测试 MSE |
|---|---:|---:|---:|---:|---:|
| Boosting，ν = 0.5，深度 1 | 9 | 0.7844 | 0.8665 | 1.1277 | 0.9413 |
| Boosting，ν = 0.5，深度 3 | 5 | 0.3477 | 0.7448 | 0.9732 | 0.8196 |
| Boosting，ν = 0.1，深度 1 | 82 | 0.7176 | 0.8605 | 0.9083 | 0.9239 |
| Boosting，ν = 0.1，深度 3 | 27 | 0.3563 | 0.7280 | 0.9104 | 0.8003 |
| 单棵树 | — | — | — | — | 1.0659 |
| Bagging | — | — | — | — | 0.8144 |
| 随机森林 | — | — | — | — | 0.9664 |

</div>

<figure>
  <img src="/images/ai/boosting-gradient-boosted-trees/validation-curves-zh.svg" alt="深度为三的树在各 Boosting 轮次的训练与验证均方误差实测结果。学习率为 0.5 时，验证 MSE 在第 5 轮最低；学习率为 0.1 时，在第 27 轮最低。此后验证误差回升，训练误差继续下降。" width="460" height="500">
  <figcaption>合成数据上的深度三回归树。圆点标记验证误差最低处，虚线在该处由总体下降转为总体上升。</figcaption>
</figure>

当树的深度为三时，ν 从 0.5 降至 0.1，验证误差的最低点从第 5 轮移到第 27 轮，数值从 0.7448 降到 0.7280。在两种学习率下，深度为一的模型都有更高的验证误差。合成信号中的交互项可以通过较深树的划分结构来建模。Bagging 在测试集上的表现接近所选的 Boosting 模型。随机森林每次划分从六个特征中抽取两个作为候选，两个信号特征有可能都未抽到。这些测量来自一次抽样和一套基线配置。独立的二分类示例中，验证对数损失从第零轮的 0.6926 降至第 25 轮的 0.6422。

## 按数据特点选择集成方法

<div class="table-scroll" role="region" aria-label="三种集成方法的比较" tabindex="0">

| 比较维度 | Bagging 与随机森林 | AdaBoost | 梯度提升树 |
|---|---|---|---|
| 拟合目标与训练顺序 | 在独立的 Bootstrap 样本上拟合原始标签 | 依次拟合加权分类误差 | 依次拟合损失的负梯度 |
| 对此处基学习器的主要作用 | 降低深树的方差 | 降低弱分类器的偏差 | 降低浅树的偏差，并通过正则化控制方差 |
| 增加树的数量 | 在树的设置固定时使平均值更稳定 | 可能使权重集中在错误标签上 | 验证损失达到最低后，可能开始拟合噪声 |
| 主要设置 | 树深度和特征采样 | 基学习器的能力和轮数 | 收缩、停止轮次、树深度和采样 |
| 对极端观测的敏感性 | 取决于划分和叶值所用的准则 | 指数损失会放大负间隔很大的样本的损失 | 取决于损失函数和叶值更新 |
| 适合尝试的情形 | 深树不稳定，且训练可以并行 | 二分类标签准确，弱分类器能优于随机猜测 | 结构化数据中存在浅树能够修正的系统误差 |

</div>

Boosting 各轮存在前后依赖，无法像随机森林中的各棵树那样独立训练。在高噪声或小样本数据上，检查所选轮次与验证损失在不同划分下是否稳定。也要检查训练输入范围边缘处的预测。树的和可能给出超出已观测目标值范围的数值，但当某个特征的输入值越过该特征的全部已学习阈值后，它继续变化也不会改变分数。模型无法在该区间延续上升或下降趋势。

在高风险决策中，如果预测针对未来样本，应按时间顺序划分数据。最终测试集须与早停和校准所用的数据分开。在留出的观测上检查概率校准，报告相关子群体的误差及样本数。将需要判断的案例交给具备相应资质的人员复核，并在部署后持续监测子群体误差。

### 要点

- AdaBoost 通过指数损失调整样本权重。梯度提升用树拟合当前损失的负梯度。
- 二分类对数损失下的伪残差是连续值，所以梯度提升使用回归树。叶节点的修正量改变的是对数几率。
- 平方误差对应普通残差与叶内残差均值。Huber 和绝对误差可以限制极端残差对拟合方向的影响。
- 用验证数据选择学习率、树结构及停止轮次。在独立的测试集上评估所选配置。

### 练习

1. 在手算示例中，将学习率改为 1，并将第一个阈值保留为 2.5。计算 F₁、第二轮残差、第二个阈值和 F₂。
2. 在一个二分类叶节点内，当前预测概率为 (0.2, 0.4, 0.7)，标签为 (1, 0, 1)。计算伪残差和收缩前的一步牛顿叶值。
3. 当 ν = 0.1 时，你在第 20 轮结束训练，此时验证损失还在下降。当 ν = 0.5 时，验证损失在第 8 轮达到最低点，随后回升。描述如何在不使用测试集的情况下比较两者。

### 参考解答思路

1. 首次更新得到 F₁ = (0, 0, 3, 3, 3, 3)。残差为 (0, 0, −1, −1, 1, 1)。重新评估五个阈值。在 4.5 处，叶内平方误差之和达到最小值 1。两个修正量分别为 −0.5 和 1，得到 F₂ = (−0.5, −0.5, 2.5, 2.5, 4, 4)。
2. 伪残差为 (0.8, −0.4, 0.3)，和为 0.7，曲率之和为 0.16 + 0.24 + 0.21 = 0.61。原始对数几率的修正量为 0.7/0.61 ≈ 1.1475。
3. 在相同验证方案下延长较低学习率的训练，留出更多轮次来观察最低点。比较两次训练所观测到的最低验证损失和训练预算。确定配置后再使用独立测试集。

### 参考文献

已查阅的资料

- Freund 和 Schapire（1997），[A Decision-Theoretic Generalization of On-Line Learning and an Application to Boosting](https://doi.org/10.1006/jcss.1997.1504)。
- Friedman（2001），[Greedy Function Approximation: A Gradient Boosting Machine](https://doi.org/10.1214/aos/1013203451)。
- Friedman（2002），[Stochastic Gradient Boosting](https://doi.org/10.1016/S0167-9473(01)00065-2)。

延伸阅读

- Hastie、Tibshirani 和 Friedman（2009），[The Elements of Statistical Learning](https://link.springer.com/book/10.1007/978-0-387-84858-7) 第 10 章“Boosting and Additive Trees”。

下一节**常用梯度提升框架的核心思想**将基于这些更新方法，解释各框架如何在更大的数据集上高效评估划分和生长树。
