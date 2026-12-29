---
title: "常用梯度提升框架的核心思想"
description: "推导正则化分裂增益，理解直方图与树生长策略，并实测有序目标统计如何影响标签泄漏。"
lang: zh-CN
socialTitle: "常用梯度提升框架的核心思想"
socialDescription: "理解 XGBoost、LightGBM 和 CatBoost 如何选择划分、构建树和处理类别数据。"
socialImage:
  src: /images/ai/gradient-boosting-frameworks/social-zh.png
  alt: "常用梯度提升框架的核心思想，配有对称树共享划分条件的示意图。"
  width: 1200
  height: 630
draft: false
---

一家零售商希望用一百万条运输记录、数百列特征预测延迟交付。部分仓库只偶尔上报包裹重量，承运商和仓库编号各有数千种取值。[上一节](/zh/ai/boosting-and-gradient-boosted-trees/)介绍了如何在梯度提升的每一轮中拟合一棵树来修正当前预测。当数据达到这个规模，逐特征反复排序或扫描已排序的样本，会使搜索划分的成本很高。新增分支还需带来足以抵偿额外复杂度的收益，而根据交付结果编码编号，可能让模型看到它原本要预测的标签。XGBoost、LightGBM 和 CatBoost 从不同阶段处理这些问题。

学完本节后，你应当能够完成以下四项任务。

- 从损失函数的一阶和二阶导数推导正则化叶权与划分增益。
- 用直方图汇总计算划分，并解释树生长规则如何改变树的形状。
- 计算有序目标统计，并区分它与有序梯度提升。
- 通过实验和验证方案判断各框架的取舍。

## 用梯度和曲率衡量划分

在第 m 轮固定已有的集成模型，记第 i 行当前的原始分数为 sᵢ = ŷᵢ⁽ᵐ⁻¹⁾。每个输入 xᵢ 是 ℝᵖ 中的向量，p 为特征数。这里的目标值和分数都是标量。对分数求导，得到 n 个一阶导数 gᵢ 和 n 个二阶导数 hᵢ。负梯度给出修正方向，曲率衡量修正量增大时斜率变化的速度。

~~~math
\begin{aligned}
g_i &= \left.\partial_s l(y_i,s)\right|_{s=s_i},\\
h_i &= \left.\partial_s^2 l(y_i,s)\right|_{s=s_i}.
\end{aligned}
~~~

设 fₘ 为新树，l 为单行损失函数。XGBoost 用二阶泰勒展开近似加入 fₘ(xᵢ) 后的损失变化。常数项 ∑ᵢ l(yᵢ, sᵢ) 和已有树的惩罚项在本轮均固定，可以省去。下式的 Ω(fₘ) 给有 T 个叶节点且叶权为 wⱼ 的树施加惩罚。非负系数 γ 是每个叶节点的代价，λ ≥ 0 是叶权平方项的系数。计算完成后可以用学习率缩放拟合出的树。

~~~math
\Omega(f_m)=\gamma T+\tfrac12\lambda\sum_{j=1}^T w_j^2
~~~

~~~math
\begin{aligned}
\widetilde{\mathcal L}^{(m)}
&=\sum_{i=1}^n\left[g_i f_m(x_i)
  +\tfrac12 h_i f_m(x_i)^2\right]\\
&\quad +\gamma T+\tfrac12\lambda\sum_{j=1}^T w_j^2 .
\end{aligned}
~~~

索引集合 Iⱼ 中的每一行都获得同一个更新量 wⱼ。将它们的导数分别求和，得到 Gⱼ = ∑ᵢ∈Iⱼ gᵢ 和 Hⱼ = ∑ᵢ∈Iⱼ hᵢ。重组后的目标函数是若干独立二次函数之和。当 Hⱼ + λ > 0 时，对叶节点代价 Qⱼ 求导并令其为零，就得到最优解。分母为零时，代价函数是线性函数或常数，更新需要额外的约束或规则。对于半平方误差，泰勒近似就是精确结果，且 hᵢ = 1。对于以原始对数几率 sᵢ 表示的二分类对数损失，gᵢ = pᵢ − yᵢ，hᵢ = pᵢ(1 − pᵢ)，其中 pᵢ 是 sᵢ 经 Sigmoid 函数变换后的值。

