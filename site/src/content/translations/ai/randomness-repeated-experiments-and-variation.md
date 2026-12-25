---
title: "随机性、重复实验与结果波动"
description: "区分可复现性与结果稳定性，在预先声明的重复运行中度量波动幅度，并用可运行的 NumPy 实验做配对对比。"
socialTitle: "随机性与重复实验"
socialDescription: "固定随机种子只能重现单次运行；有规划的重复对照实验才能看清结果波动与残余不确定性。"
lang: zh-CN
draft: false
---

一个团队训练构建耗时预测器，某次运行跑出了 0.10 分钟的平均误差；换一次运行，同样的模型配置却跑出了 0.40 分钟。如果只公布第一次结果，方法听起来会比只公布第二次结果出色得多。可单拎出哪一个数字，都说不清这套流程平常到底表现如何。

本文承接[基线模型与对照实验](/ai/baseline-models-and-controlled-experiments/)，需要熟悉训练集与验证集、常量预测器以及线性拟合。读完本文，你应该能够：

- 识别一场实验究竟在变动哪些随机来源，又固定了哪些条件。
- 复现单次实验运行，同时不把“能重跑出同一个数”和“性能稳定”混为一谈。
- 计算并准确解读多次运行的均值、标准差与配对差值。
- 设计一套不污染最终独立测试集的重复实验规程。

## 写清各次运行之间到底变了什么

训练过程可能包含多种随机来源：参数随机初始化、样本打乱顺序、训练子采样，或者对输入施加随机变换。而随机划分训练集与验证集，则会改变用来拟合和评估的数据本身。不同的随机机制导致分数波动，背后的原因也各不相同。

