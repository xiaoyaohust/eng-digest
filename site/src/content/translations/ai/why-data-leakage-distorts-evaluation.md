---
title: "为什么数据泄漏会扭曲评估"
description: "追踪重复事故、未来信息、预处理统计与测试集反馈如何穿透评估边界，并复现一个极具误导性的满分结果。"
socialTitle: "为什么数据泄漏会扭曲评估"
socialDescription: "满分成绩可能只是因为模型早就见过答案。学会审计特征时点、切分方式、预处理与测试集反馈。"
lang: zh-CN
draft: false
---

一个团队要预测新上报的软件事故是否会演变为严重故障。他们的数据集里，每起事故都存有多条不同时刻的快照记录。团队按行把数据分进训练集和测试集，跑出了 100% 准确率，随即准备上线。可仔细一看，测试集里的每一起事故在训练集里都躺着另一条带标签的快照。这场实验奖励的是“认出已经结案的老事故”，而线上真正要做的是“判断刚冒头的新事故”。

**数据泄漏**（data leakage）指信息穿过了目标预测或评估协议本该守住的边界。一份表面上完全独立的测试文件，依然可能借由共享事故、衍生特征或开发决策悄悄携带熟悉答案。这样算出的分数，刻画的是一个比宣称场景容易得多的信息环境。

本文承接[训练集、验证集与测试集](/ai/training-validation-and-test-sets/)，需要熟悉输入、标签以及这三种数据角色。读完本文，你应该能够：

- 判定在预测发生的那个决策时点，究竟哪些信息真正可用。
- 识别通过关联记录与学习型数据变换潜入的数据泄漏。
- 复现一个具有误导性的满分实验，并说清它为什么撑不起原定宣称。
- 在不把已偷看过的测试证据重新当成“未拆封”的前提下，修复整套评估流程。

## 划清信息边界

特征（feature）是用来做预测的输入，标签（label）是用来学习或评估的结果真相。在历史样本里，合法的标签往往是在该样本预测时点之后才产生的。用已经结案的历史结果来训练模型完全正常；但把同一条样本事后才出现的结果塞回它早先的预测输入里，就是典型的数据泄漏。

设想一起在 10:00 上报的事故：当时的初始报错次数在 10:00 已经可读；而最终根因与最终升级状态，是事故解决之后才录进去的。把这些事后字段抄进离线输入表，等于塞给模型一套线上系统在 10:00 根本拿不到的证据。哪怕把泄漏字段改个不起眼的名字，也改变不了它的来源。

注意把数据泄漏与另外两种问题区分开：普通**过拟合**（overfitting）是指模型死记硬背了合法训练数据中的噪声细节；**分布偏移**（distribution shift）是指未来样本与历史样本的分布发生了变化。三者都会导致线上表现令人失望，而且常常同时出现；光看线上分数下跌，分不出背后到底是哪一种。本文讨论的数据泄漏属于实验证据失真问题，与安全领域“机密数据外泄”是两回事。

## 审计每个值究竟何时可用

附在一条观测记录上的时间戳，可能只代表事件何时发生，并不代表系统何时读得到它。假设一条错误发生在 09:58，但直到 10:04 才写入数仓。复原 10:00 的历史预测输入时，即便事件时间戳早于 10:00，这条记录依然必须剔除。

对于一条观测到的历史测量值，应同时满足两条可用条件：

```math
t_{\mathrm{event}}\leq t_{\mathrm{prediction}},
\qquad
t_{\mathrm{available}}\leq t_{\mathrm{prediction}}.
```

这些都是统一时钟下的标量时间。第一条排除发生在预测之后的未来事件，第二条排除迟到入库和事后修订的记录。两条都满足也不代表该特征就自动合适；而像日历日期这种事前已知的字段，则遵循与观测测量不同的可用性规则。

构造聚合特征时必须守住同一条边界：比如“过去七天故障次数”，统计区间必须截止在预测时点，且只计入当时已可用的记录。训练标签也必须在历史拟合时点之前就已经成熟。单纯按行做时间顺序切分，两条约束一个也兜不住。