~~~math
\begin{aligned}
\widetilde{\mathcal L}^{(m)}
 &= \gamma T + \sum_{j=1}^T Q_j(w_j),\\
Q_j(w_j) &= G_jw_j+\tfrac12(H_j+\lambda)w_j^2,\\
0 &= G_j+(H_j+\lambda)w_j^*,\\
w_j^* &= -\frac{G_j}{H_j+\lambda}.
\end{aligned}
~~~

将 wⱼ* 代入线性项，得到 −Gⱼ²/(Hⱼ + λ)。二次项的大小为线性项的一半，符号相反。

~~~math
\widetilde{\mathcal L}^*
  = -\tfrac12\sum_{j=1}^T\frac{G_j^2}{H_j+\lambda}+\gamma T
~~~

对一个候选划分，父节点的导数和为 Gₚ = Gʟ + Gʀ、Hₚ = Hʟ + Hʀ。用父节点的最小代价减去两个子节点的最小代价。其他叶节点的项相互抵消，而用两个叶节点取代一个叶节点需多付出一个 γ。

~~~math
\begin{aligned}
\mathrm{Gain}
&= \tfrac12\Biggl[
   \frac{G_L^2}{H_L+\lambda}
   +\frac{G_R^2}{H_R+\lambda}\\
&\qquad -\frac{(G_L+G_R)^2}{H_L+H_R+\lambda}
   \Biggr]-\gamma .
\end{aligned}
~~~

对于逐样本二阶可微的损失，只要局部二次近似的曲率合适，就能用相同的两个输入计算划分增益。固定 Gⱼ 且 Hⱼ 为正时，正则化后保留的叶权比例为 Hⱼ/(Hⱼ + λ)。总曲率较小的叶节点通常样本较少，叶权的相对收缩幅度更大。加入一个叶节点的 γ 代价形成了明确的门槛，划分必须产生正增益。后续剪枝也可以移除达不到相应增益要求的分支。

**稀疏感知划分**只扫描有观测值的样本。对于每个候选阈值，根据缺失样本的导数和，分别计算将它们整组送往左侧和右侧的增益。随划分保存较优的方向，预测时遇到该特征缺失的新样本就按此方向走。XGBoost 最初的近似方法用**加权分位数草图**减少候选阈值。它用紧凑的数据结构概括特征值的排序位置，其中第 i 行的权重是 hᵢ。候选切点按累计曲率间隔选取。曲率为正常数时，这就退化为普通的分位数排序。

## 先分箱汇总，再计算增益

LightGBM 采用了**基于直方图的划分**。将连续特征映射到 B 个整数箱，例如 255 个箱，在节点内累加各箱的导数和 (Gᵦ, Hᵦ)。前缀和给出每个箱边界左侧的导数和，用节点总量减去它即可得到右侧的导数和，再代入同一个增益公式。对一个有 N 行的节点，扫描某个特征的已排序样本需要 O(N) 的成本。建好直方图后，扫描候选切点只需 O(B)。构建直方图时仍需访问相关样本。小整数箱编号比浮点特征值占用更少的空间，紧凑的工作数组也能减少缓存未命中。

划分后的两个子节点恰好覆盖父节点的样本。对于每个特征的每个箱，父节点直方图等于两份子节点直方图之和。构建较小子节点的直方图，再用父节点的直方图减去它，即可得到较大子节点的直方图。当两个子节点的大小接近时，汇总访问的行数约为分别构建两份直方图的一半。子节点大小相差越大，节省越多，另需对各箱做一次减法。

<figure>
  <img src="/images/ai/gradient-boosting-frameworks/histogram-subtraction-zh.svg" alt="六个特征值进入三个箱。第一个箱边界的前缀和给出计算增益所需的左右导数和。较大子节点的每一箱等于父节点对应箱减去较小子节点对应箱。" width="460" height="425">
  <figcaption>箱边界定义候选阈值。用前缀和计算阈值的增益，并通过父子直方图作差复用已有计算。</figcaption>