硬件和软件层面还会带来另一类不确定性。并行浮点归约（parallel floating-point reduction）在不同执行中可能按不同顺序累加数值，有限浮点精度随后会放大微小的舍入差异。一个伪随机种子未必管得住这种并行顺序。[PyTorch 可复现性文档](https://docs.pytorch.org/docs/2.15/notes/randomness.html)区分了随机数生成器与非确定性算子，并说明了跨版本和跨平台的限制；强行开启确定性设置往往还会带来性能开销。

动手重复实验之前，先明确要回答的实验问题。固定验证集、只变动训练随机性，量的是训练流程在这批验证样本上的敏感度；连数据切分一起变动，量的是对数据分配的敏感度。如果不加区分、不作记录就把两者混在一起变动，最终结果就无从归因。

在同一份固定数据集上反复重训，既模拟不了未来的新客户和新代码仓，也模拟不了线上负载变化。如果评估本身存在信息泄漏或漏掉了关键场景，哪怕跑十次分数纹丝不动，结果依然稳定地误导人。[为什么数据泄漏会扭曲评估](/ai/why-data-leakage-distorts-evaluation/)中的各项防线在这里全部适用。

## 随机种子标识的是一条随机流

伪随机数生成器（pseudorandom number generator）根据内部状态吐出数值序列；随机种子（seed）负责初始化这个状态，每次采样都会推进状态前进。在满足相同运行环境的前提下，用同一个种子重新构造生成器并执行相同的调用序列，就能重现一模一样的随机数序列。

务必记录生成器类型、随机种子、依赖库版本、数据与代码版本以及调用协议。[NumPy 随机数兼容性策略](https://numpy.org/doc/stable/reference/random/compatibility.html)明确列出了这些条件：单靠一个种子整数，给不出跨所有版本的通用复现承诺。当具体抽中了哪些样本很关键时，直接把抽中的行号或切分归属存盘。

一次重放只能回答“这次运行能不能原样复现”；一组事先声明的互异重复运行，才能回答“结果对所变动的随机因素有多敏感”。拿同一个种子原样跑十遍，得到的只是同一组抽样的十份拷贝，提供不了任何关于训练随机性的新信息。

按用途把随机流彼此隔开：数据切分的结果，绝不应该因为模型初始化多消耗了一个随机数而发生改变。NumPy 的 [SeedSequence 文档](https://numpy.org/doc/stable/reference/random/parallel.html)介绍了如何用结构化标识派生互不干扰的独立随机流。下文示例就使用了“运行编号 + 采样流编号”，并在两个对比方法之间显式共享实际抽中的行索引。把同一个整数传给毫不相干的两个算法，并不保证它们做出对应的随机选择；[scikit-learn 随机性指南](https://scikit-learn.org/stable/common_pitfalls.html#controlling-randomness)解释了为什么生成器状态与 API 行为至关重要。

## 用分布刻画一组实验结果

这里采用**平均绝对误差**（mean absolute error，简称 MAE），使误差保持在分钟单位下：

```math
E_r=\frac{1}{m}\sum_{i=1}^{m}\left|y_i-\widehat y_{r,i}\right|.
```

其中 `m > 0` 是验证样本数，`y` 是长度为 `m` 的实测耗时向量，第 `r` 次运行的预测向量与它形状相同。每个 `E_r` 都是一个标量分数，越低越好。本文用 MAE 汇报结果，而下文线性拟合示例沿用上一篇的最小二乘拟合过程；只要职责声明清楚，训练优化目标和汇报评估指标完全可以不同。

下面这组 4 次运行的对比是独立的假设算例，与后文可执行代码使用的数据集无关。表格每一行中，两种方法面对完全相同的运行条件。

<div class="table-scroll" role="region" aria-label="示意配对运行误差与候选方案改进量" tabindex="0">

| 运行次序 | 参照基线 MAE（分钟） | 候选方案 MAE（分钟） | 参照减去候选 |
| --- | ---: | ---: | ---: |
| 1 | 0.25 | 0.20 | 0.05 |
| 2 | 0.30 | 0.40 | −0.10 |
| 3 | 0.20 | 0.10 | 0.10 |
| 4 | 0.25 | 0.30 | −0.05 |

</div>

尽管候选方案跑出了亮眼的最佳单次成绩，两种方法的平均误差其实都是 0.25 分钟。对于 `R` 次运行，用均值与样本标准差来概括分数分布：

```math
\overline E=\frac{1}{R}\sum_{r=1}^{R}E_r,
\qquad
s_E=\sqrt{\frac{\sum_{r=1}^{R}(E_r-\overline E)^2}{R-1}}.
```

均值刻画观测到的平均误差，标准差用相同单位刻画多次运行之间的离散程度。计算标准差要求 `R > 1`，单次运行估不出离散度。对表中候选方案，四次平方偏差依次为 `0.0025, 0.0225, 0.0225, 0.0025`，总和为 `0.05`，因此 `s_E = sqrt(0.05/3) ≈ 0.1291` 分钟；参照基线的标准差约为 `0.0408` 分钟。[NumPy 的 `std` 文档](https://numpy.org/doc/stable/reference/generated/numpy.std.html)解释了这里使用的 `ddof=1` 分母约定：在独立同分布抽样假设下，具备常规无偏性的是方差估计本身，而不是它的平方根。

汇报结果时，应注明运行次数、评估指标、变动因素，条件允许就把每一次运行的分数全部列出来。写出“均值 ± 标准差”时必须标清含义，它既不会自动成为置信区间，也不代表所有运行结果都会落在区间之内。此外，对于发散或超时的失败运行，必须按事先约定的规则计入汇报；悄悄丢掉失败次序，只会把一套不可靠的流程包装得看起来很稳。

## 做配对比较，并区分波动范围与均值精度

在每一次重复运行中，都在完全相同的数据条件下成对比较两种方法：

```math
d_r=E_r^{\mathrm{reference}}-E_r^{\mathrm{candidate}},
\qquad
\operatorname{SE}(\overline d)\approx\frac{s_d}{\sqrt R}.
```

每个 `d_r` 是以分钟为单位的标量改进量，正值表示候选方案占优。将上面的样本标准差公式套用到长度为 `R` 的差值向量上，就得到 `s_d`。配对比较能够抵消两种方法共同承受的一部分条件波动，抵消效果取决于二者误差之间的协方差。

在上表中，四次差值之和为 0，平方偏差之和为 `0.025`，因此 `s_d ≈ 0.0913`，估计标准误（standard error）为 `0.0913/2 ≈ 0.0456` 分钟。标准误衡量的是“独立重复模型下，均值估计的精度”，而不是“单次运行结果的离散范围”。关于区间估计背后的更多前提假设，可参阅 [NIST 对均值不确定性的说明](https://www.itl.nist.gov/div898/handbook/eda/section3/eda352.htm)。

这里的“独立性”指的只是固定数据集条件下各次随机抽样的独立性。不同的种子标识能派生独立的伪随机流，却证明不了现实世界里的观测样本彼此独立。反复复用同一批验证样本，依然留着“这批验证样本到底有没有代表性”的不确定性；相互重叠的交叉验证折，或者来自同一客户的重复观测，则需要不同的相关性分析。四次示意运行远远不足以支撑上线决策。

## 围绕单一受控随机源做重复实验

下面这段可执行实验回答一个明确问题：随机抽取 4 条训练记录，会如何影响参照均值基线与拟合直线的表现？在每一次运行中，两种方法拿到完全相同的 4 条训练样本，并在同一组 5 条验证样本上计分。全部输入都是刻意构造的合成数据，耗时单位为分钟、规模单位为任意工作量单位；它们是独立教学夹具，并非上一篇的补充测量。

本实验唯一的随机来源是训练行子采样，不存在随机初始化或随机优化器；如果改用全部训练行，这一随机源就会完全消失。参照方法在常量中最小化训练平方误差，候选方法用 [NumPy 最小二乘求解器](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)拟合截距和斜率。

```mermaid
flowchart TB
    S["冻结数据、指标与运行编号<br/>第 r 次运行：抽取训练行"] --> B["拟合参照均值"]
    S --> C["拟合候选直线"]
    B --> V["固定验证样本<br/>记录两方误差与配对差值"]
    C --> V
    V --> A["汇总全部预设运行<br/>汇报完整分布"]
```

完整代码需要 Python 3.9+ 与 NumPy（`python -m pip install numpy`），不需要外部文件、凭证或下载数据集。训练向量形状为 `(n,)`，验证向量形状为 `(m,)`，抽样设计矩阵形状为 `(sample_size, 2)`，拟合系数形状为 `(2,)`，返回的分数矩阵形状为 `(R, 2)`，两列依次为参照基线 MAE 与候选方案 MAE。

```python
import numpy as np


def run_experiment(x_train, y_train, x_val, y_val, run_ids, sample_size):
    x, y, xv, yv = [np.asarray(v, dtype=float)
                    for v in (x_train, y_train, x_val, y_val)]
    if (x.ndim != 1 or x.size < 2 or y.shape != x.shape
            or xv.ndim != 1 or xv.size == 0 or yv.shape != xv.shape
            or any(not np.isfinite(v).all() for v in (x, y, xv, yv))):
        raise ValueError("Expected matching, nonempty finite data vectors")
    ids = list(run_ids)
    if (len(ids) < 2
            or any(isinstance(s, (bool, np.bool_))
                   or not isinstance(s, (int, np.integer)) or s < 0 for s in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("Provide at least two distinct nonnegative run IDs")
    if (isinstance(sample_size, (bool, np.bool_))
            or not isinstance(sample_size, (int, np.integer))
            or not 2 <= sample_size <= x.size):
        raise ValueError("Sample size must be an integer from 2 to training size")

    scores = np.empty((len(ids), 2))
    selected = np.empty((len(ids), sample_size), dtype=int)
    for r, run_id in enumerate(ids):
        # Stream 0 is reserved for row sampling in this experiment protocol.
        state = np.random.SeedSequence([int(run_id), 0])
        rng = np.random.Generator(np.random.PCG64(state))
        rows = np.sort(rng.choice(x.size, sample_size, replace=False))
        selected[r] = rows

        # Both methods share these exact training rows and validation cases.
        reference = np.full(xv.shape, y[rows].mean())
        design = np.column_stack((np.ones(sample_size), x[rows]))
        intercept, slope = np.linalg.lstsq(design, y[rows], rcond=None)[0]
        candidate = intercept + slope * xv
        scores[r] = (np.abs(yv - reference).mean(),
                     np.abs(yv - candidate).mean())
        if not np.isfinite(scores[r]).all():
            raise FloatingPointError(f"Nonfinite score in run {run_id}")
    return scores, selected


def summarize(values):
    values = np.asarray(values, dtype=float)
    if (values.ndim != 1 or values.size < 2
            or not np.isfinite(values).all()):
        raise ValueError("Expected at least two finite scores")
    sd = float(values.std(ddof=1))
    return float(values.mean()), sd, sd / np.sqrt(values.size)


def main():
    x_train = np.arange(1, 13, dtype=float)
    residuals = np.array([0, 5, -4, 1, -3, 4, 0, -5, 3, -1, 2, -2])
    y_train = 1 + 2 * x_train + residuals
    x_val = np.array([2.5, 4.5, 6.5, 8.5, 10.5])
    y_val = np.array([7, 9, 15, 16, 23], dtype=float)
    run_ids = [11, 23, 37, 41, 53, 67, 79, 83]
    scores, rows = run_experiment(
        x_train, y_train, x_val, y_val, run_ids, sample_size=4)

    for run_id, indices, (reference, candidate) in zip(run_ids, rows, scores):
        print(f"run {run_id}: rows={indices.tolist()}, "
              f"reference={reference:.3f}, candidate={candidate:.3f}")
    for name, values in [("reference", scores[:, 0]),
                         ("candidate", scores[:, 1]),
                         ("paired gain", scores[:, 0] - scores[:, 1])]:
        mean, sd, se = summarize(values)
        print(f"{name}: mean={mean:.3f}, SD={sd:.3f}, SE={se:.3f}")


if __name__ == "__main__":
    main()
```

抽样行索引从 0 开始，与分数一同保存；对抽中索引排序能确保两边拟合读入的行顺序一致。拟合过程不碰验证标签，也没有挑某一次重复运行当冠军。这只是一次开发阶段对比，最终测试集特意留空；等选型与训练策略敲定并冻结后，再放到预留终测集上评估。

以下输出已在 Python 3.11.4 与 NumPy 2.0.2 环境下运行验证，数值保留三位小数。若要精确重放，请保留相同环境和抽样行索引；换用其他底层数值库编译版本时，浮点结果可能出现极小差异。

```text
run 11: rows=[1, 5, 8, 9], reference=5.550, candidate=3.100
run 23: rows=[0, 4, 6, 7], reference=5.700, candidate=2.565
run 37: rows=[1, 6, 7, 11], reference=4.600, candidate=2.062
run 41: rows=[5, 9, 10, 11], reference=7.950, candidate=3.801
run 53: rows=[0, 6, 7, 8], reference=5.000, candidate=1.301
run 67: rows=[1, 4, 6, 7], reference=5.350, candidate=3.679
run 79: rows=[0, 9, 10, 11], reference=5.850, candidate=1.232
run 83: rows=[0, 3, 6, 10], reference=4.950, candidate=1.230
reference: mean=5.619, SD=1.031, SE=0.364
candidate: mean=2.371, SD=1.080, SE=0.382
paired gain: mean=3.248, SD=0.982, SE=0.347
```

## 在实验边界之内解读结果

在这组固定验证样本上，候选方案平均误差为 `2.371` 分钟，运行标准差 `1.080` 分钟，平均配对改进为 `3.248` 分钟。线性模型确实从规模特征中获益，但随抽样行变化仍有明显起伏。这批合成结果既代表不了新总体上的表现，也无法对每一种可能子集作保。

碰到表现糟糕的某次运行，应回去排查它抽中的行和残差分布。增大子样本量会改变学习流程本身，应当作为一项单独声明的新实验来测；增加重复次数能让对当前流程均值的估计更精确，却不会提升单个已拟合模型的能力。本脚本遇到数值异常会立即中止；允许继续跑的实验执行器，则必须保留失败记录并按预设规则汇总汇报。

8 次重复演示的是工作流，并不代表生产环境跑 8 次就足够。并不存在放之四海而皆准的种子数量：在看结果之前，就应结合算力预算和最小有实际意义的改进幅度定好重复预算。如果需要动态调整预算，应采用预先规划的序贯分析（sequential analysis），而不是反复盯着普通区间偷看、直到偏向候选方案就停手。

测试集绝不能参与挑选种子。如果部署策略是“挑验证集上最好的一次运行上线”，就把这条挑选规则明确写进整个流程定义里，再用独立终测评估整套流程。把多个模型的预测取平均构成的是集成模型（ensemble），会带来额外的推理开销；而把多次运行的评估分数取平均，只是对独立运行的统计摘要。在高风险决策场景下，种子稳定性还必须配合外部验证、关键失败分片分析以及具备资质的人工监督。

## 参考资料

- [NumPy: Random-stream compatibility](https://numpy.org/doc/stable/reference/random/compatibility.html)：重放随机生成序列所需满足的条件。
- [NumPy: Parallel random number generation](https://numpy.org/doc/stable/reference/random/parallel.html)：独立随机流与结构化种子标识。
- [NumPy: Standard deviation](https://numpy.org/doc/stable/reference/generated/numpy.std.html)：分母自由度约定与无偏性宣称的适用边界。
- [NumPy: Least squares](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)：拟合本例两个线性系数的方法。
- [Scikit-learn: Controlling randomness](https://scikit-learn.org/stable/common_pitfalls.html#controlling-randomness)：估计器调用如何消耗或重置生成器状态。
- [PyTorch: Reproducibility](https://docs.pytorch.org/docs/2.15/notes/randomness.html)：非确定性算子与依赖运行环境的可重复性。
- [NIST: Confidence limits for the mean](https://www.itl.nist.gov/div898/handbook/eda/section3/eda352.htm)：标准误尺度与均值区间估计背后的前提假设。

## 要点总结

- 明确记下变动了哪一项因素：变动训练随机性与变动评估数据回答的是两个不同问题。
- 固定种子用来重建单次运行，预先声明的互异重复实验才看得出对随机机制的敏感度。
- 标准差衡量单次运行的离散范围，标准误衡量特定假设下均值估计的精度。
- 在相同条件下做配对比较，如实汇报失败次序与重复预算，并为最终流程保留独立终测证据。

## 练习

1. 根据文中四次运行的对比表，计算候选方案的均值、样本标准差与平均配对改进量，并解释为什么只公布第 3 次运行会扭曲结论。
2. 某段循环在每次重复开头都重新执行 `np.random.default_rng(17)` 再抽取训练行。解释为什么跑出来的分数完全一致，并将它与文中实验“把全部训练行都抽进来”的情形作对比。
3. 某团队试了 50 个随机种子，挑出最终测试误差最低的那个并拿它作为汇报成绩。给出合理的修复方案，并解释为什么光靠增加种子数量，依然量不出面对新总体时的不确定性。

## 参考思路

1. 候选方案均值为 `0.25` 分钟，样本标准差约 `0.1291` 分钟，平均配对改进为 0。只公布第 3 次运行的 `0.10` 是在挑有利的个别运行，遮住了落败次序与波动幅度，不能代表整套声明的流程。
2. 每次循环重建同一个生成器都会重置内部状态，因此相同调用次序必然抽到同一批行；应当使用事先声明的互异运行编号，或者显式推进并记录同一个生成器状态。而当把全部训练行都选入并排序时，即便运行编号不同，拟合出来的两个模型也完全一致；此时观察到的零波动仅仅反映“抽样变动被取消了”，不代表未来线上表现没有不确定性。
3. 用终测误差挑种子已经把这批测试案例变成了开发数据。正确做法是先冻结选型策略，仅依据允许的开发证据做选择，再把最终产出的流程放到全新预留的测试集上评估。多跑几个种子始终把数据集钉在原地；新总体与相关观测带来的不确定性，只能靠针对性设计的新数据评估来衡量。
