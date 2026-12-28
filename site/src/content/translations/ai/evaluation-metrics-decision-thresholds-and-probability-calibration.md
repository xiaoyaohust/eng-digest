---
title: "评价指标、决策阈值与概率校准"
description: "比较回归与分类指标，从误判代价推导决策阈值，并用 NumPy 测量概率校准带来的变化。"
lang: zh-CN
socialTitle: "评价指标、决策阈值与概率校准"
socialDescription: "比较回归与分类指标，从误判代价推导决策阈值，并用 NumPy 测量概率校准带来的变化。"
socialImage:
  src: /images/ai/metrics-thresholds-calibration/social-zh.png
  alt: "评价指标、决策阈值与概率校准，配有可靠性图。"
  width: 1200
  height: 630
draft: false
---

设想一个支付系统，漏过一笔欺诈交易的代价是 900 单位，把一笔正常交易送去复核的代价是 100 单位。如果欺诈占交易的 2%，放行所有交易也能得到 98% 的准确率。两个模型甚至可能给出完全相同的交易排序，却报出不同的欺诈概率。在这组代价下，欺诈概率为 15% 的交易应复核，概率为 5% 的交易应放行。一旦预测数值决定行动，数值所代表的含义就直接关系到代价。

学完本节后，你应当能够完成以下四项任务。

- 依据预测任务和错误后果选择回归与分类指标。
- 说明正类占比如何影响 ROC 曲线与精确率–召回率曲线的解读。
- 从误判代价推导决策阈值，并在留出数据上评价该阈值。
- 诊断概率校准情况，并比较 sigmoid 校准、温度缩放和保序回归。

## 让指标对应预测任务

对于第 `i` 个样本，设回归目标为 `yᵢ`，标量预测为 `ŷᵢ`。对全部 `n` 个样本，令残差 `eᵢ = ŷᵢ − yᵢ`，并用 `ȳ` 表示评价数据中目标值的均值。以下四项常用指标描述残差的不同方面。

~~~math
\begin{gathered}
\mathrm{MSE}=\frac{1}{n}\sum_i e_i^2,\quad
\mathrm{RMSE}=\sqrt{\mathrm{MSE}},\\
\mathrm{MAE}=\frac{1}{n}\sum_i|e_i|,\\
R^2=1-\frac{\sum_i e_i^2}{\sum_i(y_i-\bar y)^2}.
\end{gathered}
~~~

平方会给大残差更重的权重。MSE 的单位是目标值单位的平方。RMSE 恢复了原单位，在同一批数据上给出的模型排序与 MSE 相同。MAE 也使用目标值的原单位，残差增至两倍时，其贡献恰好增至两倍。最小化条件期望平方误差得到条件均值，因为以该均值为中心展开后，额外损失就是偏离均值的距离的平方。采用绝对误差时，稍微移动预测值，会增加一侧样本的损失并减少另一侧样本的损失。条件中位数平衡两侧，且涵盖多个样本取值相同的情形。对大小相同的高估和低估，两种损失都给出相同惩罚。如果两者代价不同，可以考虑分位数损失等非对称损失。无量纲的 `R²` 将平方误差与始终预测 `ȳ` 的误差比较。它可以为负值，目标值恒定时公式无定义。

对二分类，得分达到或超过阈值 `τ` 时将样本判为正类。混淆矩阵统计这个操作点上的各类结果。正确告警是真阳性（TP），误报是假阳性（FP），漏报是假阴性（FN），正确放行是真阴性（TN）。

<div class="table-scroll" role="region" aria-label="从混淆矩阵计算二分类指标" tabindex="0">

| 指标 | 计算 | 含义 |
| --- | --- | --- |
| 准确率 | `(TP + TN) / n` | 全部样本中判对的比例 |
| 精确率 | `TP / (TP + FP)` | 告警中真实正类的比例 |
| 召回率或真阳性率（TPR） | `TP / (TP + FN)` | 正类中被检出的比例 |
| 假正率（FPR） | `FP / (FP + TN)` | 负类中被告警的比例 |
| 特异度 | `1 − FPR` | 负类中被放行的比例 |

</div>

