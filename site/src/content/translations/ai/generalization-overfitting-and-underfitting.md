---
title: "泛化、过拟合与欠拟合"
description: "在同一组合成构建数据上拟合三个模型，对照训练误差和验证误差，理解误差差距能说明什么。"
socialTitle: "泛化、过拟合与欠拟合"
socialDescription: "同一批构建数据拟合出三条曲线，比较它们对新任务的预测。"
lang: zh-CN
draft: false
---

一个持续集成服务想在构建任务提交时估计它需要多久。团队用九条历史构建记录拟合预测模型。一个模型能通过每个已经记录的耗时点。另一个在这九条记录上有些误差，却能更准确地预测相同条件下的新任务。差别出现在训练点之间，前一个模型跟随了那些未必会在新任务中重现的波动。

[假设空间、损失函数与经验风险](/zh/ai/hypothesis-spaces-loss-functions-and-empirical-risk/)用平均训练代价比较告警规则。本节沿用构建的例子，将输出改为以分钟计的构建耗时。阅读前只需了解平均值、平方误差和基本的矩阵乘法。读完后，你应该能做到三件事。

- 区分模型的总体风险与它在有限训练样本或验证样本上的误差。
- 解释为什么增加模型灵活度可以降低训练误差，却可能让新任务的预测变差。
- 用受控对比判断拟合不理想时，该增加灵活度、降低灵活度，还是检查评估方案。

## 先确定要预测哪些新任务

**泛化**描述一个已拟合的预测器，在指定目标总体的新样例上表现如何。设 `D` 为目标分布，它同时描述提交时可获得的信息和最终构建耗时。`X` 是标量输入，`Y` 是标量耗时，`ĥ` 是用某个训练样本拟合出的预测器。采用平方损失时，模型的**总体风险**为

```math
R_D(\widehat h)=\mathbb E_{(X,Y)\sim D}\big[(Y-\widehat h(X))^2\big].
```

这里的期望对未来的输入和耗时组合取平均，每种情况的权重由它在 `D` 中出现的频率决定。风险的单位是分钟平方。如果模型下个月上线，评估数据需要能代表下个月的运行条件。若同一仓库内的构建彼此相关，随机按行划分可能把同一任务的不同版本放到两边。按时间划分可以检验对后续时段的预测，按仓库划分可以检验对新仓库的迁移。选哪种划分，取决于上线时要回答哪个问题。

对包含 `n_A > 0` 行的样本 `A`，可计算**均方误差**，即 MSE。

```math
\widehat R_A(\widehat h)=\frac{1}{n_A}\sum_{i=1}^{n_A}
\big(y_i-\widehat h(x_i)\big)^2,\qquad
\widehat G=\widehat R_V(\widehat h)-\widehat R_S(\widehat h).
```

`S` 是训练样本，`V` 是独立留出的验证样本，`Ĝ` 是同一已拟合模型在两者上的观测误差差距。样本 `A` 的真实耗时和预测耗时都是长度为 `n_A` 的向量。两者逐元素相减得到残差，再平方并取平均。两分钟的残差会贡献四分钟平方，因此少数大误差也可能拉高均值。总体风险是期望，训练误差和验证误差则各是一次样本平均。

