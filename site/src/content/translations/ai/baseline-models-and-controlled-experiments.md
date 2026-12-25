---
title: "基线模型与对照实验"
description: "建立有意义的参照模型，隔离单一实验变量，并用 NumPy 复现包含特征消融与未拆封终测的完整对比。"
socialTitle: "基线模型与对照实验"
socialDescription: "算清模型究竟多带来了什么。在同一套评估规则下对比基线、训练模型与特征消融实验。"
lang: zh-CN
draft: false
---

一个构建服务需要估算每次提交的任务要跑多少分钟。新上线的预测器平均误差是 2 分钟。这个数字听着挺不错，直到团队翻出旧估算器的成绩：老办法的平均误差只有 1 分钟。任何一个误差分数，都必须配齐参照对象和测量规程，才能支撑工程决策。

**基线**（baseline）提供这个参照对象；**对照实验**（controlled experiment）则通过明确“哪一项条件变了、其余哪些条件保持不动”，让对比结果可以解释。二者配合，才能回答一个新增特征或新方法到底值不值它带来的复杂度。

本文承接[训练集、验证集与测试集](/ai/training-validation-and-test-sets/)和[为什么数据泄漏会扭曲评估](/ai/why-data-leakage-distorts-evaluation/)，需要熟悉特征、标签以及三种数据职责。读完本文，你应该能够：

- 为具体任务和误差指标挑选恰当的参照基线。
- 在检验单一明确改动时，保持对比条件公平一致。
- 复现一次特征消融实验，并说清它的结论边界。
- 区分“指标确有提升”与“证据足以支撑上线”。

## 选一个能回答关键问题的参照基线