[Feast 历史特征检索文档](https://docs.feast.dev/getting-started/concepts/point-in-time-joins)展示了这一区别：按事件时间关联（point-in-time join）与按记录创建时间过滤是两道独立控制。而可用性过滤本身又依赖于字段里记录的时间戳确实反映真实可用时刻，且底层数据源支持这套语义。信任任何自动关联作业之前，务必先核查时间戳的真实含义。

## 评估新案例之前，先把关联记录彻底隔开

两条数据行不必长得一模一样，照样可能泄露出同一个答案。同一位患者的多次影像扫描、同一次构建的反复重试、同一起事故的连续快照，往往共享足以识别身份的特征。当你的评估目标指向“从未见过的新案例”时，必须把所有关联记录打包留在同一个数据分区。[scikit-learn 分组评估指南](https://scikit-learn.org/stable/modules/cross_validation.html#cross-validation-iterators-for-grouped-data)说明了分组隔离如何改变泛化问题本身。

分组粒度服从你的业务宣称。如果是预测老客户接下来的行为，合法地利用这些客户早先的历史信息没问题，但这种重合证明不了系统在新客户身上的表现。同样，光删掉字面上的事故编号，日志里独特的堆栈指纹照样可能把同一起事故认出来。

### 四起熟面孔事故造出的满分

来看下面这份刻意构造的合成数据集。每起事故有两条互不相同的快照记录、一个固定的二分类严重度标签，以及一个没有任何跨事故预测意义的编号。标签 `1` 表示严重，`0` 表示非严重。假设全部历史事故在本次拟合之前均已结案，而我们真正想要论证的是“面对一起全新的、刚上报的事故时模型有多准”。

<div class="table-scroll" role="region" aria-label="合成事故快照及其分区归属" tabindex="0">

| 事故 | 快照记录行 | 标签 | 按行切分（训练 / 评估） | 按组切分（训练 / 评估） |
| --- | --- | ---: | --- | --- |
| A | A1, A2 | 0 | A1 / A2 | A1, A2 / 无 |
| B | B1, B2 | 1 | B1 / B2 | B1, B2 / 无 |
| C | C1, C2 | 0 | C1 / C2 | 无 / C1, C2 |
| D | D1, D2 | 1 | D1 / D2 | 无 / D1, D2 |

</div>

两种切分方案都包含 4 条训练行和 4 条评估行。定义一条固定的预测规则：记住训练集中每起事故的多数类标签；遇到训练集里没见过的编号，则预测整个训练集的多数类标签；出现平局一律判 0。这条规则专门用来孤立“死记硬背”效应，并不是拿来上线的事故分类器。

在按行切分下，训练集把 A、B、C、D 的标签全看了一遍。评估集再次遇到这四起熟面孔事故，预测输出 `[0, 1, 0, 1]`，全部命中。虽然数据行本身完全不重叠，事故层面的证据却重合了百分之百。

在按组切分下，训练集只包含 A 和 B，正负标签各半，因此默认预测为 0。评估集是全新的 C 和 D，预测输出 `[0, 0, 0, 0]`，对照真相 `[0, 0, 1, 1]`，只答对一半。一个永远输出训练集多数类的常量基线，在两种切分里也同样是 4 题答对 2 题。

准确率定义为预测正确的比例：

```math
\operatorname{accuracy}
=\frac{1}{m}\sum_{i=1}^{m}\mathbf{1}[\widehat y_i=y_i].
```

其中 `m` 是非零评估行数，`y_i` 及其预测均为标量二值标签，相等时示性函数计 1，否则计 0。按行切分结果为 `4/4 = 100%`，按组切分结果为 `2/4 = 50%`；标签与预测均为长度为 4 的向量。

这一落差拆穿了站不住脚的新事故宣称，但它既不代表真实模型上线后一定腰斩，也不证明未来准确率正好是 50%。按组留出的评估集里其实只有两起独立事故，重复快照并不能把两起事故变成四起独立样本。

## 复现这组对比实验

下面这段 Python 3.9+ 代码需要 NumPy（`python -m pip install numpy`），不依赖外部数据。编号和标签均为长度 8 的一维数组。预测器只接收选定训练行的标签，评估标签只在最后计分时出现。因此，无效切分那一组恰恰证明：拟合代码写得再规范，也救不了错误的切分方式。

```python
import numpy as np


def fit_lookup(train_ids, train_labels):
    ids = np.asarray(train_ids)
    labels = np.asarray(train_labels)
    if (ids.ndim != 1 or labels.shape != ids.shape or ids.size == 0
            or ids.dtype.kind not in "US"
            or not np.isin(labels, [0, 1]).all()):
        raise ValueError("Expected matching nonempty string IDs and binary labels")

    # A strict majority selects one; every tie selects zero.
    default = int(np.count_nonzero(labels == 1) > labels.size / 2)
    lookup = {}
    for incident in np.unique(ids):
        values = labels[ids == incident]
        lookup[str(incident)] = int(np.count_nonzero(values == 1) > values.size / 2)
    return lookup, default


def predict(model, query_ids):
    ids = np.asarray(query_ids)
    if ids.ndim != 1 or ids.dtype.kind not in "US":
        raise ValueError("Expected a one-dimensional vector of string IDs")
    lookup, default = model
    return np.array([lookup.get(str(incident), default) for incident in ids], dtype=int)


def main():
    ids = np.array(["A", "A", "B", "B", "C", "C", "D", "D"])
    labels = np.array([0, 0, 1, 1, 0, 0, 1, 1])
    protocols = [
        ("Row split", np.array([0, 2, 4, 6]), np.array([1, 3, 5, 7])),
        ("Group split", np.array([0, 1, 2, 3]), np.array([4, 5, 6, 7])),
    ]
    for name, train, held_out in protocols:
        # Disjoint row indices alone do not guarantee independent cases.
        assert np.intersect1d(train, held_out).size == 0
        model = fit_lookup(ids[train], labels[train])
        predictions = predict(model, ids[held_out])
        accuracy = np.mean(predictions == labels[held_out])
        baseline = np.mean(model[1] == labels[held_out])
        overlap = sorted(set(ids[train].tolist()) & set(ids[held_out].tolist()))
        print(f"{name}: shared incidents={overlap}")
        print(f"predictions={predictions.tolist()}, "
              f"accuracy={accuracy:.0%}, baseline={baseline:.0%}")


if __name__ == "__main__":
    main()
```

实际运行验证的输出如下：

```text
Row split: shared incidents=['A', 'B', 'C', 'D']
predictions=[0, 1, 0, 1], accuracy=100%, baseline=50%
Group split: shared incidents=[]
predictions=[0, 0, 0, 0], accuracy=50%, baseline=50%
```

这两套对比规程事先固定，没有做候选模型挑选，因此不需要单独的验证阶段。真实建模里的选型依然必须先走开发验证，再进入独立终测，并采用足够大、按恰当粒度分组的样本来衡量不确定性与稀有故障。

## 把预处理关在每一折拟合边界之内

早在数据喂进模型之前，泄漏就可能已经发生。缺失值填补、特征选择和归一化统计量估计，全都是在从数据里学参数。举个例子：训练数值 `[2, 4]` 的均值是 3；如果把留出集里的数值 `100` 一起算进来，均值瞬间变成 `106/3`（约 `35.33`）。此后训练集里任何用这个均值填补的缺失项，就已经悄悄带上了留出总体的信息。

均值发生漂移本身就足以证明留出集影响了训练；它对具体某个分数的影响可能是抬高、拉低或微乎其微。凡是依赖数据拟合的变换，都只能在训练集上拟合，然后把拟合好的状态原样套用到验证集和测试集。像把秒换算成分钟这种固定公式不估计统计量，则不存在这个问题。[scikit-learn 常见陷阱指南](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)演示了为什么特征选择和其他拟合型变换必须留在训练边界之内。

流水线（pipeline）把预处理和估计器打包在一起，让交叉验证的每一折各自拟合自己的变换。但它既删不掉未来字段，也不会自动选出正确的分组方式。凡是用到标签的变换更要格外小心：把类别替换成该类别的目标均值时，很容易让某一行自己的答案混进自己的训练特征里。[scikit-learn 的 TargetEncoder](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.TargetEncoder.html) 在训练变换阶段通过交叉拟合（cross-fitting）来缓解这个问题，即用另一个训练子集来构造当前行的编码；即便如此，交叉拟合仍必须遵守任务所需的分组与时间限制。

```mermaid
flowchart LR
    Split["分组与<br/>时间边界"] --> Fit["拟合变换<br/>与模型"]
    Fit --> Freeze["冻结选定的<br/>完整流程"]
    Freeze --> Assess["评估合法的<br/>留出输入"]
```

*图 1. 冻结之前可以通过验证集指导选型。每一个需要从数据拟合的步骤都必须遵守同一条边界，包括藏在特征准备阶段的步骤。*

## 把测试反馈当成开发信息来记账

哪怕每一条数据行的切分边界都守得滴水不漏，只要团队看完测试分数后又回头反复增删特征，测试集答案就通过人工决策渗进了最终流程。[Google 数据集划分指南](https://developers.google.com/machine-learning/crash-course/overfitting/dividing-datasets)提醒，反复查阅会消耗掉评估集的独立性。固定随机种子只能复现操作顺序，恢复不了测试集的独立地位。

一旦查出数据泄漏，应当保留受影响的原始记录，并注明原先的宣称不成立；接着按可用时点重建特征、修正切分边界，重跑整套开发流程。只要先前的测试结果已经影响了设计改动，那批看过答案的测试案例就不能再为修改后的流程充当全新的最终证据。改对一行预处理代码，抹不掉已经发生过的决策历史。

## 接受分数之前，审计整条链路

<div class="table-scroll" role="region" aria-label="数据泄漏审计检查项及其局限" tabindex="0">

| 检查项 | 需要核查的证据 | 依然存在的局限 |
| --- | --- | --- |
| 特征可用时点 | 事件时间、入库时间、修订时间与预测时间 | 入库时间戳本身若不准确，仍可能藏住未来信息 |
| 案例隔离度 | 事故编号、重复记录与关联分组 | 不同编号背后仍可能指向同一起底层事故 |
| 拟合型变换 | 每一折拟合步骤实际读入的样本范围 | 流水线无法修正本身就包含未来信息的特征定义 |
| 决策历史 | 实验日志、查阅过的指标与选定配置 | 给看过的测试集改个新名字，不会让它重新变独立 |

</div>

遇到高得反常的分数时，先拿它和简单基线比一比，逐个排查预测力异常突出的字段，并检验成绩是否依赖案例重合。打乱标签（label shuffling）能抓出部分受污染链路，但打乱后掉回随机水平并不等于给整场实验发了合格证。要顺着具体依赖关系逐项诊断，别指望靠单一检测手段包打天下。

务必保存切分清单、数据版本、特征血缘和拟合日志。加上分组与时间限制后，可用数据往往会变少、估计不确定性也会变宽；照实汇报这份代价，绝不要为了把分数做大而退回到无效切分。在高风险场景下，数据泄漏审计还要与领域评审、细分群体评估和人工监督配套使用。即便是一份严守独立性的高分，证明的也只是既定数据条件下的那一项观测表现。

## 参考资料

- [scikit-learn: Common pitfalls and data leakage](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)：拟合型预处理、特征选择与流水线边界。
- [scikit-learn: Cross-validation with grouped data](https://scikit-learn.org/stable/modules/cross_validation.html#cross-validation-iterators-for-grouped-data)：相关观测数据的分组切分与未见分组评估。
- [Feast: Point-in-time joins](https://docs.feast.dev/getting-started/concepts/point-in-time-joins)：按事件时间回溯特征与独立的可用时间过滤条件。
- [scikit-learn: TargetEncoder](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.TargetEncoder.html)：面向标签编码类别特征的交叉拟合机制。
- [Google: Dividing the original dataset](https://developers.google.com/machine-learning/crash-course/overfitting/dividing-datasets)：独立的数据集职责以及反复查阅测试集的影响。

## 要点总结

- 在构造输入和切分数据之前，先明确预测时点与想要论证的评估宣称。
- 只要宣称面向未见过的新案例，就把关联记录打包留在同一分区。
- 将全部拟合型变换关在训练边界之内，并对依赖标签的特征做单独审计。
- 像管理样本行归属一样，严格追踪特征可用时点与人工选型历史。
- 只要测试结果引导了修改，就修复整套规程并重新获取独立的终测证据。

## 练习

1. 在文中的合成实验里，把事故 D 的两条快照标签都改成 0。重新计算两种固定切分下查表规则和常量基线的准确率，并说明为什么此时按组切分拿到高分依然不能证明未来表现可靠。
2. 在 10:00 运行的事故预测器用到了三个字段：事件时间 09:58 但入库时间 10:04 的报错计数、09:50 发布且一直有效的部署标记，以及 12:00 写入的最终根因标签。判断哪些输入可用，并说明如何重建历史输入。
3. 某团队在全量数据行上拟合缺失值均值、把同一起事故的不同快照打散进不同折，并依据测试集准确率挑了 20 组特征。请给出三项修复措施，并说明在同一批看过答案的测试数据上重跑能否提供全新的最终证据。

## 参考思路

1. 按行切分时，查表预测变为 `[0, 1, 0, 0]`，准确率仍为 `4/4 = 100%`；训练集多数类变为 0，基线得 `3/4 = 75%`。按组切分时，训练集仍是 A 和 B，查表与基线在 C、D 上都输出全 0，双双拿到 `4/4 = 100%`。但留出集里其实只有两起独立事故，常量规则之所以满分只是因为这批微型留出集恰好不含严重事故。消除信息泄漏排除了某一类失真，并不自动保证样本具有代表性。
2. 只有部署标记可用。报错计数入库太晚，最终根因在 10:00 尚未发生。重建历史输入时只能读取 10:00 之前真正入库的版本；对当时不可用的测量值，按训练集确定的缺失策略处理，并将最终结果单独保留为标签。
3. 三项修复为：仅在各自训练分区上拟合均值；按新事故宣称把同事故快照打包留在同一分区；改用开发验证集挑选特征。随后冻结修复后的完整流程，并用从未参与过决策的新独立数据做最终评估；旧测试集可用于排查诊断，但必须明确记录它已参与过开发。