分母为零时，相应指标无定义。设精确率为 `P`，召回率为 `R`。在表达式有定义时，加权调和平均数 `Fᵦ` 将两者合为一个指标。

~~~math
F_\beta=\frac{(1+\beta^2)PR}{\beta^2 P+R},\qquad \beta>0 .
~~~

当 `β = 1` 时，所得的 `F₁` 是调和平均，会惩罚精确率与召回率之间的差距。大于 1 时更重视召回率，小于 1 时更重视精确率。`Fᵦ` 不计真阴性，也不含实际误判代价项。

### 比较各个阈值下的表现

受试者工作特征曲线（ROC）描绘不同阈值下的 TPR 与 FPR。其曲线下面积 ROC-AUC 等于随机抽取一个正样本和一个负样本时，正样本得分较高的概率，加上两者同分概率的一半。精确率–召回率曲线（PR）描绘同一批阈值下的精确率与召回率。概括 PR 曲线下面积有多种约定。本节报告**平均精确率**（AP），以每个阈值处的召回率增量作为该处精确率的权重。用梯形积分计算 PR-AUC 可能得到不同数值。

设 `π = P(Y = 1)` 为正类占比。在全体样本中，真实告警占 `π × TPR`，误报占 `(1 − π) × FPR`。用真实告警比例除以两者之和，就得到该操作点的精确率。

~~~math
\mathrm{Precision}=
\frac{\pi\,\mathrm{TPR}}
     {\pi\,\mathrm{TPR}+(1-\pi)\,\mathrm{FPR}} .
~~~

当 TPR 为 0.80、FPR 为 0.05 时，1% 的正类占比对应约 14% 的精确率。负类很多时，较低的 FPR 也可能使复核队列主要由误报组成。如果只有正类占比变化，两类各自的得分分布保持固定，则 ROC 曲线不变，精确率随正类变少而下降。因此解读 PR 曲线时需要知道目标人群的正类占比。随机排序的总体 PR 基准为 `π`。

<figure>
  <img src="/images/ai/metrics-thresholds-calibration/roc-pr-zh.svg" alt="同一组得分的 ROC 曲线和精确率–召回率曲线，均画有随机排序基准。测试集正类占比为 1.855%，ROC-AUC 为 0.9185，平均精确率为 0.3678。" width="460" height="548">
  <figcaption>图 1。同一组合成测试得分的 ROC-AUC 为 0.9185，AP 为 0.3678，正类占比为 1.855%。虚线分别表示两种图中的随机排序基准。PR 曲线显示了检出更多正类时精确率的下降。</figcaption>
</figure>

### 评价概率预测

设 `yᵢ ∈ {0, 1}`，`p̂ᵢ` 为正类预测概率。**Brier 分数**是均方误差，**对数损失**是观测标签的平均负对数似然。设 `qᵢ` 为模型赋给实际观测标签的概率，以下对数均为自然对数。

~~~math
\begin{aligned}
\mathrm{Brier}&=\frac{1}{n}\sum_i(\hat p_i-y_i)^2,\\
q_i&=\hat p_i^{y_i}(1-\hat p_i)^{1-y_i},\\
\mathrm{LogLoss}&=-\frac{1}{n}\sum_i\log q_i .
\end{aligned}
~~~

展开 `log qᵢ` 得到 `yᵢ log p̂ᵢ + (1 − yᵢ) log(1 − p̂ᵢ)`。权重为零的对数项按极限约定处理。如果实际发生的事件被赋予零概率，对数损失为无穷大。两种损失都是严格适当的评分规则。若事件的真实概率为 `r`，报告 `q` 的期望 Brier 损失为 `r(1 − r) + (q − r)²`。期望对数损失等于真实伯努利分布的熵加上从真实分布到预测分布的 KL 散度。两个期望都在 `q = r` 时达到最小。

校准度衡量预测概率与观测频率是否一致。分辨力衡量预测能否区分事件发生率不同的群体。始终给出 `π` 的预测可以校准良好，其分辨力为零。在 Brier 分解中，不确定性来自全体样本的事件方差，预测偏离组内频率会增加可靠性罚项，各组频率与总体频率的差异越大，分辨力带来的减分越多。对不同群体给出更准确的风险，两种概率损失都可能下降。可将这两个指标与正类占比基准比较，并用可靠性图找出偏差所在。