</figure>

LightGBM 的**基于梯度的单边采样（GOSS）**保留绝对梯度最大的 a 比例样本，再从剩余样本中均匀抽取占原始总行数 b 比例的样本，其中 0 < b ≤ 1 − a。为每个抽中的小梯度样本乘上系数 (1 − a)/b，即它被抽中的概率的倒数。对固定划分，这会在期望上还原小梯度样本组的梯度和。增益依赖于这些和的非线性组合，因此估计仍可能有偏。**互斥特征捆绑（EFB）**用互不重叠的箱编号区间，将很少同时出现非零值的稀疏列压入同一列。例如，承运商独热编码的不同列可以捆在一起。有效特征变少，需要扫描的直方图也随之减少。如果捆绑允许少量非零值冲突，就会用一部分信息精度换取压缩。

## 决定在哪个叶节点继续划分

按层生长优先处理较浅的节点，每个节点自行选择划分条件。按叶生长维护一个待划分叶节点的队列，从中选择当前增益最大的叶节点进行划分，深度不限于特定层。在相同的叶节点预算下，这种选择通常能把更多的预算用在可以降低训练损失的地方，但它只对下一步做优化。数据量小时，可能出现只拟合到少数异常样本的长分支。应限制叶节点数量和深度，并规定每个叶节点的最小样本数。

CatBoost 的**对称树**也称不经意树，同一深度的所有节点共享划分特征和条件。深度为 d 时，树有一张含 2ᵈ 个叶权的表。d 次比较各产生一个比特，向左为 0，向右为 1。将这些比特拼成索引，就可以查得叶权。共享条件限制了模型可拟合的树形结构，也让每棵树处理单个输入的工作量固定。树数较多的集成和深树的大型叶权表仍有推理和内存开销。

<figure>
  <img src="/images/ai/gradient-boosting-frameworks/tree-growth-zh.svg" alt="三棵有四个叶节点的树分别展示优先处理较浅节点、沿一侧的高增益路径向深处生长，以及每层共享条件并生成两比特叶节点索引。" width="460" height="342">
  <figcaption>三个例子都有四个叶节点，生长规则决定划分发生的位置，以及推理时哪些条件能够共享。</figcaption>
</figure>

## 用排在前面的标签编码类别

将承运商编号替换成平均交付结果，可以让学习器在同一承运商的多行样本之间共享信息。用整个训练集计算均值，会把当前行的标签算进去。如果某个类别只出现一次，未经平滑的特征值就等于标签。推理时拿不到新样本的标签，因此这个特征与结果之间的关系会发生偏移。

CatBoost 的**有序目标统计**给每个训练样本 k 随机分配一个排列位置 σ(k)。这里的 xₖ 指一个特征的类别取值。类别相同时，指示函数 𝕀(xⱼ = xₖ) 为 1，否则为 0。对第 k 行，只统计排在它前面且类别相同的样本数及其标签之和。先验 P 提供基准值，强度 a > 0 相当于伪计数。应选用独立于当前行标签的先验，避免把该标签带进自己的特征。无匹配历史时，编码取 P；匹配样本较多时，观测均值起主要作用。测试样本使用全部训练样本的统计量和同样的平滑方式，未见过的类别取 P。

~~~math
\hat x_k =
\frac{\sum_{\sigma(j)<\sigma(k)} \mathbb I(x_j=x_k)y_j + aP}
     {\sum_{\sigma(j)<\sigma(k)} \mathbb I(x_j=x_k) + a}
~~~

即使所有特征都是数值型，也会出现相关的预测偏移。在标准梯度提升中，为训练样本打分以计算下一轮梯度的模型，已经拟合过这条样本。**有序梯度提升**用仅在该样本之前的前缀上训练的模型打分，再结合该行的标签计算梯度。使用多个排列可以降低对单一顺序及其短前缀噪声的依赖。为每个前缀保留一个独立的完整模型代价很高。CatBoost 让辅助模型共享树结构，同时维护各自前缀的统计量，因此相比普通梯度提升仍会增加计算量和状态。

