---
title: "业务指标与模型指标"
description: "把预测质量连接到真实服务结果，在明确误差成本与容量上限下做方案对比，并测量模型是否真正改善了它所支撑的业务。"
socialTitle: "业务指标与模型指标"
socialDescription: "准确率更高的模型，反而可能漏掉更多紧急故障。理清决策链路、算清误差权衡，并测量真实上线结果。"
lang: zh-CN
draft: false
---

一个技术支持团队正在对比两个用来升级紧急故障的分类器。在同一批标注案例上，模型 A 的准确率达到 95%，模型 B 为 94%。乍看之下 A 更胜一筹，直到团队把错误拆开：A 漏掉了 40 起紧急故障，而 B 只漏掉 10 起；与此同时，B 也把更多常规故障转给了专家团队。要在两者之间做出取舍，必须理解这项服务本身、人员配置以及每种误判的代价。

准确率刻画的是预测与标签的吻合程度；团队真正追求的，则是紧急故障都能得到及时有效的响应，同时不把值班人员压垮。这两个度量之间如何关联，取决于预测之后接上的决策逻辑和实际处理流程。

本文承接[什么时候不需要机器学习](/ai/when-you-dont-need-machine-learning/)，需要了解二分类、对比基线和基础分数运算。读完本文，你应该能够：

- 区分模型预测指标与产品、运营层面的真实结果指标。
- 在明确前提下计算不同类型误差对决策的影响。
- 为应用定义核心业务结果指标、容量约束以及配套护栏指标。
- 说清楚离线评估能证明什么，以及哪些结论必须靠线上实测拿到证据。

## 先定义业务结果，再挑评估分数

**业务指标**（business metric）衡量对组织或其服务对象真正重要的结果，例如收入、任务完成率、支持成本以及紧急故障的及时响应率。在公共服务或科研应用里，对应结果可能是可及性、节省的时间或科研实用价值。任何指标都必须写明适用总体、观测窗口和统计方法。

**模型指标**（model metric）衡量预测值或生成内容对照某套评估标准的表现，例如分类准确率、预测误差以及答案正确性评测。有的指标在历史标注集上算出，有的则在生产预测落地、参考结果回传后再核算。二者的边界在于“量的是什么”，而不是“离线算还是在线算”。