<div class="table-scroll" role="region" aria-label="各评价对象的适用指标" tabindex="0">

| 评价对象 | 适用指标 | 检查内容 |
| --- | --- | --- |
| 连续值预测 | MAE、RMSE、`R²` | 单位、大误差与基准方差 |
| 固定告警策略 | 精确率、召回率、FPR、期望代价 | 所选阈值下的各类错误数量 |
| 复核队列排序 | ROC-AUC 与 AP | 目标人群正类占比，以及可接受精确率下的召回率 |
| 个体风险预测 | Brier 分数与对数损失 | 各风险区间的校准情况及分辨力 |

</div>

## 根据误判代价选择行动

先估计输入 `x` 对应的后验概率 `p(x) = P(Y = 1 | X = x)`，再根据行动后果做决定。假设正确决策的代价为零，且假阳性代价 `c_FP > 0` 和假阴性代价 `c_FN > 0` 对所有样本相同。只有正常交易在复核时产生代价 `c_FP`，只有欺诈交易在放行时产生代价 `c_FN`。复核的条件期望代价不高于放行时，就选择复核。

~~~math
\begin{aligned}
(1-p)c_{\mathrm{FP}}&\le p c_{\mathrm{FN}},\\
c_{\mathrm{FP}}&\le p(c_{\mathrm{FP}}+c_{\mathrm{FN}}),\\
p&\ge\tau^*=\frac{c_{\mathrm{FP}}}{c_{\mathrm{FP}}+c_{\mathrm{FN}}}.
\end{aligned}
~~~

在 `τ*` 处两种行动代价相同，这就是上述假设下的贝叶斯最优阈值。特别地，两种误判代价相等时，最优阈值为 0.50。支付案例得到 `100 / (100 + 900) = 0.10`。取同样四笔假想交易，视各自的欺诈概率为已知，每行计入所选行动的期望损失。

<div class="table-scroll" role="region" aria-label="四笔交易的条件期望代价" tabindex="0">

| 欺诈概率 | 复核损失 | 放行损失 | 阈值 0.50 的损失 | 阈值 0.10 的损失 |
| --- | ---: | ---: | ---: | ---: |
| 0.04 | 96 | 36 | 36 | 36 |
| 0.12 | 88 | 108 | 108 | 88 |
| 0.30 | 70 | 270 | 270 | 70 |
| 0.60 | 40 | 540 | 40 | 40 |
| **合计** | | | **454** | **234** |

</div>

<figure>
  <img src="/images/ai/metrics-thresholds-calibration/threshold-cost-zh.svg" alt="不同阈值下，原始预测、Platt 校准和保序回归的测试集期望代价。在 0.10 处，三者分别为 233,118、222,370 和 226,282。原始预测在 0.50 处的代价为 235,703。" width="460" height="513">
  <figcaption>图 2。模拟器提供真实后验概率，用于在固定的测试输入上评价各项策略。下图放大显示两个预设阈值 0.10 与 0.50 附近的代价差异。从测试曲线中选择阈值会使评价产生偏差。</figcaption>
</figure>

如果代价变化，而拟合出的概率仍适用于部署人群，重新计算 `τ*` 即可，无需重训模型。如果代价随交易变化，可以用该笔交易的代价做相同的比较。复核能力也可能限制可复核的交易数。根据带标签数据选阈值时，使用独立于模型训练的验证样本。固定所选阈值后，再在测试数据上评价。在测试集上搜索并报告代价最低的阈值，会让样本中的偶然波动获得不应有的优势。

## 让得分可以解释为概率

对预测分布中出现的取值 `q`，如果预测 `p̂(X)` 给出 `q` 时的条件事件发生率等于 `q`，则该预测达到完美校准。

~~~math
P(Y=1\mid\hat p(X)=q)=q.
~~~