## 手算六行样本

考虑一个合成平方误差的梯度提升轮次，取 hᵢ = 1 和 γ = 0.5。一维输入 xᵢ 已排序，梯度等于当前分数减去标签。以 2.5 为切点，两行划到左侧，四行划到右侧。

<div class="table-scroll" role="region" aria-label="六行合成样本及其导数" tabindex="0">

| 行号 i | xᵢ | gᵢ | hᵢ | 箱 |
| --- | --- | --- | --- | --- |
| 1 | 1 | −4 | 1 | 1 |
| 2 | 2 | −2 | 1 | 1 |
| 3 | 3 | 1 | 1 | 2 |
| 4 | 4 | 1 | 1 | 2 |
| 5 | 5 | 2 | 1 | 3 |
| 6 | 6 | 2 | 1 | 3 |

</div>

左侧导数和为 (Gʟ, Hʟ) = (−4 − 2, 1 + 1) = (−6, 2)。右侧导数和为 (Gʀ, Hʀ) = (1 + 1 + 2 + 2, 1 + 1 + 1 + 1) = (6, 4)。父节点的导数和为 (0, 6)，因此它的叶权为零，增益中的父节点梯度平方项也为零。用下面两个惩罚系数计算，候选划分都能改善目标值。取 λ = 2 时，较小叶节点保留一半的权重幅度，较大叶节点保留三分之二。

~~~math
\begin{gathered}
\lambda=0:\quad (w_L^*,w_R^*)=(3,-1.5),\\
\mathrm{Gain}=\tfrac12(36/2+36/4)-0.5=13;\\[2pt]
\lambda=2:\quad (w_L^*,w_R^*)=(1.5,-1),\\
\mathrm{Gain}=\tfrac12(36/4+36/6)-0.5=7.
\end{gathered}
~~~

三个箱的导数和分别是 (−6, 2)、(2, 2)、(4, 2)。在第一个箱后切分时，前缀和为 (−6, 2)，剩余量为 (0, 6) − (−6, 2) = (6, 4)，因此 λ = 2 时的增益为 7。第二个箱后的左右导数和为 (−4, 4) 和 (4, 2)，增益为 ½(16/6 + 16/4) − 0.5 = 17/6。第一个箱边界胜出。若要继续生长较大子节点，可以先构建较小子节点的直方图 [(−6, 2), (0, 0), (0, 0)]，再从父节点的直方图中逐箱减去它，得到 [(0, 0), (2, 2), (4, 2)]。

## 用 NumPy 实测取舍

这项示例实验只依赖 Python 和 NumPy，两份数据集都在本机生成。第一份有 2,000 行训练样本和 1,000 行留出样本。信号是在 0.22 处有跳跃的正弦曲线，并叠加标准差为 0.2 的高斯噪声。用单特征决策树桩做 60 轮正则化平方误差梯度提升，对比精确搜索与三种分辨率的等宽直方图。各方法的正则化、最小叶样本数、学习率、数据切分和轮次保持一致。分数和梯度数组的形状为 (2000,)，直方图数组的形状为 (B,)。候选统计只计入两侧样本数都满足下限的边界，度量的是增益评估次数，排序、分箱和汇总的成本另计。

第二份数据的类别编号有 1,400 种可能取值，随机抽取 1,800 行用于训练，另取 1,600 行留出。目标值来自与编号独立的标准正态分布。在两种单列编码上分别拟合相同的带截距和斜率的回归。两个模型的留出数据编码都只用训练统计量。全集编码也用这份统计量为每条训练样本编码，因而带入了当前行的标签。另外用训练目标均值构造一个不依赖特征的常数基线。

~~~python
import numpy as np


