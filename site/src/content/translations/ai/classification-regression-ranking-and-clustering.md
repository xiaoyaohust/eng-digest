---
title: "分类、回归、排序与聚类"
description: "按所需输出选择 AI 任务：结合工单分流、处理时长估计、复核优先级与相似分组，配一份已验证的 NumPy 算例。"
socialTitle: "分类、回归、排序与聚类"
socialDescription: "同一个客服台里的四类任务：把每种输出形式与它真正需要的参考数据和评估方法一一对齐。"
lang: zh-CN
draft: false
---

一家客服团队希望用 AI 辅助处理涌入的工单：把每张工单分派到正确部门、估算所需工作量、决定主管应该优先复核哪几张工单，并从历史请求中发现反复出现的模式。这些需求共用同一批数据，却要求四种完全不同的输出：类别、数值、有序列表以及分组。

任务类型一经选定，需要收集什么参考证据、什么才算有用结果也就随之定型。一个把部门分得很准的模型，照样可能把低优先级工单排到复核队列最前面；一组看起来很紧凑的相似聚类，也可能和部门归属毫无关系。

本文承接[定义目标、输入、输出与约束](/ai/defining-goals-inputs-outputs-and-constraints/)，只需要用到基础分数运算，以及输入、参考结果与预测输出三者的区别。读完本文，你应该能够：

- 根据业务决策，把问题对应到分类、回归、排序或聚类。
- 识别每类任务所需的参考信息与评估方式。
- 动手算出一组小规模的分类、回归与排序指标对比。
- 说清楚为什么相似性分组依赖于所选特征，且不会自动变成带业务名称的类别。

## 先从所需的输出形式出发