严格递增变换保持得分的次序及并列关系，因此 ROC-AUC 与 AP 均保持不变。概率值以及跨过固定数值阈值的样本却可能变化。[支持向量机](/zh/ai/support-vector-machines-and-kernel-methods/)给出带符号的间隔得分，尺度取决于模型拟合。朴素贝叶斯的独立性假设不成立时，相关证据可能被重复计算，将概率推向 0 和 1。大型神经模型在某些训练条件下也可能过度自信。

**可靠性图**先把预测概率分箱。每个非空箱 `Bₘ` 的平均预测概率 `conf(Bₘ)` 放在横轴，观测到的正类比例 `acc(Bₘ)` 放在纵轴。这里的 `acc` 表示事件发生率。对角线表示两者一致。**期望校准误差**（ECE）用分箱计数作为权重，估计 `n` 个样本在 `M` 个箱中的平均绝对差距。

~~~math
\begin{aligned}
d_m&=\left|\mathrm{acc}(B_m)-\mathrm{conf}(B_m)\right|,\\
\mathrm{ECE}&=\sum_{m=1}^M\frac{|B_m|}{n}d_m.
\end{aligned}
~~~

空箱的贡献为零。过宽的箱可能掩盖互相抵消的误差，过窄的箱可能使估计受抽样波动影响。比较 ECE 时应采用相同的分箱规则，并检查各箱样本量，尤其是决策阈值附近的箱。

### 手算八条预测

在这个示例中，用 `g(p) = p² / [p² + (1 − p)²]` 将概率推向两端。该变换将对数几率乘以二，并保留排序。将预测分到 `[0, 0.5)` 与 `[0.5, 1]` 两个箱。

<div class="table-scroll" role="region" aria-label="观测标签和变换前后的预测概率" tabindex="0">

| 样本 | 标签 | 原始概率 | 变换后 |
| --- | ---: | ---: | ---: |
| A | 0 | 0.25 | 0.10 |
| B | 0 | 0.25 | 0.10 |
| C | 0 | 0.25 | 0.10 |
| D | 1 | 0.25 | 0.10 |
| E | 0 | 0.75 | 0.90 |
| F | 1 | 0.75 | 0.90 |
| G | 1 | 0.75 | 0.90 |
| H | 1 | 0.75 | 0.90 |

</div>

变换前后，两箱的观测频率都是 0.25 与 0.75。原始箱均值与这些频率一致，所以 ECE 为 0。变换后，各箱均值偏离频率 0.15，ECE 为 `(4/8) × 0.15 + (4/8) × 0.15 = 0.15`。每个箱中有三条预测的误差较小，一条较大。Brier 分数从 `[3 × 0.25² + 0.75²] / 4 = 0.1875` 增至 `[3 × 0.10² + 0.90²] / 4 = 0.2100`。16 对正负样本中，变换前后均有九对顺序正确、六对同分。ROC-AUC 仍为 `(9 + 6/2) / 16 = 0.75`。

### 用留出集的预测拟合校准映射

先冻结基础模型，再在独立校准集上拟合映射。若用训练样本的预测来拟合映射，映射可能学到模型在训练集上的置信度模式，而该模式在新样本上可能不同。

Platt 校准通过最小化对数损失，对二分类得分 `s` 拟合 `p̂_cal = σ(as + b)`。sigmoid 函数 `σ(u) = 1 / (1 + e⁻ᵘ)` 的位置和斜率可以调整，`a > 0` 时保持排序。温度缩放将 `K` 个 logits（`z ∈ ℝᴷ`）各除以同一个正标量 `T`，再计算 `softmax(z / T)`。用验证集的对数损失拟合 `T`。当 `T > 1` 时，概率向均匀分布靠近。同一样本内各 logits 的次序和最大值所在类别保持不变。在多分类问题中，同一类别在不同样本间的预测概率排序可能变化。

保序回归通过最小化预测值与校准标签之间的平方误差，拟合一个单调不减的阶梯函数。**相邻违例合并算法**（PAVA）从按得分排列的若干组开始。每当相邻两组的均值出现下降，就合并它们，重算加权均值，然后重新与前一组比较。平坦的区段可能产生同分预测，改变 ROC-AUC 或 AP。校准集较小时，大幅跳跃或极端估计可能只依据少量样本。

<div class="table-scroll" role="region" aria-label="校准方法对照" tabindex="0">