def fit_stumps(x, y, x_test, bins=None):
    lam, gamma, rate, min_leaf = 2, 0.05, 0.15, 12
    order = np.argsort(x)
    xs, ys = x[order], y[order]
    n = len(xs)

    # 候选切点仅由训练输入生成。
    if bins is None:
        cuts = (xs[:-1] + xs[1:]) / 2
        left_count = np.arange(1, n)
    else:
        cuts = np.linspace(xs[0], xs[-1], bins + 1)[1:-1]
        bin_id = np.searchsorted(cuts, xs, side="left")
        left_count = np.bincount(bin_id, minlength=bins).cumsum()[:-1]

    valid = (left_count >= min_leaf) & (n - left_count >= min_leaf)
    h_left = left_count[valid]  # 平方误差下 h_i = 1。
    h_right = n - h_left
    pred = np.full(n, ys.mean())
    test_pred = np.full(len(x_test), ys.mean())
    evaluations = 0
    for _ in range(60):
        g = pred - ys
        if bins is None:
            prefix = g.cumsum()[:-1]
        else:
            prefix = np.bincount(bin_id, weights=g, minlength=bins).cumsum()[:-1]

        g_left = prefix[valid]
        g_right = g.sum() - g_left
        gain = 0.5 * (
            g_left**2 / (h_left + lam)
            + g_right**2 / (h_right + lam)
            - g.sum()**2 / (n + lam)
        ) - gamma
        evaluations += gain.size
        best = gain.argmax()
        if gain[best] <= 0:
            pred -= rate * g.sum() / (n + lam)
            test_pred -= rate * g.sum() / (n + lam)
            continue
        cut = cuts[valid][best]
        w_left = -g_left[best] / (h_left[best] + lam)
        w_right = -g_right[best] / (h_right[best] + lam)
        pred += rate * np.where(xs <= cut, w_left, w_right)
        test_pred += rate * np.where(x_test <= cut, w_left, w_right)
    return test_pred, evaluations


def rmse(y, prediction):
    return np.sqrt(np.mean((y - prediction)**2))


def target_statistics(ids, y, test_ids, permutation, categories):
    sums = np.zeros(categories)
    counts = np.zeros(categories, dtype=int)
    ordered = np.empty(len(y))
    # 先编码当前行，再加入它的标签。先验为 0，权重为 1。
    for i in permutation:
        c = ids[i]
        ordered[i] = sums[c] / (counts[c] + 1)
        sums[c] += y[i]
        counts[c] += 1
    full = sums / (counts + 1)
    return full[ids], ordered, full[test_ids]


rng = np.random.default_rng(42)
x = rng.uniform(-1, 1, 3000)
y = np.sin(5 * x) + 1.3 * (x > 0.22) + rng.normal(0, 0.2, x.size)
for bins in (None, 8, 32, 128):
    pred, count = fit_stumps(x[:2000], y[:2000], x[2000:], bins)
    name = "Exact" if bins is None else f"B={bins}"
    print(f"{name:>5} {rmse(y[2000:], pred):.4f} {count:>7,d}")

rng = np.random.default_rng(91)
ids = rng.integers(1400, size=3400)
y = rng.normal(size=3400)
full, ordered, test_enc = target_statistics(
    ids[:1800], y[:1800], ids[1800:], rng.permutation(1800), 1400
)
for name, enc in (("Full", full), ("Ordered", ordered)):
    design = np.column_stack((np.ones(enc.size), enc))
    intercept, slope = np.linalg.lstsq(design, y[:1800], rcond=None)[0]
    train_error = rmse(y[:1800], intercept + slope * enc)
    test_error = rmse(y[1800:], intercept + slope * test_enc)
    print(f"{name:>7} {train_error:.4f} {test_error:.4f}")
print(f"   Mean {rmse(y[:1800], y[:1800].mean()):.4f} "
      f"{rmse(y[1800:], y[:1800].mean()):.4f}")
~~~

下表给出 Python 3.11.4 和 NumPy 2.0.2 的运行输出。RMSE 是预测均方误差的平方根，单位与目标值相同。

<div class="table-scroll" role="region" aria-label="划分搜索实测结果" tabindex="0">

| 划分搜索 | 测试 RMSE | 增益评估次数 |
| --- | ---: | ---: |
| 精确搜索 | 0.3831 | 118,620 |
| 8 个箱 | 0.4920 | 420 |
| 32 个箱 | 0.4028 | 1,860 |
| 128 个箱 | 0.3830 | 7,620 |