Google 的[衡量成功指南](https://developers.google.com/machine-learning/managing-ml-projects/success)将这两类指标明确区分开，并指出漂亮的模型分数并不能保证业务结果变好。团队必须建立连接“预测输出”与“目标结果”的证据链。

以故障支持为例，一个合理的核心服务指标是：在所有符合条件的紧急故障中，于进单 30 分钟内获得合格首次响应的比例。这里的“符合条件”与“是否紧急”必须依据独立于模型预测的固定复核标准来判定，同时覆盖普通队列与升级队列；否则，一旦更改哪些工单被算作紧急，分母随之漂移，就会造出虚假的指标上涨。

<div class="table-scroll" role="region" aria-label="故障支持场景的业务结果、模型指标与运行约束" tabindex="0">

| 指标 | 本应用中的定义 | 用来验证什么 |
| --- | --- | --- |
| 核心服务结果 | 30 分钟内获得合格响应的紧急故障数，除以全部符合条件的紧急故障数 | 服务是否及时触达了紧急用户 |
| 模型召回率（recall） | 正确预测为紧急的案例数，除以全部标注为紧急的案例数 | 分类器找出了多少紧急故障 |
| 模型精确率（precision） | 正确预测为紧急的案例数，除以全部预测为紧急的案例数 | 升级队列里有多少真正属于紧急故障 |
| 容量约束 | 观测期内升级工单数不超过排班上限 | 拟议流程在现有编制下是否可行 |
| 质量护栏（guardrail） | 首次结单后 7 天内重新打开的故障数，除以全部首次结单故障数 | 响应变快是否以牺牲解决质量为代价 |

</div>

**护栏指标**（guardrail）带有事先约定的可接受区间：哪怕核心指标涨了，只要护栏越界，照样可以拦住上线。在比较候选方案之前，必须把护栏上限、分母定义和观测窗口定死。平均响应时间缩短一点，并不能自动抵消重开率飙升，或者对某个脆弱用户群体造成的服务退化。

## 沿着链路追踪一次预测如何改变实际工作

分类器输出一个类别或一个分数；决策策略据此挑选动作：升级、留在普通队列或转人工复核。随后，专家排班情况、排队顺序、回复质量以及系统稳定性，共同塑造用户的最终体验。

```mermaid
flowchart TD
    Prediction["模型预测"] --> Policy["决策策略<br/>与队列调度"]
    Policy --> Outcome["值班响应<br/>与问题解决"]
    Prediction -.-> Offline["标注案例：<br/>模型指标"]
    Outcome -.-> Live["线上服务观测：<br/>业务指标"]
```

*图 1. 预测必须经过一整套运行流程才能转化为最终结果，两类指标各自观测的是链路上的不同环节。*

如果值班专家本身已满负荷，就算把所有紧急故障百分百挑出来，也换不来及时响应。如果工单界面把升级提示藏在不起眼的角落，再准的预测也改不了实际动作。更常见的是，模型改动让升级队列瞬间扩容，反而拖慢了所有人的处理速度。因此，部署的决策策略和队列负载必须与分类器一同评估。

对于输出分数的分类器，阈值决定了哪些分数触发升级。调低阈值往往会多抓出一些紧急故障，同时也会混进更多常规故障。它没有改动训练好的模型权重，却直接改变了模型指标和队列压力。运行阈值应当在验证集上依据约定策略选定，同时留出一份独立测试集用于最终评估。

## 在同一批样本上对比两个候选方案

来看一个包含 1,000 起工单的合成批次：其中 100 起标注为紧急，900 起标注为常规。下面所有数字都是为教学构造的，背后没有训练真实模型，也没有做客服实验。假设两个候选方案各有固定的决策策略，且参考标签在这笔计算中视为准确无误。

**真正例**（true positive，`TP`）是被正确升级的紧急故障；**假正例**（false positive，`FP`）是被多余升级的常规故障；**假负例**（false negative，`FN`）是留在普通队列里的紧急故障；**真负例**（true negative，`TN`）是正确留在普通队列里的常规故障。

<div class="table-scroll" role="region" aria-label="两个候选策略在合成故障集上的分类计数" tabindex="0">

| 候选方案 | TP | FP | FN | TN | 总升级数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 60 | 10 | 40 | 890 | 70 |
| B | 90 | 50 | 10 | 850 | 140 |

</div>

这四个计数都是标量。记案例总数为 `N = TP + FP + FN + TN`，下面三个比值均无量纲：

```math
\begin{aligned}
\text{accuracy} &= \frac{TP+TN}{N},\\
\text{precision} &= \frac{TP}{TP+FP},\\
\text{recall} &= \frac{TP}{TP+FN}.
\end{aligned}
```

方案 A 的准确率为 `(60 + 890)/1,000 = 95%`，精确率为 `60/70 ≈ 85.7%`，召回率为 `60/100 = 60%`。方案 B 的准确率为 `(90 + 850)/1,000 = 94%`，精确率为 `90/140 ≈ 64.3%`，召回率为 `90/100 = 90%`。

A 的总误判次数更少；B 抓住了更多紧急故障，但升级队列的体量翻了一倍。单靠这两句话都定不了谁更适合上线。[Google 分类指标指南](https://developers.google.com/machine-learning/crash-course/classification/accuracy-precision-recall)给出了这些指标的定义，并分析了它们对误差成本、类别比例以及决策阈值的依赖。

一个“永远判常规”的基线在这批数据上都能拿到 90% 的准确率，却漏掉了全部 100 起紧急故障。把类别分布和混淆计数亮出来，这种局限一目了然。如果一条工单都不升级，精确率无定义；如果评估批次里压根没有紧急故障，召回率无定义。遇到零分母应当显式报告，不要把无定义的比值包装成漂亮分数。

## 善用成本模型，但不把它当成实测收益

假设团队给漏掉一起紧急故障赋予 20 个假设单位的惩罚，给一次多余升级赋予 1 个单位的惩罚，则：

```math
J=c_{\mathrm{miss}}FN+c_{\mathrm{false}}FP.
```

这里的 `J` 是整批案例的总误差惩罚，单位与标量惩罚系数 `c_miss`、`c_false` 相同。公式假设误差代价线性可加、同类误差严重度一致，且正确决策的误差惩罚为零；它没有计入常规处理开销、排队延迟、基础设施费用与下游解决失败。它只是一个辅助决策的代理目标，真实开销和完整业务收益仍需单独实测。

按这组权重，方案 A 的惩罚是 `20 × 40 + 1 × 10 = 810`，方案 B 是 `20 × 10 + 1 × 50 = 250`。在这些假设下，尽管 B 的准确率低了一个百分点，总惩罚却少了 560 单位，因为每少漏一起紧急故障，都能抵消多笔额外误报。

再假设另外定下的容量上限是每批 150 次升级。此时 A 和 B 都满足约束。但如果容量收紧到 100，B 就直接越界；单靠惩罚值更低，绝不能给越界方案放行。即便上限是 150，突发流量波峰或工单耗时差异照样可能造成排队积压，周期总计数只是最基础的一道容量门槛。

不同成本权重也会彻底翻转排名。如果漏报代价为 1、误报代价为 2，A 的惩罚变为 `40 + 2 × 10 = 60`，B 则变成 `10 + 2 × 50 = 110`。在把任何加权总分当作决策依据之前，务必与服务负责人对齐成本权重，评估权重本身的不确定性，并逐条抽查具体的误判案例。

## 复现这份评分表

下面这段 Python 3.9+ 代码只用标准库，直接根据汇总计数计算各项指标，不需要外部文件、凭证或模型下载。容量上限和惩罚系数都是外部传入的业务前提，并非分类任务自身固有的属性。

```python
import math


def evaluate_counts(tp, fp, fn, tn, miss_cost, false_cost, capacity):
    counts = (tp, fp, fn, tn)
    if any(type(value) is not int or value < 0 for value in counts):
        raise ValueError("Counts must be nonnegative integers")
    if type(capacity) is not int or capacity < 0:
        raise ValueError("Capacity must be a nonnegative integer")
    for cost in (miss_cost, false_cost):
        if type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0:
            raise ValueError("Costs must be finite nonnegative numbers")
    total = sum(counts)
    if total == 0:
        raise ValueError("At least one evaluated case is required")
    escalations = tp + fp
    return {
        "accuracy": (tp + tn) / total,
        "precision": tp / escalations if escalations else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "penalty": miss_cost * fn + false_cost * fp,
        "escalations": escalations,
        "within_capacity": escalations <= capacity,
    }


def main():
    candidates = {"A": (60, 10, 40, 890), "B": (90, 50, 10, 850)}
    for name, counts in candidates.items():
        result = evaluate_counts(*counts, miss_cost=20, false_cost=1, capacity=150)
        print(f"{name}: accuracy={result['accuracy']:.1%}, "
              f"precision={result['precision']:.1%}, recall={result['recall']:.1%}, "
              f"penalty={result['penalty']}, escalations={result['escalations']}, "
              f"within_capacity={result['within_capacity']}")
    limited = evaluate_counts(*candidates["B"], miss_cost=20, false_cost=1, capacity=100)
    print(f"B with capacity 100: within_capacity={limited['within_capacity']}")


if __name__ == "__main__":
    main()
```

验证输出如下：

```text
A: accuracy=95.0%, precision=85.7%, recall=60.0%, penalty=810, escalations=70, within_capacity=True
B: accuracy=94.0%, precision=64.3%, recall=90.0%, penalty=250, escalations=140, within_capacity=True
B with capacity 100: within_capacity=False
```

遇到分母为零时，代码将无定义的精确率或召回率返回为 `None`，并把容量可行性与误差惩罚分开汇报，防止好看的分数掩盖容量违约。

## 决策改变之后，实测真实效果

离线对比只能估计模型在历史条件下与既有标签的吻合程度，证明不了新策略真的带来了更快响应、更高收入或更好留存。历史数据可能漏掉从未被复核的工单、混入受旧路由影响而形成的标签，或者与明天的新流量分布不同。把测试集当成真实世界代表之前，必须先查清这些问题。

凡是可能引发信息泄漏的重复故障或关联客户记录，都不要跨过数据集边界。带参数的预处理只在训练集上拟合，测试集绝不能参与选模型或调阈值。[scikit-learn 常见陷阱指南](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)解释了信息泄漏为何会制造虚高的离线估值。

回到支持服务例子：线上埋点必须覆盖合格首次响应时间戳、故障资格判定、独立判定的紧急度、队列负载以及后续重开事件。核心及时响应率定义为：

```math
S=\frac{\text{eligible urgent incidents with a qualified response within 30 minutes}}
        {\text{all eligible urgent incidents in the evaluation cohort}}.
```

分子分母必须对应同一个进单队列批次（cohort），且每起纳入统计的故障都要等满完整的 30 分钟观测窗口。缺失时间戳应按事先定好的规则算作未达标或单独汇报，绝不能悄悄丢弃。如果该批次里没有紧急故障，这项比率就无定义。至于重开率护栏，则应对每起首次结单的故障追踪满 7 天，同时监控长期未结单积压，防止靠拖延结单掩盖糟糕的服务质量。

线上对比需要明确假设和稳定基线。只要分组随机化、埋点记录和统计分析都站得住脚，随机对照实验就能估计切换新策略的真实效应。但如果两个实验组共用同一个专家池，一组的队列膨胀会拖慢另一组，简单的单工单级随机对比就会失真。因此要挑选恰当的随机化单元，把共享资源干扰与统计不确定性都考虑进去，不要把上线前后的简单对比当成因果证据。Microsoft Research 的[实验前阶段指南](https://www.microsoft.com/en-us/research/articles/patterns-of-trustworthy-experimentation-pre-experiment-stage/)对实验假设、护栏设计、随机化单元与共享基础设施做了系统梳理。

首次响应更快，完全可能伴随着重开率上升；自动化比例提高，也可能把未解决的请求藏到视线之外。看核心指标时，必须同步审视质量、工作量以及关键用户分组的表现。在后果重大的场景里，领域专家必须审批可接受风险、复核失败案例，并明确何时叫停自动决策；单凭一份基准分数，给不出这些授权。

## 参考资料

- [Google: Measuring success](https://developers.google.com/machine-learning/managing-ml-projects/success)：业务结果与模型评估分别衡量项目的不同侧面。
- [Google: Accuracy, recall, precision, and related metrics](https://developers.google.com/machine-learning/crash-course/classification/accuracy-precision-recall)：分类指标定义、阈值选择与误差权衡。
- [scikit-learn: Common pitfalls](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)：评估阶段的信息泄漏与训练测试隔离。
- [Microsoft Research: Patterns of Trustworthy Experimentation: Pre-Experiment Stage](https://www.microsoft.com/en-us/research/articles/patterns-of-trustworthy-experimentation-pre-experiment-stage/)：实验假设、度量护栏与随机化单元选择。

## 要点总结

- 业务指标由真实结果、适用总体和观测窗口定义；模型指标由所测量的预测属性定义。
- 比较汇总分数之前，先拆开查看各类误差和类别计数。
- 用显式误差成本辅助权衡，同时把容量上限和质量护栏作为独立硬约束。
- 顺着预测、决策、排队到人工处理的整条链路，去追踪真实服务结果。
- 把离线结果视作开启线上受控评估的入场依据，并配齐对照机制与不确定性分析。

## 练习

1. 把漏掉紧急故障的惩罚设为 3 个单位、误报惩罚设为 2 个单位，分别计算 A 和 B 的惩罚值。保持全部计数与误报惩罚 2 不变，求出让 A 和 B 惩罚相等的漏报惩罚值。
2. 现在每批升级容量上限收紧到 100。说明为什么 B 的 250 单位低惩罚不足以证明它能上线；列举团队可以考察的两种调整方向，并说明各自需要重新评估什么。
3. 在一个假设的已完成队列批次里，A 组有 100 起独立标注的紧急故障，其中 80 起在 30 分钟内获得合格响应；B 组有 100 起，其中 86 起按时响应，但 7 天重开率护栏未通过。计算两组响应率的百分点差值与相对提升比例，并说明为什么仅凭这组数字既不能放行上线，也证明不了因果改进。

## 参考思路

1. A 的惩罚为 `3 × 40 + 2 × 10 = 140`，B 为 `3 × 10 + 2 × 50 = 130`。设漏报惩罚为 `c`，令 `40c + 20 = 10c + 100`，解得 `30c = 80`，即 `c = 8/3` 单位。在这组固定计数下，漏报惩罚高于 `8/3` 时 B 惩罚更低，低于 `8/3` 时 A 惩罚更低。
2. B 产生 140 次升级，超出上限 40 次。团队可以调高决策阈值，或者扩充值班人力。调高阈值会同时改变误判构成与升级量，需要在独立数据上重新评估；扩充人力则需要核算成本并复测响应时间。若把溢出工单路由到别处，也必须对新策略做明确评估。
3. 响应率分别为 80% 和 86%，绝对提升 6 个百分点，相对提升 `6/80 = 7.5%`。按约定规则，重开率护栏不通过即直接阻断上线。此外，分组分配有效性、总体可比性、共享队列干扰、抽样不确定性以及完整质量指标都尚未验证；两个汇总计数本身构不成因果证明。