| 方法 | 形状与参数量 | 数据与拟合的权衡 | 多分类支持 |
| --- | --- | --- | --- |
| Platt 校准 | Sigmoid，两个参数 | 可以用较少样本修正 S 型失真 | 默认用于二分类，可扩展到一对其余 |
| 温度缩放 | 共享的 logit 缩放系数，一个参数 | 拟合方差较小，作用限于调整 logit 尺度 | 直接支持 |
| 保序回归 | 单调阶梯，数量由数据决定 | 形状灵活，数据稀少时过拟合风险较大 | 默认用于二分类，可扩展到一对其余 |

</div>

## 用合成数据检验预测

这个示例实验依赖 Python 与 NumPy，无需外部数据。每个样本生成一个标量特征。两类各自服从方差为 1 的正态分布，均值分别为 0 和 2，正类先验为 0.02。特征和标签数组的形状均为 `(60000,)`。每个数据子集包含 20,000 个样本。逻辑回归的牛顿更新求解一个关于斜率和截距的二元系统。在训练集拟合后，刻意用仿射变换扭曲 logits，得到未校准的基线。

在校准集上拟合两种映射，还可以从预先设定的阈值网格中选出使 Platt 策略实际代价最小的阈值。如果要比较大量候选方法或策略，应采用单独的验证集或交叉验证。测试标签仅用于计算指标。脚本还借助已知的模拟器，用贝叶斯公式计算测试输入的真实后验概率。其对数几率等于先验对数几率加上两个高斯对数密度之差。按这个后验概率计算并加总条件损失，就得到这些固定测试输入上的期望代价。实际代价依据抽样得到的标签，数值可能不同。

~~~python
import numpy as np


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -500, 500)))


def fit_logistic(x, y):
    slope, intercept = 0.0, 0.0
    for _ in range(15):
        p = sigmoid(slope * x + intercept)
        residual, curvature = p - y, p * (1 - p)
        cross = np.sum(curvature * x)
        gradient = [np.sum(residual * x), residual.sum()]
        hessian = [[np.sum(curvature * x**2), cross], [cross, curvature.sum()]]
        step = np.linalg.solve(hessian, gradient)
        slope -= step[0]
        intercept -= step[1]
    return slope, intercept


def fit_isotonic(scores, y):
    # 将相同得分合并为一个区块，权重为样本数之和。
    values, groups, counts = np.unique(scores, return_inverse=True, return_counts=True)
    totals = np.bincount(groups, weights=y)
    blocks = []
    for score, count, total in zip(values, counts, totals):
        blocks.append((score, count, total))
        while len(blocks) >= 2:
            left, right = blocks[-2:]
            if left[2] / left[1] <= right[2] / right[1]:
                break
            blocks[-2:] = [(left[0], left[1] + right[1], left[2] + right[2])]
    starts, counts, totals = np.asarray(blocks).T

    def predict(scores):
        index = np.searchsorted(starts, scores, side="right") - 1
        return (totals / counts)[np.maximum(index, 0)]

    return predict


def ranking(p, y):
    # 处理完每一组同分样本后，再计算该阈值下的指标。
    order = np.argsort(-p)
    sorted_p = p[order]
    ends = np.r_[np.flatnonzero(sorted_p[1:] != sorted_p[:-1]), len(p) - 1]
    tp = np.cumsum(y[order])[ends]
    recall = np.r_[0, tp / y.sum()]
    fpr = np.r_[0, (ends + 1 - tp) / (len(y) - y.sum())]
    precision = tp / (ends + 1)
    auc = np.sum(np.diff(fpr) * (recall[:-1] + recall[1:]) / 2)
    ap = np.sum(np.diff(recall) * precision)
    return auc, ap, fpr, recall, precision


def reliability(p, y):
    bins = np.minimum((10 * p).astype(int), 9)
    counts = np.bincount(bins, minlength=10)
    used = counts > 0
    conf = np.bincount(bins, weights=p, minlength=10)[used] / counts[used]
    freq = np.bincount(bins, weights=y, minlength=10)[used] / counts[used]
    ece = np.sum(counts[used] * np.abs(conf - freq)) / len(y)
    return ece, conf, freq