</div>

<div class="table-scroll" role="region" aria-label="目标编码实测结果" tabindex="0">

| 编码或基线 | 训练 RMSE | 测试 RMSE |
| --- | ---: | ---: |
| 全训练集目标编码 | 0.6902 | 1.1876 |
| 有序目标统计 | 1.0143 | 1.0000 |
| 训练目标均值 | 1.0143 | 0.9996 |

</div>

<figure>
  <img src="/images/ai/gradient-boosting-frameworks/numpy-results-zh.svg" alt="在合成回归数据上，128 个箱的测试 RMSE 与精确搜索接近，增益评估分别为 7,620 次和 118,620 次。在只有噪声的类别数据上，全训练集编码的 RMSE 从训练时的 0.6902 升至测试时的 1.1876。有序编码接近训练目标均值基线。" width="460" height="596">
  <figcaption>本机 NumPy 实测结果。在本次抽样中，更细的分箱恢复了精度；使用有序统计后，全集编码在纯噪声数据上显示出的训练优势消失。</figcaption>
</figure>

128 个箱的测试误差接近精确搜索，增益评估量约为其十六分之一。8 个箱合并了更多候选阈值，限制了树桩能够表示跳跃的位置。执行时间需要另行测量。第二项实验中，全集特征拟合了噪声，使得训练误差下降，但这种表面上的信号在留出集上消失。有序编码接近常数基线。这项实验单独考察编码方式。若要比较三个库，应在有代表性的数据集上拟合它们的完整模型。

## 根据数据与约束选择框架

这些典型配置有若干共同点。所选模式、数据表示与硬件都会影响训练和推理。

<div class="table-scroll" role="region" aria-label="根据数据和运行约束比较框架" tabindex="0">

| 比较维度 | XGBoost | LightGBM | CatBoost |
| --- | --- | --- | --- |
| 划分搜索 | 数值特征支持精确和近似搜索，包括直方图模式 | 扫描直方图，并用父子直方图作差 | 对称模式使用量化特征，同层共享划分条件 |
| 树生长 | 兼容的模式下可按层或按增益优先生长 | 按叶生长，可限制深度 | 默认使用对称树，也支持其他生长模式 |
| 类别 | 支持的模式下原生划分类别集合或采用独热划分 | 在类别编码上寻找集合划分，可调整平滑程度 | 有序目标统计，部分特征使用独热处理 |
| 缺失值 | 在树划分时学习默认方向 | 支持缺失值划分，可配置如何处理零值 | 数值缺失可排在所有观测值之前或之后，也可禁止缺失值 |
| 训练和内存 | 直方图模式降低扫描成本，适用于稀疏数据 | 紧凑箱编号和捆绑有利于处理宽稀疏表 | 有序模式和类别统计可能增加训练状态 |
| 推理 | 成本取决于遍历的深度和树的数量 | 深分支可能增加尾部延迟 | 对称树通过固定条件序列比较后查叶权表 |
| 过拟合风险 | 正则化过弱时的小叶节点 | 小样本或噪声数据上的深分支 | 深树的大型叶权表或稀有组合的噪声统计 |
| 常见起点 | 稀疏数值输入，需要调节划分正则化 | 行数多或稀疏列多，且训练预算有限 | 高基数类别多，或单行推理预算紧张 |

</div>

使用相同的数据切分和相近的调参预算。若分箱过粗，把密集取值中的阈值或偏斜分布尾部的阈值吞掉，可以检查学习到的切点，并尝试更多或间距不同的箱。若按叶生长迅速改善训练误差而验证误差停滞，应收紧叶节点和深度上限，提高最小叶样本数，并比较各折的误差差距。在每折内部拟合任何有监督的编码器，对其训练行使用有序统计或折外统计。在交叉验证前用全量数据做目标编码，会把验证标签带入特征。

检查每项特征在预测时是否可用，并监测概念漂移，即输入和目标之间的关系发生变化。沿某个特征超过所有已学阈值后，树的预测之和在该方向保持常数。即使预测值超出观测标签的范围，外推曲线仍是平的。在高风险信贷、反欺诈或临床场景中，应留出较晚的时间窗口，用后期数据检验预测概率的校准程度，监测不同群体上的误差，并为不确定或影响重大的个案设定由合格人员复核的阈值。