如果 `V` 能代表 `D`，且与拟合数据独立，它的 MSE 可以估计一个固定候选模型的风险。从多个候选中挑验证 MSE 最小的那个，就已经用 `V` 做了选择。随后应使用保留到最后的测试集，为选出的模型提供一份独立估计。验证样本恰好比较容易时，观测到的差距甚至可以为负。需要把两项误差的水平和数据划分一起看。 [《An Introduction to Statistical Learning》第 2 章](https://www.statlearning.com/s/ISLRSeventhPrinting.pdf#page=42)、[scikit-learn 的模型评估指南](https://scikit-learn.org/stable/modules/cross_validation.html)

## 区分可以预测的规律与随机波动

设一个**合成工作负载**的归一化负载 `x` 在 `-1` 到 `1` 之间，零表示这个范围的中点。负载上升时，平均耗时增长得越来越快。任务之间的独立波动形成随机误差 `ε`，给定负载时均值为零，标准差为 `0.4` 分钟。模拟中的均值函数 `m` 和实际耗时为

```math
m(x)=10+8x+3x^2,\qquad Y=m(X)+\varepsilon.
```

在 `x = 0` 时，平均耗时是十分钟，每次构建的耗时仍有波动。固定已经拟合好的模型，把 `Y = m(x) + ε` 代入该输入处的平方误差。

```math
\begin{aligned}
\mathbb E[(Y-\widehat h(x))^2\mid X=x]
&=(m(x)-\widehat h(x))^2
 +2(m(x)-\widehat h(x))\mathbb E[\varepsilon\mid X=x]
 +\mathbb E[\varepsilon^2\mid X=x]\\
&=(m(x)-\widehat h(x))^2+0.16 .
\end{aligned}
```

各项都是标量，额外的 `0.16` 是噪声方差，单位是分钟平方。根据均值为零的假设，中间的交叉项消失。在 `x = 0` 时固定预测 11 分钟，期望平方误差为 `(10 − 11)² + 0.16 = 1.16`。预测十分钟能消除与均值的偏差，任务之间的波动仍带来 `0.16` 的误差。在真实构建服务里，均值和噪声方差都未知。增加提交时就能获得的输入，有时能解释一部分目前看起来随机的波动。

## 只改变模型的灵活度

用一次多项式作为直线基准，二次多项式作为中间候选，八次多项式作为最灵活的候选。三者使用相同的输入、训练记录和平方损失。次数不超过 `d` 的多项式可以写成

```math
h_d(x;\boldsymbol\beta)=\sum_{j=0}^{d}\beta_jx^j,\qquad
\Phi_{ij}=x_i^j,\quad j=0,\ldots,d.
```

系数向量 `β` 的长度为 `d + 1`。对 `n` 个输入，设计矩阵 `Φ` 的形状是 `n × (d + 1)`，每行从常数项 `x⁰ = 1` 开始。将 `Φ` 乘以 `β` 得到每一行的预测耗时。最小二乘法使残差平方和最小，再除以固定的训练样本量，最优系数保持不变。

高次模型把新增的系数设为零，就能表示低次模型能表示的所有函数。因此，在相同的训练记录上精确求最优解时，允许更高次数只会让最小训练 MSE 保持不变或降低。验证记录没有参与这一步求解，无法据此排列验证误差的高低。本例中，八次多项式有九个系数，训练输入恰好有九个且互不相同。在精确算术下，这个系统有唯一的插值解。因为九个带噪声的耗时值决定了全部系数，曲线可能在观测点之间明显偏离总体均值。

<figure>
  <div class="figure-scroll" role="region" aria-label="三种多项式拟合曲线对照" tabindex="0" style="overflow-x: auto;">
    <a href="/images/ai/generalization/polynomial-fits-zh.webp" title="查看原尺寸图片"><img src="/images/ai/generalization/polynomial-fits-zh.webp" width="1760" height="864" style="min-width: 640px;" alt="三个面板使用相同坐标轴。直线无法反映曲率，二次曲线紧贴总体均值，八次曲线在训练观测点之间明显波动。" loading="lazy" decoding="async" /></a>
  </div>
  <figcaption>图 1。直线无法反映模拟均值的弯曲，二次曲线与均值接近。八次曲线通过观测点，在观测点之间却明显偏离。因为数据是合成的，代表真实均值的虚线可以画出来。</figcaption>
</figure>

## 在新构建上运行对比

程序使用 Python 和 NumPy。训练负载是九个不同的等距值。验证和测试负载分别从同一区间均匀抽取，并由同一个响应模型生成相互独立的噪声。把负载保持在同一区间，使本实验专门考察已观测范围内的预测。每个候选模型使用相同的训练和验证标签。特征的各次幂直接从输入生成，没有需要拟合的预处理步骤。 [NumPy 多项式特征列文档](https://numpy.org/doc/stable/reference/generated/numpy.vander.html)、[NumPy 最小二乘文档](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)

程序在验证集上为固定的几个候选模型打分，选出验证 MSE 最小的模型，最后只在独立测试样本上评估一次这个模型。八次模型的训练矩阵是 `9 × 9`，系数向量有九个元素，对应的验证矩阵是 `120 × 9`。计算 MSE 时，把系数向量广播到矩阵的每一行，逐行求和得到的预测值与矩阵乘向量相同。

```python
import numpy as np


def mean_duration(x):
    return 10.0 + 8.0 * x + 3.0 * x**2


def design(x, degree):
    return np.vander(x, N=degree + 1, increasing=True)


def mse(matrix, coefficients, labels):
    predictions = np.sum(matrix * coefficients, axis=1)
    return np.mean((predictions - labels)**2)


def run():
    rng = np.random.default_rng(18)
    x_train = np.linspace(-1.0, 1.0, 9)
    y_train = mean_duration(x_train) + rng.normal(0.0, 0.4, x_train.size)
    x_val = rng.uniform(-1.0, 1.0, 120)
    y_val = mean_duration(x_val) + rng.normal(0.0, 0.4, x_val.size)

    # Fix the candidates and use the same two samples for every comparison.
    degrees = (1, 2, 8)
    coefficients, validation = {}, {}
    print("degree  train_MSE  validation_MSE")
    for degree in degrees:
        train_matrix = design(x_train, degree)
        beta, _, rank, _ = np.linalg.lstsq(train_matrix, y_train, rcond=None)
        assert rank == degree + 1
        coefficients[degree] = beta
        train_error = mse(train_matrix, beta, y_train)
        validation[degree] = mse(design(x_val, degree), beta, y_val)
        print(f"{degree:>6}  {train_error:>9.3f}  {validation[degree]:>14.3f}")

    # The independent test sample scores only the chosen fitted model.
    chosen = min(degrees, key=validation.get)
    x_test = rng.uniform(-1.0, 1.0, 400)
    y_test = mean_duration(x_test) + rng.normal(0.0, 0.4, x_test.size)
    test_error = mse(design(x_test, chosen), coefficients[chosen], y_test)
    print(f"selected_degree={chosen}, test_MSE={test_error:.3f}")


if __name__ == "__main__":
    run()
```

运行程序得到以下结果。显示的零经过了四舍五入，插值模型仍有浮点精度范围内的残差。

```text
degree  train_MSE  validation_MSE
     1      1.275           1.293
     2      0.130           0.244
     8      0.000           1.553
selected_degree=2, test_MSE=0.215
```

<figure>
  <a href="/images/ai/generalization/training-validation-error-zh.webp" title="查看原尺寸图片"><img src="/images/ai/generalization/training-validation-error-zh.webp" width="1600" height="848" alt="按次数对比训练和验证均方误差。二次模型的验证误差最低，为 0.244。八次模型训练误差接近零，验证误差为 1.553。" loading="lazy" decoding="async" /></a>
  <figcaption>图 2。二次模型在这次实验中的验证 MSE 最低。测试 MSE 为 0.215，是选定模型之后才计算的。</figcaption>
</figure>

直线出现了**欠拟合**。它无法表示已知的曲率，训练误差和验证误差都比二次模型高。八次模型在本次样本上出现了**过拟合**。它通过贴近观测标签里的噪声降低训练误差，在验证数据上的预测却变差了。它的观测泛化差距约为 `1.553` 分钟平方。二次模型也在用九个带噪声的观测值估计系数，所以仍可能偏离总体均值。换一组噪声、改变输入覆盖范围或换一个目标总体，模型的排名也可能变化。

## 改模型前先排查差距从哪里来

训练和验证误差都高，可能是模型空间限制太多、目标值测量不准、输入缺失，也可能是优化没做好。先在同一划分上与简单基准比较，并按负载区间检查残差。如果简单模型在几个负载区间里反复出现系统性误差，就试用能表达缺失形状的输入特征或函数族。如果两个输入相同的构建经常耗时不同，应该先看提交时是否遗漏了队列深度、缓存状态等信息，再决定要不要加更多多项式项。

训练误差很低、验证误差却高得多，是一个需要排查的信号。检查数据划分是否对应上线场景、标签测量方式是否一致、需要放在同一组的任务是否被拆开。如果这个现象在多组有代表性的划分中重复出现，可以比较简单模型、加入抑制过大系数的惩罚项，或者在曲线波动最大的地方补采训练样本。本例可以多测负载区间的两端，看看明显的起伏会不会重复。更好的覆盖可以改善已评估范围内的判断。负载超出这个范围时，模型在做外推，需要单独收集证据。

用验证集比较这些改动。先确定操作流程和候选模型，再使用保留的测试集。记下数据划分、候选次数和选择规则，以便下一次复核时区分模型改了什么、实验条件又改了什么。

## 本节要点

- 总体风险针对指定工作负载。训练、验证和测试 MSE 分别回答不同的评估问题。
- 在同一数据上精确拟合相互包含的模型空间时，增加灵活度不会提高最小训练误差，新数据误差仍可能升高。
- 诊断需要结合两项误差的绝对水平、差距和残差形态。拟合很差的模型也可能只有很小的误差差距。
- 比较候选模型时固定评估条件，为最终选定的流程单独保留测试数据。

## 练习

1. 训练残差是 `1、−1、0` 分钟，验证残差是 `2、−2、1` 分钟。求两项 MSE 及观测到的差距，并说明只凭这个结果能对过拟合判断到什么程度。
2. 同事在相同数据上用同一种无正则化平方损失拟合二次和三次模型，算出的三次模型训练 MSE 更高。在判断泛化表现之前，先提出两项具体检查。
3. 一个队列耗时模型随机按行划分时看起来不错，却在集中发布的一周低估了长构建。设计一种验证集划分，并提出一个残差对比，帮助决定是否需要改模型。

## 答案提示

1. 训练 MSE 为 `2/3`，验证 MSE 为 `3`，差距为 `7/3` 分钟平方。两边各只有三条记录，抽样波动和条件差异都可能解释这个结果。先核对划分，再用合适的独立数据复验。
2. 先确认打分使用完全相同的数据行、标签和损失。再检查三次模型包含二次模型的所有项，并确实在数值容差内求到了最小值。把三次项的系数设为零，就能还原二次模型。
3. 用较早的构建训练，用后续的发布期验证，并把相关的重试任务保留在同一数据分区。在可比的队列负载下，对比平时和发布期的带符号残差。如果规律只在发布期出现，应检查输入条件变化或遗漏的工作负载特征，再决定是否增加拟合的灵活度。

## 参考资料

- 模型灵活度变化时的训练和测试误差。 [James、Witten、Hastie 和 Tibshirani，《An Introduction to Statistical Learning》第 2 章](https://www.statlearning.com/s/ISLRSeventhPrinting.pdf#page=42)
- 验证、最终测试、分组划分和时间划分。 [scikit-learn，交叉验证与模型表现评估](https://scikit-learn.org/stable/modules/cross_validation.html)
- 本节计算示例中的两项数值操作。 [NumPy 多项式特征生成](https://numpy.org/doc/stable/reference/generated/numpy.vander.html)、[NumPy 最小二乘](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)