常量预测用来检验模型到底有没有学到超越训练集整体分布的信息。在分类任务里，永远猜训练集里最常见的类别，是一道很好的基础检验；在回归任务里，面向平方误差时训练集均值是最优常量，面向绝对误差时训练集则是中位数最优，二者对应不同的优化目标。[scikit-learn 的 DummyRegressor 文档](https://scikit-learn.org/stable/modules/generated/sklearn.dummy.DummyRegressor.html)介绍了这两种参照策略。

过弱的参照会把微小的贡献衬托得很大。如果 100 条样本里有 99 条负例，永远猜负就能拿到 99% 的准确率，却一条正例也抓不出来。因此必须在总体准确率之外，同时保留直接衡量关键行为的指标（例如紧急事故召回率），并且在看候选分数之前就把指标定死。

不妨准备一组各司其职的小基线：一个常量预测器用来校验评估流水线，一条实用经验规则用来承载领域常识，再加上线上现有系统用来评估替换价值。例如，构建服务可能原本就会拿同一个任务上一次成功构建的耗时来做估算。这类历史特征必须在新任务提交时就已经存在，而缺少历史记录的任务则要按统一且显式的回退规则处理。

很多时候，现有规则本身就是最强基线；训练一个模型从来不是获得实用改进的前提。[Google 机器学习法则（Rules of Machine Learning）](https://developers.google.com/machine-learning/guides/rules-of-ml)建议先上简单初始方案并打牢工程基础设施。在堆砌复杂实验之前，先把可工作的参照立稳。

## 先写明白这一轮只改了什么

实验应当从一个足够聚焦、能够检验的宣称起步：例如“加入提交时的任务规模特征后，预测误差低于常量均值估计”。随即把数据版本、预测时点、训练/验证/测试划分、目标定义、评估指标以及各方案可用的信息范围全部冻结。

测试新学习算法时，保持特征集合和预处理不变；测试新特征时，保持学习流程不变。如果把特征、算法和数据一起换掉，或许能说明整套新系统分数更高，却无从分辨究竟是哪一处改动起了作用。

**消融实验**（ablation）指从一套明确规定的流程里拿掉某个组件，再测量结果变化。拿掉某个训练特征后，必须重新训练模型，让精简后的模型重新适应余下的输入。如果只在推理阶段把该特征屏蔽掉，问的其实是另一个问题：已经训练好的模型在某个输入发生变化或缺失时会如何表现。

除了控制输入，还要控制投入。如果一个方案调了几十轮超参数，另一个却随便挂了套默认参数，就必须把这种不对称如实披露。面向部署的对比还要一并记录调参预算和推理资源约束：更低的误差背后，可能藏着无法接受的内存或延迟开销。当“同等算力”本身是实验约束时，保持算力一致很合理，但这并不是比较成品系统的普适硬性要求。

下面的实验规程让所有变体共享同一份训练数据和验证样本，待比较规则选定胜出模型后，才最后动用测试集。

```mermaid
flowchart TB
    T["共享训练数据"] --> B["常量基线"]
    T --> L["线性预测器"]
    T --> A["移除规模特征<br/>并重新拟合"]
    B --> V["相同验证样本<br/>与平方误差指标"]
    L --> V
    A --> V
    V --> F["冻结选定模型<br/>与评估流程"]
    F --> E["与基线进行<br/>最终测试对比"]
```

## 走完一遍微型构建耗时实验

沿用前文数据集划分示例里那组刻意构造的合成序列。每一行是一次按提交时间排序的独立已完成构建；规模（size）在提交时已知，以任意工作量单位计；耗时以分钟计。假定训练结果在验证开始前已全部就绪，验证结果在终测前已全部就绪。这组夹具用于展示算术过程，不含任何真实生产服务的测量数据。

<div class="table-scroll" role="region" aria-label="合成构建规模、耗时与固定评估分区" tabindex="0">

| 数据分区 | 构建规模 | 实测耗时（分钟） | 允许用途 |
| --- | --- | --- | --- |
| 训练集 | 1, 2, 3, 4, 5, 6 | 3, 5, 7, 9, 11, 13 | 拟合所有候选变体 |
| 验证集 | 7, 8 | 15, 18 | 对比变体并选型 |
| 最终测试集 | 9, 10 | 21, 22 | 评估已冻结的胜出方案 |

</div>

本实验采用**均方误差**（mean squared error，简称 MSE）：

```math
\operatorname{MSE}(y,\widehat y)
=\frac{1}{m}\sum_{i=1}^{m}(y_i-\widehat y_i)^2.
```

其中 `y` 与预测值均为长度为 `m`（`m > 0`）的向量，每个分量都是以分钟为单位的标量耗时，因此 MSE 的单位是“分钟²”。平方运算会给大误差施加更重的惩罚，但 MSE 并不直接刻画不对称代价（比如低估截止时间的风险）。[scikit-learn 评分函数指南](https://scikit-learn.org/stable/modules/model_evaluation.html#which-scoring-function-should-i-use)说明了为何评分规则必须与预测目标对齐。

对于常量预测 `c`，训练集 MSE 的最小值正好落在训练集均值处。设训练集有 `n > 0` 个标签，均值为 `ȳ`，展开平方差：

```math
\overline y=\frac{1}{n}\sum_{i=1}^{n}y_i,
\qquad
\frac{1}{n}\sum_{i=1}^{n}(y_i-c)^2
=\frac{1}{n}\sum_{i=1}^{n}(y_i-\overline y)^2
+(c-\overline y)^2.
```

由于各样本相对均值的偏差之和为零，交叉项消去。只有最后一项非负项依赖 `c`，当 `c = ȳ` 时取到零。这是关于“在这批训练标签上拟合常量”的数学性质，并不保证训练集均值一定是未来数据的最优常量。

本例中 6 个训练标签之和为 48，因此均值是 `48/6 = 8` 分钟。在验证集上基线预测 `[8, 8]`，验证 MSE 为 `((15−8)² + (18−8)²)/2 = (49+100)/2 = 74.5`。

候选模型拟合一条直线：预测耗时等于截距加上斜率乘以规模。最小二乘法选择系数，使训练集平方误差最小：

```math
A=\begin{bmatrix}1&x_1\\ \vdots&\vdots\\1&x_n\end{bmatrix},
\quad
\theta=\begin{bmatrix}b\\w\end{bmatrix},
\quad
\widehat\theta\in\underset{\theta}{\operatorname{argmin}}\;
\lVert A\theta-y\rVert_2^2.
```

设计矩阵 `A` 的形状为 `(n, 2)`，系数向量形状为 `(2,)`，标签与预测向量形状均为 `(n,)`。截距 `b` 单位为分钟，斜率 `w` 单位为“分钟/工作量单位”。对这 6 条训练数据，`b = 1`、`w = 2` 恰好精确拟合；验证集预测变为 `[15, 17]`，验证 MSE 为 `(0²+1²)/2 = 0.5`。

做特征消融时，在拟合与评估两端都把规模特征替换成 0，同时保留截距项和最小二乘拟合过程。此时所有预测必然退化为常量；重新拟合后截距回到 8 分钟，验证 MSE 回到基线的 74.5。这项消融支持一个克制的结论：允许规模特征起作用，解释了该流程在这批样本上的优势；但它并不能证明在真实线上系统里“增加工作量一定导致等比例耗时增长”。

## 复现这组对比实验

完整代码需要 Python 3.9+ 与 NumPy（`python -m pip install numpy`），不需要外部文件或凭证。拟合函数接受任意匹配的有限非空向量。[NumPy 的最小二乘求解器](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)也能妥善处理消融实验中秩亏的设计矩阵：在拟合误差相同的多个解里，它返回系数范数最小的那个，当规模列全为零时正好把斜率置为 0。

```python
import numpy as np


def fit_line(sizes, durations):
    x = np.asarray(sizes, dtype=float)
    y = np.asarray(durations, dtype=float)
    if (x.ndim != 1 or x.size == 0 or y.shape != x.shape
            or not np.isfinite(x).all() or not np.isfinite(y).all()):
        raise ValueError("Expected matching nonempty finite vectors")
    design = np.column_stack((np.ones(x.size), x))
    return np.linalg.lstsq(design, y, rcond=None)[0]


def predict(coefficients, sizes):
    theta = np.asarray(coefficients, dtype=float)
    x = np.asarray(sizes, dtype=float)
    if (theta.shape != (2,) or x.ndim != 1
            or not np.isfinite(theta).all() or not np.isfinite(x).all()):
        raise ValueError("Expected two finite coefficients and a finite vector")
    return theta[0] + theta[1] * x


def mse(actual, predicted):
    y = np.asarray(actual, dtype=float)
    p = np.asarray(predicted, dtype=float)
    if (y.ndim != 1 or y.size == 0 or p.shape != y.shape
            or not np.isfinite(y).all() or not np.isfinite(p).all()):
        raise ValueError("Expected matching nonempty finite vectors")
    return float(np.mean((y - p) ** 2))


def main():
    sizes = np.arange(1, 11, dtype=float)
    durations = np.array([3, 5, 7, 9, 11, 13, 15, 18, 21, 22], dtype=float)
    train_end, validation_end = 6, 8
    x_train, y_train = sizes[:train_end], durations[:train_end]
    x_val = sizes[train_end:validation_end]
    y_val = durations[train_end:validation_end]

    # Fit exclusively on training rows, including the refitted ablation.
    models = {
        "mean": np.array([y_train.mean(), 0.0]),
        "linear": fit_line(x_train, y_train),
        "without_size": fit_line(np.zeros_like(x_train), y_train),
    }
    validation_scores = {}
    for name, coefficients in models.items():
        inputs = np.zeros_like(x_val) if name == "without_size" else x_val
        validation_scores[name] = mse(y_val, predict(coefficients, inputs))
        print(f"validation {name}: MSE={validation_scores[name]:.2f}")

    # Prespecified candidates; ties favor the simpler constant baseline.
    selected = min(("mean", "linear"), key=validation_scores.get)
    print(f"selected: {selected}")

    # No refitting or selection uses these final test labels.
    x_test, y_test = sizes[validation_end:], durations[validation_end:]
    for name in dict.fromkeys(("mean", selected)):
        score = mse(y_test, predict(models[name], x_test))
        print(f"test {name}: MSE={score:.2f}")


if __name__ == "__main__":
    main()
```

实际运行验证输出如下：

```text
validation mean: MSE=74.50
validation linear: MSE=0.50
validation without_size: MSE=74.50
selected: linear
test mean: MSE=182.50
test linear: MSE=2.50
```

消融变体仅作诊断用途，候选选型只在常量基线与完整线性模型之间进行；两者都保持“仅用训练集拟合”的状态进入终测。代码采用确定性求解器和固定输入，因此不需要随机种子。不同数值库的浮点系数可能有极微小差异，展示误差均四舍五入至两位小数。

<div class="table-scroll" role="region" aria-label="验证集结果与冻结模型的最终测试对比" tabindex="0">

| 变体 | 验证集预测 | 验证集 MSE（min²） | 最终测试 MSE（min²） |
| --- | --- | ---: | ---: |
| 训练集均值基线 | 8, 8 | 74.50 | 182.50 |
| 线性预测器 | 15, 17 | 0.50 | 2.50 |
| 移除规模特征并重训 | 8, 8 | 74.50 | 未评估 |

</div>

## 解读分数差距，但不要过度外推

把误差放在同一批终测样本上逐条配对比较。基线的平方误差是 `[169, 196]`，选定线性模型的是 `[4, 1]`，配对改进量为：

```math
d_i=(y_i-\widehat y_i^{\mathrm{base}})^2
    -(y_i-\widehat y_i^{\mathrm{candidate}})^2,
\qquad
\overline d=\frac{165+195}{2}=180\;\mathrm{min}^2.
```

每个 `d_i` 在同一条样本上比较两份预测，正值表示候选方案占优，均值恰好等于 `182.5−2.5`。配对比较可以避免把“测试集本身难易不同”误当成模型性能差距，但它绝不能把两条合成样本变成未来构建的代表。

这组训练数据本身严格落在一条直线上，而测试集的规模超出了训练范围，外推效果好完全是构造使然。真实构建耗时还会受到执行机型号、缓存命中状态和队列争抢影响。认可该特征的价值之前，必须在相关任务类型和后续时间窗口上做全面验证；来自同一个代码仓的关联构建也不能当成评估新代码仓的独立证据。

面对带有随机性的训练过程，应当在同一组允许的数据切分上用事先声明的一组随机种子重复运行，并汇报全部结果或其分布。要把数据切分的随机性与模型训练的随机性区分开：复用同一个种子可以复现单次运行，却量不出波动幅度；而且相同的种子在不同算法里未必对应相同的随机操作序列。[scikit-learn 随机性控制指南](https://scikit-learn.org/stable/common_pitfalls.html#controlling-randomness)梳理了这些差异。如果要报告置信区间，它必须符合独立抽样单元和抽样设计，光靠改变训练随机种子捕捉不到数据抽样本身的不确定性。

候选方案落败时，先排查误差样本、特征可用性和预处理细节，再考虑堆算力；候选方案胜出时，还要检查薄弱分片表现和运行成本。一旦对着终测结果反复回头改设计，终测集就退化成了开发集，要给新结论重新准备独立证据。此外，离线对比同样证明不了把预测展示给用户就能改善业务结果，线上随机对照实验需要各自独立的分组、埋点与安全设计。在医疗或其他高风险场景中，预测结果接入决策之前，必须有领域专用的外部验证以及具备资质的人工监督。

## 参考资料

- [Scikit-learn: DummyRegressor](https://scikit-learn.org/stable/modules/generated/sklearn.dummy.DummyRegressor.html)：回归任务的常量参照策略。
- [Scikit-learn: Choosing a scoring function](https://scikit-learn.org/stable/modules/model_evaluation.html#which-scoring-function-should-i-use)：让评分函数与预测目标保持一致。
- [Google: Rules of Machine Learning](https://developers.google.com/machine-learning/guides/rules-of-ml)：简单初始系统与工程管控实践。
- [NumPy: numpy.linalg.lstsq](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)：最小二乘求解与非唯一解的处理方式。
- [Scikit-learn: Controlling randomness](https://scikit-learn.org/stable/common_pitfalls.html#controlling-randomness)：估计器随机性与数据切分随机性的区分。

## 要点总结

- 基线赋予误差分数以参照意义；评估替换价值时，务必把现有实用方案纳入对比。
- 冻结与对比目标相匹配的评估样本、信息边界、度量指标与资源预算。
- 重新训练的特征消融，衡量的是该组件在既定流程下的净贡献。
- 在隔绝终测反馈的前提下完成拟合与选型，再把冻结后的预测放到同一批终测样本上配对比较。
- 即便测出正向提升，上线前仍需评估不确定性、核查运行约束并在目标使用场景中拿实测证据。

## 练习

1. 一条现有规则在两条终测样本（真实标签 `[21, 22]`）上预测 `[20, 23]`。计算它的 MSE 并与选定的线性模型对比；这会改变哪一项上线宣称？
2. 保留已拟合的系数 `[1, 2]`，只在推理阶段把规模特征替换为 0。计算此时的验证 MSE，并解释为什么它与重新训练后的消融结果不同。
3. 某团队跑了 20 个随机种子、只公布了最好的一次成绩，看完终测误差后又回头改了特征。请指出两处问题，并各给出一种修复办法。

## 参考思路

1. 现有规则的 MSE 为 `(1²+(−1)²)/2 = 1`，在这两条样本上优于线性模型的 `2.5`。线性模型虽然胜过常量均值基线，却没有证明相对现有规则具备替换价值；当然，区区两条测试样本依然不足以定夺生产决策。
2. 推理期置零后预测变为 `[1, 1]`，验证 MSE 为 `(14²+17²)/2 = 242.5`。只在推理期改动保留了原来的截距 1；而去掉规模特征重新训练会学出截距 8，得到 `74.5`。两种操作检验的是完全不同的问题。
3. 只挑最好种子汇报掩盖了训练波动：应事先声明重复实验规程，按固定选型策略汇报全部结果或其分布。依据终测误差修改特征破坏了终测集独立性：应将这批样本降级记作开发证据，并把修改后冻结的新流程放到全新的独立留出集上评估。