在**监督学习**（supervised learning）中，训练样本同时提供输入和参考目标。分类（classification）针对一组预先约定的类别做判断；回归（regression）则预测一个数值量。[scikit-learn 入门指南](https://scikit-learn.org/stable/getting_started.html)说明了这两类目标，以及把样本按行排进输入矩阵的通用约定。

排序（ranking）面向特定请求或决策场景对候选对象排先后，训练信号可以是相关性评级、偏好对比或其他监督信息。聚类（clustering）则在不需要每条样本预先贴上类别标签的情况下，依据选定的特征表示和相似度规则把样本分成若干组。无论哪一类任务，单靠算法名字都不足以把任务和评估方式说清楚。

<div class="table-scroll" role="region" aria-label="四种任务类型及其在客服台中的输出形式" tabindex="0">

| 任务类型 | 客服台输出 | 参考信息 | 核心评估问题 |
| --- | --- | --- | --- |
| 分类 | 账单部或技术部 | 每张工单的正确归属部门 | 哪些类别容易混淆？各自代价多大？ |
| 回归 | 预计处理分钟数 | 既定流程下记录的实际处理时长 | 误差有多大（以分钟计）？ |
| 排序 | 供某位主管单批次复核的有序工单列表 | 该批次内的优先级判定 | 真正值得查的工单排在前面了吗？ |
| 聚类 | 相似历史工单的若干分组 | 特征表示与选定的相似度定义 | 分组是否稳定、可解释，且对目标分析有帮助？ |

</div>

## 分类：把输入归入预先定好的类别

这里的分流任务为每张工单指派恰好一个部门，类别集合在训练前已经约定完毕。像 `0 = Billing`（账单部）、`1 = Technical`（技术部）这样的数字编码只是类别编号；把这些编码拿来求平均，得不出任何有意义的部门。

分类器也可以先输出各个类别的分数，再配合决策规则选出最终类别。如果想把分数当作概率来用，还需要额外的校准证据。如果一张工单可能同时牵涉多个部门，任务规格就必须允许输出多标签，或者明确定义主责部门。遇到未覆盖的类别或字段缺失时，同样要有显式的处理规则。

当“答对多少次”正好能回答评估问题时，可以用准确率（accuracy）。但同时也要按类别和业务后果拆开看误差：把紧急技术故障分到账单部，代价可能远高于反向误判。当某一个类别占绝对多数时，一个永远只猜最常见部门的简单规则也能拿高分，因此必须在同一批留出工单上与这类基线对比。

## 回归：估计带有单位的数值

为了做人力排班，我们把处理时长定义为既定流程下客服人员实际投入的有效分钟数，它与工单在队列里的等待时间是两码事。目标定义必须交代清楚：计入哪些时间段、多位客服接力如何累计、尚未结单的工单怎么处理。

回归常用的评估指标之一是**平均绝对误差**（mean absolute error，简称 MAE）：把每条预测值与参考值之差的绝对值取平均。正如 [MAE 文档](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.mean_absolute_error.html)所述，它保留了原始目标的单位。4 分钟的误差对工作量排班有非常直观的含义，但它本身不会告诉你错过时限的频率有多高，也看不出单条预测有多不确定。

把单位从分钟换算成秒，MAE 会乘以 60，但哪条预测更接近真相并不会改变。平方误差类目标则会给大幅偏差施加更重的惩罚。指标选择应贴合实际决策，极端偏差还要单独拎出来检查。如果业务动作只需要知道“会不会超过 30 分钟”，改成二分类也是可行建模方式，但那样会丢掉阈值同一侧不同时长之间的差别。

## 排序：在同一语境下排列候选对象

在主管复核场景中，输出的基本单元是针对某一批次排好序的工单列表。打分函数给每张工单一个数值，按分数从高到低排序就得到复核次序。虽然可以直接把分类器或回归器的输出拿来排序，但最终产出的策略仍然必须作为“有序列表”来评估。

规格里要明确候选集合、优先级的业务定义、列表截断长度以及同分打破规则。不同批次的分数未必处在同一个量纲上。对分数做任意严格递增变换都不会改变名次，却会彻底改写分值本身，因此单靠排序有效，推不出分数就是准确概率。

假设主管用 0 到 3 给优先级打分，并认为 2 级和 3 级值得立即复核。**前 k 准确率**（Precision at k，记作 `Precision@k`）衡量排在前 `k` 位的候选中有多少属于值得复核的工单。它不区分 2 级和 3 级的差别，也不关心这两个级别在前 `k` 位里的相对顺序。如果需要同时考虑分级相关性与所在位置，可以采用 NDCG 等分级指标；[NDCG 文档](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.ndcg_score.html)对这类比较作了说明。不过，这两类指标本身都证明不了人工干预真的改善了客户体验。

评估排序时，应当先把各个独立列表放在各自语境下算分，再做汇总。把互不相干的队列混成一张全局大榜单，等于在奖励应用压根不会发生的跨队列比较。如果训练或评估信号来自历史点击与复核记录，还要记住旧排序本身已经影响了人们当初看到过哪些条目。

## 用同一批四张工单把账算一遍

下面这四张工单、参考目标与模型输出都是人工构造的。部门归属和有效处理时长分别对应两项监督任务，优先级评分属于同一个复核批次。预测结果和排序分数都是直接给定的数值，背后并没有训练真实模型或做性能实验。

<div class="table-scroll" role="region" aria-label="三类任务下四张合成工单的参考目标与给定输出" tabindex="0">

| 工单 | 实际部门 | 预测部门 | 实际处理分钟 | 估计处理分钟 | 优先级评级 | 排序分数 |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| A | Billing | Billing | 12 | 10 | 3 | 0.70 |
| B | Technical | Technical | 40 | 35 | 0 | 0.90 |
| C | Billing | Technical | 8 | 10 | 2 | 0.60 |
| D | Technical | Technical | 20 | 25 | 1 | 0.80 |

</div>

对于 `n` 条样本，记实际部门和预测部门分别为 `y_i` 与 `ŷ_i`，实际处理时长与估计时长分别为 `t_i` 与 `t̂_i`，每组构成一个长度为 `n` 的向量。准确率和 MAE 定义为：

```math
\mathrm{Accuracy}=\frac{1}{n}\sum_{i=1}^{n}\mathbf{1}[\hat y_i=y_i],
\qquad
\mathrm{MAE}=\frac{1}{n}\sum_{i=1}^{n}|\hat t_i-t_i|.
```

类别预测正确时示性函数贡献 1。A、B、D 三张工单分对了部门，准确率为 `3/4 = 75%`。时长绝对误差依次是 `2, 5, 2, 5`，总和为 14，因此 MAE 为 `14/4 = 3.5 分钟`。拿两个事先固定好的示意基线作对比：永远猜 Billing 的准确率为 `2/4 = 50%`；永远预测 20 分钟的 MAE 为 `(8 + 20 + 12 + 0)/4 = 10 分钟`。当然，四条微型样例说明不了泛化性能。

再记按排序分数降序排列时第 `j` 位工单的索引为 `π_j`，工单 `i` 的优先级评级为 `r_i`。按“评级不低于 2 即视为有用”的规则：

```math
\mathrm{Precision@}k=\frac{1}{k}\sum_{j=1}^{k}\mathbf{1}[r_{\pi_j}\geq 2].
```

其中 `π` 是 `n` 个候选的一个排列，评级是标量判定，且 `1 ≤ k ≤ n`。按给定分数降序排列，工单顺序是 B、D、A、C。取 `k = 2` 时，B 和 D 按规则都不属于值得复核的工单，`Precision@2` 为 `0/2 = 0%`。反观原始先进先出顺序 A、B、C、D，前两位里包含 A，`Precision@2` 是 `1/2 = 50%`。可见，部门分类准确率高、处理时长估得准，丝毫保证不了复核排序也靠谱。

## 聚类：在既定特征假设下发现分组

为了做探索性分析，我们用两个特征表示每张工单：消息长度除以固定参考长度，以及附件数除以固定参考数量。这两个无量纲尺度在本例开始前就已固定。四张工单的特征对依次是 A `(0.10, 0.20)`、B `(0.20, 0.10)`、C `(0.80, 0.90)` 和 D `(0.90, 0.80)`，组成形状为 `4 × 2` 的输入矩阵 `X`。

来看一轮带两个初始中心 `(0, 0)` 和 `(1, 1)` 的 k-means 分配步骤。中心点是同一特征空间里的坐标点。我们按平方欧氏距离把每张工单归到最近的中心。设有 `d` 个特征和 `K` 个中心：

```math
D_{ik}=\sum_{j=1}^{d}(X_{ij}-\mu_{kj})^2,
\qquad c_i=\operatorname*{arg\,min}_{1\leq k\leq K}D_{ik}.
```

`X` 的形状为 `n × d`，中心矩阵 `μ` 的形状为 `K × d`，距离矩阵 `D` 的形状为 `n × K`。标量 `c_i` 选出最近的中心，等距平局需要事先定好打破规则。A 到两个中心的平方距离分别为 `0.10² + 0.20² = 0.05` 和 `0.90² + 0.80² = 1.45`，于是归入第一个中心；B 也归入第一个中心；C 和 D 归入第二个中心。

```mermaid
flowchart LR
    Features["两个缩放后的<br/>特征"] --> Assign["分配至<br/>最近中心"]
    Assign --> First["分组 0<br/>A, B"]
    Assign --> Second["分组 1<br/>C, D"]
```

*图 1. 分组反映的是消息长度和附件数量。每个分组里都同时混有 Billing 工单和 Technical 工单；形成分组的过程中并未使用部门标签。*

接着把每个非空中心更新为组内成员各坐标的均值，得到 `(0.15, 0.15)` 和 `(0.85, 0.85)`。此时每个成员贡献的平方距离都是 `0.05² + 0.05² = 0.005`，总和为 `0.02`。反复交替执行“分配”与“更新”，就构成了基本的 k-means 过程。正如 [k-means 指南](https://scikit-learn.org/stable/modules/clustering.html#k-means)所指出的，初始化方式和特征缩放都会影响结果，而且该方法并不保证找到全局最优解。

簇编号本身只是任意标识。把 0 和 1 对调，分组关系毫发无损。人可以查看每个分组并试着起一个业务描述，但这个描述必须经过事实验证。评估时应关注分组稳定性、异常成员以及下游分析的实用性。基于距离的紧凑度分数常常偏爱紧密成团的分组，哪怕这些分组根本回答不了业务问题。[聚类概览文档](https://scikit-learn.org/stable/modules/clustering.html)详细讨论了评估方法以及结果对簇结构的依赖。

## 复现上面的计算过程

下面这段 Python 3.9+ 代码需要 NumPy 1.24 及以上版本（`pip install numpy`）。它不下载任何数据，也不需要凭证。脚本对给定的三类任务输出做了核算，并在合成特征矩阵上执行了一轮分配与更新；它既没有训练分类器、回归器或排序器，也不是完整的 k-means 实现。

```python
import numpy as np


def rank_candidates(scores, k):
    scores = np.asarray(scores, dtype=float)
    if scores.ndim != 1 or scores.size == 0 or not np.isfinite(scores).all():
        raise ValueError("Expected nonempty finite one-dimensional scores")
    if type(k) is not int or not 1 <= k <= scores.size:
        raise ValueError("k must be an integer between one and the candidate count")
    # Descending scores; equal scores retain input order.
    return np.argsort(-scores, kind="stable")[:k]


def assign_clusters(points, centers):
    points = np.asarray(points, dtype=float)
    centers = np.asarray(centers, dtype=float)
    if (points.ndim != 2 or centers.ndim != 2
            or 0 in points.shape or 0 in centers.shape
            or points.shape[1] != centers.shape[1]
            or not np.isfinite(points).all() or not np.isfinite(centers).all()):
        raise ValueError("Expected finite nonempty matrices with matching feature counts")
    # Differences: (n, K, d); distances: (n, K).
    distances = np.sum((points[:, None, :] - centers[None, :, :]) ** 2, axis=2)
    return distances.argmin(axis=1)  # First center wins an exact tie.


def main():
    ids = np.array(["A", "B", "C", "D"])
    departments = np.array(["Billing", "Technical", "Billing", "Technical"])
    predicted = np.array(["Billing", "Technical", "Technical", "Technical"])
    minutes = np.array([12, 40, 8, 20], dtype=float)
    estimates = np.array([10, 35, 10, 25], dtype=float)
    grades = np.array([3, 0, 2, 1])
    scores = np.array([0.70, 0.90, 0.60, 0.80])
    k = 2
    order = rank_candidates(scores, len(ids))
    print(f"classification accuracy: {np.mean(departments == predicted):.0%}")
    print(f"handling-time MAE: {np.mean(np.abs(minutes - estimates)):.1f} minutes")
    print("ranked tickets: " + ", ".join(ids[order]))
    print(f"precision@{k}: {np.mean(grades[order[:k]] >= 2):.0%}")
    print(f"FIFO precision@{k}: {np.mean(grades[:k] >= 2):.0%}")

    points = np.array([[0.10, 0.20], [0.20, 0.10], [0.80, 0.90], [0.90, 0.80]])
    centers = np.array([[0.0, 0.0], [1.0, 1.0]])
    groups = assign_clusters(points, centers)
    # Each center in this example has members. A full algorithm must handle empty groups.
    updated = np.vstack([points[groups == j].mean(axis=0) for j in range(len(centers))])
    squared_error = np.sum((points - updated[groups]) ** 2)
    print("cluster assignments: " + ", ".join(str(int(group)) for group in groups))
    for j, center in enumerate(updated):
        print(f"updated center {j}: ({center[0]:.2f}, {center[1]:.2f})")
    print(f"within-group squared distance: {squared_error:.2f}")


if __name__ == "__main__":
    main()
```

验证输出如下：

```text
classification accuracy: 75%
handling-time MAE: 3.5 minutes
ranked tickets: B, D, A, C
precision@2: 0%
FIFO precision@2: 50%
cluster assignments: 0, 0, 1, 1
updated center 0: (0.15, 0.15)
updated center 1: (0.85, 0.85)
within-group squared distance: 0.02
```

## 迁移到真实数据时守住任务边界

在查看留出集结果之前，就要把基线和评估规则定死。任何从数据中学出来的预处理参数都必须只在训练集上拟合；[常见陷阱指南](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)说明了评估集信息如何通过预处理发生泄漏。文中采用的是固定参考尺度，因此没有在留出工单上拟合变换。

进入部署阶段后，仍须守住预测时点的输入截止边界、目标口径、复核容量与失败回退规则，并在与目标场景相符的新日期、新队列和运行条件下做评估。如果误判会影响健康、权限或其他重大决策，必须在任务指标之外引入领域审查与验证。分类、回归、排序与聚类各自只为特定输出提供证据，分数始终要放回应用场景里去解读。

## 参考资料

- [scikit-learn: Getting Started](https://scikit-learn.org/stable/getting_started.html)：监督学习目标类型与输入矩阵形状约定。
- [scikit-learn: Mean absolute error](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.mean_absolute_error.html)：回归任务的平均绝对误差度量。
- [scikit-learn: NDCG score](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.ndcg_score.html)：分级相关性判定与排序评估。
- [scikit-learn: K-means](https://scikit-learn.org/stable/modules/clustering.html#k-means)：最近中心分配、中心更新及其局限。
- [scikit-learn: Clustering](https://scikit-learn.org/stable/modules/clustering.html)：分组评估与簇编号的任意性。
- [scikit-learn: Common pitfalls](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)：独立评估与预处理阶段的数据泄漏。

## 要点总结

- 分类负责指派类别，回归负责估计带有明确单位的数值。
- 排序在特定语境下评估候选集合的排列质量，通常重点关注排在最前面的若干位置。
- 聚类基于所选特征和相似度假设发现分组，分出的组本身需要业务解释与核验。
- 即使共用同一批记录，在一类任务上表现好，对另一类任务提供的证据也十分有限。
- 调整模型或预处理时，始终与对应的任务基线对比，并保持评估集独立。

## 练习

1. 把工单 C 的预测部门改为 Billing，估计处理时长改为 8 分钟。重新计算分类准确率和处理时长 MAE；保持排序分数不变，并说明 `Precision@2` 会如何变化。
2. 利用表中的优先级评级，构造一个能让 `Precision@2` 达到最高的排序，然后把前两位工单互换顺序。说明 `Precision@2` 能区分什么、不能区分什么，以及为什么这种用标签排出来的顺序不能充当可上线基线。
3. 将聚类示例中的两个初始中心互换位置。写出新的分组编号，并判断成员归属是否改变。再说明如果直接把原始字符数和未缩放的附件数放一起算距离，会对计算结果造成什么影响。

## 参考思路

1. 所有部门都预测正确，准确率升至 100%。时长绝对误差变为 `2, 5, 0, 5`，MAE 降为 `12/4 = 3 分钟`。排序结果仍是 B、D、A、C，`Precision@2` 保持 0%；刚才改动的输出属于另外两个独立任务。
2. 以 A、C 开头的排序选出了全部两张有用工单，`Precision@2` 为 100%；把前两位换成 C、A，结果同样是 100%。`Precision@2` 既不区分前两位内部的先后顺序，也不区分 3 级与 2 级的差异。由于这个排序直接依赖预测时点尚不可见的参考评级，它只能作评估参照，不能当成可运行的线上基线。
3. 分配结果变为 `1, 1, 0, 0`，但成员划分完全没变，依然是 A 与 B 一组、C 与 D 一组。原始字符数的数值量级远大于附件数，会直接主导平方距离的计算。应当按业务上想要的相似度含义来设定特征缩放；如果缩放尺度从数据中学习得到，就必须在对应的训练流程内完成拟合。