def metrics(p, y):
    auc, ap, *_ = ranking(p, y)
    safe = np.clip(p, 1e-6, 1 - 1e-6)
    log_loss = -np.mean(y * np.log(safe) + (1 - y) * np.log1p(-safe))
    return auc, ap, np.mean((p - y) ** 2), log_loss, reliability(p, y)[0]


def total_cost(p, truth, threshold):
    # 用标签计算实际代价，用真实概率计算条件期望代价。
    return np.where(p >= threshold, 100 * (1 - truth), 900 * truth).sum()


rng = np.random.default_rng(42)
prior, separation = 0.02, 2.0
y = (rng.random(60_000) < prior).astype(int)
x = rng.normal(size=y.size) + separation * y
train, calibration, test = np.split(rng.permutation(y.size), 3)

slope, intercept = fit_logistic(x[train], y[train])
# 刻意放大学到的 logits 并平移，模拟失真的得分。
score = 1.8 * (slope * x + intercept) + 2.7
a, b = fit_logistic(score[calibration], y[calibration])
isotonic = fit_isotonic(score[calibration], y[calibration])
test_p = {
    "Raw": sigmoid(score[test]),
    "Platt": sigmoid(a * score[test] + b),
    "Isotonic": isotonic(score[test]),
}

# 在计算任何测试指标前，固定从验证数据中选出的阈值。
grid = np.arange(1, 51) / 100
cal_p = sigmoid(a * score[calibration] + b)
tuned = grid[np.argmin([total_cost(cal_p, y[calibration], t) for t in grid])]
bayes = 100 / (100 + 900)
# 在模拟器中，给定 Y 的 X 方差为 1，均值为 0 或 separation。
truth = sigmoid(np.log(prior / (1 - prior)) + separation * x[test] - separation**2 / 2)
policies = [("Raw", 0.50), ("Raw", bayes), ("Platt", bayes), ("Isotonic", bayes), ("Platt", tuned)]

print(f"Test prevalence: {y[test].mean():.5f}")
print("Model      ROC-AUC      AP    Brier  Log loss     ECE")
for name, p in test_p.items():
    print(f"{name:8s}", " ".join(f"{value:8.4f}" for value in metrics(p, y[test])))
print("Policy    Threshold   Realized   Expected")
for name, threshold in policies:
    p = test_p[name]
    realized = total_cost(p, y[test], threshold)
    expected = total_cost(p, truth, threshold)
    print(f"{name:8s} {threshold:9.2f} {realized:10.0f} {expected:10.0f}")
~~~

以下是本机运行的输出。为使报告的对数损失估计值有限，将该指标使用的概率裁剪到 `10⁻⁶` 至 `1 − 10⁻⁶` 的区间内。ECE 使用十个等宽箱。

~~~text
Test prevalence: 0.01855
Model      ROC-AUC      AP    Brier  Log loss     ECE
Raw        0.9185   0.3678   0.0209   0.0818   0.0201
Platt      0.9185   0.3678   0.0143   0.0597   0.0033
Isotonic   0.9179   0.3349   0.0144   0.0600   0.0031
Policy    Threshold   Realized   Expected
Raw           0.50     213500     235703
Raw           0.10     234900     233118
Platt         0.10     212600     222370
Isotonic      0.10     224200     226282
Platt         0.08     223500     225649
~~~

<figure>
  <img src="/images/ai/metrics-thresholds-calibration/reliability-zh.svg" alt="可靠性图中，原始曲线位于对角线下方，两条校准后的曲线更接近对角线。Brier 分数分别为 0.0209、0.0143 和 0.0144，ECE 分别为 0.0201、0.0033 和 0.0031。" width="460" height="385">
  <figcaption>图 3。每个点对应测试集的一个非空箱。虚线对角线表示完全一致。两种拟合后的映射都降低了 Brier 分数和 ECE，一些高概率箱仍有较大偏差。</figcaption>
</figure>