## 要点

- 正则化的二阶增益只需各节点的导数总量，即可比较父节点和子节点各自的最小代价。
- 直方图减少候选扫描量，父子作差可在两个子节点之间复用父节点的汇总结果。
- 按叶生长按当前增益分配划分。对称生长按深度共享测试条件，由比较结果组成叶权表的比特索引。
- 有序目标统计从类别估计中排除当前训练行的标签，有序梯度提升把同一前缀原则用到计算训练梯度所需的分数上。

## 练习

1. 左子节点只有一行，(g, h) = (−3, 1)；右子节点有三行，每行 (g, h) = (1, 1)。取 λ = 1 和 γ = 4，求最优叶权和划分增益，并判断是否应划分。
2. 一个类别此前的两个标签为 1 和 0。令 P = 0.25 和 a = 2，计算该类别下一行的有序编码。再计算没有历史匹配的类别的有序编码。
3. 按叶生长的模型为一小组训练样本长出了一条深分支。训练误差下降时，验证误差反而上升。列出两项可以尝试的生长约束，并给出一项支持你判断的观察结果。

## 参考解答思路

1. 两侧的导数和是 (−3, 1) 和 (3, 3)，叶权分别是 1.5 和 −0.75。父节点的梯度和为零，增益为 ½(9/2 + 9/4) − 4 = −0.625。保留父节点。
2. 有匹配时，编码为 (1 + 0 + 2 × 0.25)/(2 + 2) = 0.375。没有匹配时，只有先验项贡献，编码为 0.25。
3. 可降低叶节点数量上限或限制深度，也可尝试提高最小叶样本数。如果在可比较的数据切分中，训练与验证的误差差距缩小，同时验证误差下降，就支持这一判断。

## 参考文献

本节查阅的论文和文档。

- Chen 与 Guestrin（2016），[XGBoost: A Scalable Tree Boosting System](https://www.kdd.org/kdd2016/papers/files/rfp0697-chenAemb.pdf)。另见 XGBoost 文档中的[树方法](https://xgboost.readthedocs.io/en/stable/treemethod.html)、[树参数](https://xgboost.readthedocs.io/en/stable/parameter.html)和[类别数据](https://xgboost.readthedocs.io/en/stable/tutorials/categorical.html)。
- Ke 等（2017），[LightGBM: A Highly Efficient Gradient Boosting Decision Tree](https://proceedings.neurips.cc/paper_files/paper/2017/file/6449f44a102fde848669bdd9eb6b76fa-Paper.pdf)。另见 LightGBM 文档中的[算法特性](https://lightgbm.readthedocs.io/en/stable/Features.html)和[缺失值与类别数据](https://lightgbm.readthedocs.io/en/stable/Advanced-Topics.html)。
- Prokhorenkova 等（2018），[CatBoost: unbiased boosting with categorical features](https://proceedings.neurips.cc/paper_files/paper/2018/file/14491b756b3a51daac41c24863285549-Paper.pdf)。另见 CatBoost 文档中的[树生长](https://catboost.ai/docs/en/concepts/parameter-tuning#tree-growing-policy)、[类别特征](https://catboost.ai/docs/en/concepts/algorithm-main-stages_cat-to-numberic)和[缺失值](https://catboost.ai/docs/en/concepts/algorithm-missing-values-processing)。
- NIST 的[人工智能风险管理框架](https://airc.nist.gov/airmf-resources/airmf/3-sec-characteristics/)及 Collins 等（2024）的 [TRIPOD+AI 声明](https://www.bmj.com/content/385/bmj-2023-078378)，涉及风险评估、人工监督与校准。

延伸阅读。

- Friedman（2001），[Greedy Function Approximation: A Gradient Boosting Machine](https://doi.org/10.1214/aos/1013203451)。

训练过程中选出的划分也可以用来计算特征重要性，但这些分数有其解释限度。