本次运行中，Platt 校准保留了两项排序指标，并改善了概率指标。保序回归的 ROC-AUC 几乎相同，而阶梯带来的同分预测使 AP 从 0.3678 降至 0.3349。Platt 校准后采用 0.10 阈值的期望损失低于图中两项原始策略。验证集选出的 0.08 在该测试集上的表现逊于 0.10。换一批校准样本可能会选中不同的经验阈值，换一批测试样本也可能改变实际代价。

## 部署后验证决策策略

评价应与部署时的正类占比和标签获取条件相符。跟踪告警量、错误率，以及操作阈值附近的可靠性。欺诈占比或特征与结果之间的关系发生变化时，原有校准可能失效。用最近获知标签的样本群与早期样本群比较，并检查标签延迟或仅能观察到部分标签如何影响比较。在医疗筛查、信贷和安全审查中，应按相关群体核查校准度、错误率和代价，报告小样本群体的不确定性，并对阈值变化与后果重大的个案实行人工复核。

## 参考文献

**已查阅**

- Saito 和 Rehmsmeier（2015），[The Precision-Recall Plot Is More Informative than the ROC Plot When Evaluating Binary Classifiers on Imbalanced Datasets](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0118432)。
- Murphy（1973），[A New Vector Partition of the Probability Score](https://journals.ametsoc.org/doi/abs/10.1175/1520-0450%281973%29012%3C0595%3AANVPOT%3E2.0.CO%3B2)。
- Niculescu-Mizil 和 Caruana（2005），[Predicting Good Probabilities With Supervised Learning](https://icml.cc/Conferences/2005/proceedings/papers/079_GoodProbabilities_NiculescuMizilCaruana.pdf)。
- Guo、Pleiss、Sun 和 Weinberger（2017），[On Calibration of Modern Neural Networks](https://proceedings.mlr.press/v70/guo17a.html)。

**延伸阅读**

- Brier（1950），[Verification of Forecasts Expressed in Terms of Probability](https://journals.ametsoc.org/view/journals/mwre/78/1/1520-0493_1950_078_0001_vofeit_2_0_co_2.xml)。
- Platt（1999），[Probabilistic Outputs for Support Vector Machines and Comparisons to Regularized Likelihood Methods](https://home.cs.colorado.edu/~mozer/Teaching/syllabi/6622/papers/Platt1999.pdf)。

## 要点

- MAE 和 RMSE 对残差施加不同的惩罚。依据预测任务中需重视的误差选择指标。
- ROC-AUC 概括排序表现，AP 描述给定正类占比下召回率逐步增加时的精确率。
- 后验概率已校准、误判代价固定时，两种代价的比例决定决策阈值。
- 用留出集的预测拟合校准映射，并检查概率评分与可靠性曲线。

## 练习

1. 一次误报代价为 30，一次漏报代价为 270，正确决策的代价为零。推导阈值，并计算风险分别为 0.05 和 0.20 的两个样本在该阈值与 0.50 下的期望总损失。
2. 一位同事在基础模型的训练集预测上拟合保序回归，又用测试标签选择阈值。指出两处偏差来源，并说明怎样分配数据才能获得有效的最终评价。
3. 某个严格递增的映射把原来的八条预测变为 0.40 与 0.60。用相同的两个箱计算 ECE，并说明 ROC-AUC 与 Brier 分数的变化。

### 参考解答思路

1. 阈值为 `30 / (30 + 270) = 0.10`。放行第一个样本并复核第二个，代价为 `13.5 + 24 = 37.5`。采用 0.50 时两者都放行，代价为 `13.5 + 54 = 67.5`。
2. 在训练集预测上拟合映射，会让映射学习模型已经见过的样本的置信度模式。用测试标签挑阈值，会把报告的测试代价变成经筛选得到的最小值。用训练集拟合模型，在留出的校准或验证数据上拟合映射并选择阈值，最后在未经使用的测试数据上报告已固定的策略表现。
3. 两箱均偏离观测频率 0.15，所以 ECE 为 0.15。正负样本对的次序与并列关系都不变，ROC-AUC 仍为 0.75。Brier 分数升至 `[3 × 0.40² + 0.60²] / 4 = 0.21`。

下一节**决策树如何划分数据**将从线性与核模型的打分转向沿特征轴划分输入空间来学习如何预测。
