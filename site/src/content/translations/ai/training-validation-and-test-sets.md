---
title: "训练集、验证集与测试集"
description: "为参数拟合、模型选择与最终评估划定独立的数据职责，并复现一组不让测试结果反过来影响决策流程的小实验。"
socialTitle: "训练集、验证集与测试集"
socialDescription: "在训练集上拟合，在验证集上挑方案，再把冻结后的完整流程拿到独立测试集上检验。"
lang: zh-CN
draft: false
---

一个团队想预测软件构建需要多长时间。他们在历史构建记录上拟合了一个模型，就在同一批记录上算误差，随即宣布预测精度已经精确到分钟。这个结果对下一次构建说明不了什么：模型在调整自身参数时早已看过了这批答案。另一个团队则对着一份号称独立的测试集反复试了几十套配置，最后挑出最好的一次报分。他们的最终成绩同样失真，因为测试集的答案已经参与了筛选过程。

一份靠谱的评估必须划出清晰的信息边界。训练集、验证集与测试集把不同职责分派给彼此隔离的数据，防止参数拟合和方案筛选悄悄耗掉留给最终验收的证据。

本文开启 **建立良好的实验习惯（Building Good Experimental Habits）** 系列，承接[从模糊需求到可验证 AI 任务的案例研究](/ai/from-a-vague-request-to-a-verifiable-task/)。阅读本文只需要了解输入、标签、预测误差以及基础算术，文中的算例会自行引入一个微型数值模型。读完本文，你应该能够：

- 说清楚哪些决定属于训练阶段，哪些属于验证阶段，哪些属于最终测试阶段。
- 挑出与目标总体和预测时点相匹配的切分方式。
- 防止预处理和模型选择从留出证据中偷偷学到信息。
- 复现一份完整对比实验，并准确说出测试结果能证明什么、不能证明什么。

## 动手拟合之前，先分清三种数据职责

**训练集**（training set）用来拟合模型学出来的数值，即参数（parameter）。对构建耗时预测器而言，参数可以是平均耗时，也可以是对工作量估值的偏移修正；标签是实际观测到的构建时长。拟合过程就是利用这些标签确定参数取值。

**验证集**（validation set）用来在多个候选流程之间做选择，包括挑选模型家族、增删特征、设定决策阈值、确定训练轮数，以及调整任何在参数拟合之外固定的配置。这类配置通常称为**超参数**（hyperparameter）。即便优化器从未直接读取验证集，验证集标签依然通过这些人为选择影响了最终系统。

**测试集**（test set）用来对“完全没看过测试答案就已敲定”的最终流程做一次独立评估。它给出的估计值只在对应抽样条件、任务定义和评估指标下有意义，既证明不了系统一定安全、对用户有用，也保证不了换到无关负载时依然准确。

<div class="table-scroll" role="region" aria-label="训练、验证与测试数据的各自职责" tabindex="0">

| 数据角色 | 本实验规程允许的用途 | 需要警惕的误用 |
| --- | --- | --- |
| 训练集 | 拟合模型参数与带参数的预处理 | 把训练误差当成未来准确度的证据来汇报 |
| 验证集 | 对比候选流程并挑选配置 | 把反复试错里挑出的最好分数当成独立最终成绩 |
| 测试集 | 评估已经冻结的完整流程 | 看完测试结果后再回头改配置，却仍宣称新分数是独立评估 |

</div>

[Google 数据集划分指南](https://developers.google.com/machine-learning/crash-course/overfitting/dividing-datasets)说明了这三种角色，并专门提醒不要反复偷看测试集。验证集同样会被过度消费：在验证集上穷举大量方案，很可能挑出一个只是碰巧迎合这几条样本的流程。务必完整记录对比过程，并保留独立的最终验证证据。

```mermaid
flowchart LR
    Train["训练集：<br/>拟合参数"] --> Validate["验证集：<br/>选择流程"]
    Validate --> Freeze["冻结完整<br/>决策流程"]
    Freeze --> Test["测试集：<br/>汇报结果"]
```

*图 1. 箭头表示决策的先后顺序。数据行始终留在各自的集合中，并不会顺着箭头流向下一阶段。*

## 按照你真正要做的预测来切分数据

当样本之间足够独立、且评估总体与未来线上流量一致时，随机切分可以是合理选择。在分类任务中保持各类别比例一致，称为分层抽样（stratification），能避免稀有标签被切空。但随机切分和分层抽样都拦不住重复记录、同一客户关联数据或未来信息跨过边界。

既然目标是预测未来提交的构建耗时，按时间顺序切分回答的才是更切题的问题：这套流程在紧接着的下一个运营周期里表现如何？全部训练标签必须在验证决策开始之前就已经产生，验证标签也必须在最终选型与测试预测之前全部就绪。遇到构建耗时很长或标签延迟回传时，光按提交时间排序远远不够。

同一次构建的反复重试、近乎重复的日志，或者源自同一事故的多条记录，会让名义上分开的数据集彼此依赖。只要目标问题要求隔离，就把关联记录打包归到同一侧。预测老客户和预测从未见过的新客户，需要的是两种不同的验证证据；很多场景下需要同时做分组切分与时间切分，并对横跨截止线的分组制定明确规则。

并不存在什么万能切分比例能自动造出可信实验。集合大小既要撑得住参数拟合，又要为关键场景和误差类型留出足够多的评估样本。小样本算出的分数不确定性很大；稀有但后果严重的故障，往往还需要在常规评估之外做专项排查。[scikit-learn 交叉验证指南](https://scikit-learn.org/stable/modules/cross_validation.html)系统介绍了分组切分、时间序列切分与重复划分等评估方法。

## 把学出来的预处理关在边界之内

**数据泄漏**（data leakage）指原本不该被看到的信息渗入了开发或评估过程。它不仅会通过标签渗入，也会通过特征构造和特征筛选渗入。比如，在切分数据之前就把全体样本拿来算均值做标准化，留出集输入就已经悄悄影响了本该只从训练集学出来的变换。

归一化统计量、缺失值填充值、特征筛选以及其他任何依赖数据拟合的预处理，都必须在训练集上完成拟合，再原封不动地应用到验证集和测试集输入上。像“把秒换算成分钟”这种事先定死的变换不依赖样本统计量，就没有泄漏风险。划分界线很清晰：这一步到底有没有从数据里学东西。

[scikit-learn 常见陷阱指南](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)讲解了这套隔离原则以及如何用流水线（pipeline）守住边界。但流水线救不了本身就包含事后信息的特征，例如最终根因或预测时点之后才记录的时长。必须逐一核查每个字段何时可用，连同事后修正与入库延迟一起算清。

## 完整算一遍数值对比

来看按时间顺序排列的 10 条合成独立构建记录。输入 `x` 是在构建提交时即可获取的工作量（以假设工作单位计），标签 `y` 是实际耗时（分钟）。假定训练标签在验证开始前全部就绪，验证标签在测试开始前全部就绪。前几条数据故意造得非常规整，是为了让算术过程一目了然，它们不提供关于真实构建系统的任何实证结论。

<div class="table-scroll" role="region" aria-label="带固定时间切分的合成构建数据" tabindex="0">

| 构建 | 工作量 x | 耗时（分钟）y | 分配角色 |
| --- | ---: | ---: | --- |
| B1 | 1 | 3 | 训练集 |
| B2 | 2 | 5 | 训练集 |
| B3 | 3 | 7 | 训练集 |
| B4 | 4 | 9 | 训练集 |
| B5 | 5 | 11 | 训练集 |
| B6 | 6 | 13 | 训练集 |
| B7 | 7 | 15 | 验证集 |
| B8 | 8 | 18 | 验证集 |
| B9 | 9 | 21 | 测试集 |
| B10 | 10 | 22 | 测试集 |

</div>

在查看任何对比结果之前，先声明两套候选流程：一个常量基线，以及一个基于工作量的预测器。两者都写作 `prediction = a × x + b`，本演示把候选斜率固定为 `a = 0` 和 `a = 2`。在这里，斜率扮演的是模型选择配置；其他回归流程也可以直接从训练集学习斜率，字段归属取决于拟合规程。偏移量 `b` 则通过对训练残差（实测耗时减去斜率给出的初始估值）取平均来拟合：

```math
b_a=\frac{1}{n_{\mathrm{train}}}
\sum_{i\in\mathrm{train}}(y_i-a x_i),
\qquad \widehat y=a x+b_a.
```

每个单个量都是标量：斜率单位是“分钟/工作单位”，偏移量单位是“分钟”。加上训练残差均值后，修正后的训练集平均残差恰好为零。这定义了我们的拟合规则，并不声称它对所有评估指标都是最优解。

当斜率为 0 时，6 个残差就是标签本身，因此 `b_0 = (3 + 5 + 7 + 9 + 11 + 13)/6 = 8`，基线永远预测 8 分钟。当斜率为 2 时，每条训练记录的残差都是 1 分钟，因此 `b_2 = 1`，预测器变为 `2x + 1`。

随后在验证集上用**平均绝对误差**（mean absolute error，简称 MAE）对比两套拟合好的流程：

```math
\operatorname{MAE}(S)=\frac{1}{|S|}
\sum_{i\in S}|y_i-\widehat y_i|.
```

`S` 为非空评估集，`|S|` 为其中的构建数。MAE 取绝对误差的平均，单位是分钟。它对每次构建一视同仁，并没有区分低估耗时与高估耗时的不同业务代价。若评估集为空，MAE 无定义。

在验证集上，基线预测 `[8, 8]`，对照实测 `[15, 18]`，MAE 为 `(7 + 10)/2 = 8.5` 分钟。工作量预测器预测 `[15, 17]`，MAE 为 `(0 + 1)/2 = 0.5` 分钟。我们依据事先声明的验证指标选出后者；决定选型的是验证集 MAE，而不是它在训练集上拿到零误差。

按本次实验规程，直接冻结选出的流程，不做重训。在测试集上它预测 `[19, 21]`，对照实测 `[21, 22]`，测试 MAE 为 `(2 + 1)/2 = 1.5` 分钟。它和验证 MAE 不同，因为评估的是完全不同的一批样本；而区区两条测试案例，既撑不起对未来精度的精确论断，单靠它们本身也解释不了这 1 分钟的差值。

## 用代码复现这条信息边界

下面这段 Python 3.9+ 代码需要 NumPy（可通过 `python -m pip install numpy` 安装），不需要下载数据、凭证或隐含文件。代码只在训练数组上拟合偏移量，只依据验证误差做选择，最后只把选出的那一套流程放到测试标签上评估。所有数字均为合成值，打印输出已通过实际运行验证。

```python
import numpy as np


def fit_candidates(train_x, train_y, slopes):
    x = np.asarray(train_x, dtype=float)
    y = np.asarray(train_y, dtype=float)
    a = np.asarray(slopes, dtype=float)
    if (x.ndim != 1 or y.shape != x.shape or x.size == 0
            or not np.isfinite(x).all() or not np.isfinite(y).all()):
        raise ValueError("Expected matching nonempty finite training vectors")
    if a.ndim != 1 or a.size == 0 or not np.isfinite(a).all():
        raise ValueError("Expected a nonempty finite vector of candidate slopes")
    return [(float(slope), float(np.mean(y - slope * x))) for slope in a]


def mean_absolute_error(actual, predicted):
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if (actual.ndim != 1 or actual.size == 0 or predicted.shape != actual.shape
            or not np.isfinite(actual).all() or not np.isfinite(predicted).all()):
        raise ValueError("Expected matching nonempty finite evaluation vectors")
    return float(np.mean(np.abs(actual - predicted)))


def main():
    x = np.arange(1, 11, dtype=float)
    y = np.array([3, 5, 7, 9, 11, 13, 15, 18, 21, 22], dtype=float)
    train_end, validation_end = 6, 8
    train_x, train_y = x[:train_end], y[:train_end]
    validation_x, validation_y = x[train_end:validation_end], y[train_end:validation_end]
    models = fit_candidates(train_x, train_y, slopes=[0.0, 2.0])
    validation_errors = []
    for slope, offset in models:
        train_error = mean_absolute_error(train_y, slope * train_x + offset)
        validation_error = mean_absolute_error(validation_y, slope * validation_x + offset)
        validation_errors.append(validation_error)
        print(f"slope={slope:.1f}, offset={offset:.1f}: "
              f"train MAE={train_error:.3f}, validation MAE={validation_error:.3f}")
    # Ties retain the first candidate, a rule fixed before test evaluation.
    selected = min(range(len(models)), key=lambda index: validation_errors[index])
    slope, offset = models[selected]
    print(f"selected slope={slope:.1f}, offset={offset:.1f}")
    test_x, test_y = x[validation_end:], y[validation_end:]
    predictions = slope * test_x + offset
    print(f"test predictions: {predictions.tolist()}")
    print(f"test MAE={mean_absolute_error(test_y, predictions):.3f} minutes")


if __name__ == "__main__":
    main()
```

验证输出如下：

```text
slope=0.0, offset=8.0: train MAE=3.000, validation MAE=8.500
slope=2.0, offset=1.0: train MAE=0.000, validation MAE=0.500
selected slope=2.0, offset=1.0
test predictions: [19.0, 21.0]
test MAE=1.500 minutes
```

训练向量形状为 `(6,)`，验证向量和测试向量形状各为 `(2,)`。两个候选偏移量均由同一批训练观测独立拟合而成，本例无需缩放或其他学习型预处理。虽然为了方便复现，整份微型数据在代码里都肉眼可见，但选型路径从未读过测试误差。真实实验里，必须通过流程与权限控制把同一道隔离落到实处。

## 评估结果出来之后，下一步该怎么走

如果在拆封测试集之前就已经明文规定“选定流程后，用训练集加验证集重新拟合一次”，那么合并重训可以是合理做法：此时必须只在合并后的开发数据上重新拟合预处理与参数，再用最终产物去跑测试集。上文示例刻意保留了仅用训练集拟合的版本，它汇报的分数对应的也就是那个版本，不代表后来合并重训过的模型。

如果测试表现令人失望，照实记录并展开排查。一旦测试证据指导你做出了修改，这份测试集就已经变成了开发过程的一部分；若要提出新的最终结论，必须换一份新的独立测试证据。记下第一次测试成绩并不会阻碍迭代，它只是让后续结论与实际决策路径保持诚实一致。

交叉验证（cross-validation）把开发数据反复轮换为拟合折与验证折，再汇总结果。每一折里带参数的变换都必须严守本折边界。交叉验证有助于充分使用有限数据，但对着交叉验证分数反复调参本质上依然是在做选择，分组约束与时间顺序限制也照样适用。嵌套评估（nested evaluation）是一种把“选择过程”和“评估过程”拆开的办法，具体机制留待后续展开。

实验记录中应保存稳定的样本编号、划分归属、数据源版本、特征定义、代码与依赖版本以及最终选定的流程。随机种子能帮你复现一次随机切分，却没法把互相依赖的样本变成独立样本，也去不掉未来信息。在面向重要业务上线前，还要补齐领域评审、细分群体评估、运行期检查和线上监控；留出集分数估计的，归根结底只是特定数据条件下的某一项观测表现。

## 参考资料

- [Google: Datasets: Dividing the original dataset](https://developers.google.com/machine-learning/crash-course/overfitting/dividing-datasets)：训练集、验证集与测试集的职责，以及反复查阅测试集的风险。
- [scikit-learn: Common pitfalls](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)：仅在训练集上拟合预处理以防范数据泄漏。
- [scikit-learn: Cross-validation](https://scikit-learn.org/stable/modules/cross_validation.html)：验证策略、分组与时间切分以及嵌套评估。

## 要点总结

- 在训练集上拟合学出来的参数，用验证集对比并挑选流程。
- 在查看测试结果之前，先冻结整套评估流程。
- 切分边界必须贴合未来使用方式、关联记录归属以及标签可用时点。
- 把所有学习型预处理关在训练边界之内，再原样应用到留出集输入。
- 保留首次测试结果；一旦测试结果引导了后续改动，就必须重新获取独立测试证据。

## 练习

1. 重新核算工作量预测器的验证 MAE 和测试 MAE。接着假设测试前已经声明“选定后用训练集加验证集重新拟合”：保持斜率为 2，用全部 8 条开发构建算出新的偏移量及新的测试 MAE，并说明两个测试分数各自描述的是哪一份模型产物。
2. 某份数据集里，每起事故对应 3 次重试、包含一个事后最终根因字段，且标签在提交一天后才回传。请为“预测后续独立事故”设计一套切分与输入策略，并解释为什么单靠固定随机种子解决不了这些问题。
3. 某团队在全量数据上算出了缺失值均值，用测试 MAE 对比了 40 套配置，并只汇报了最好的那次测试分数。请指出两处独立违规，并说明新的评估应该如何组织。

## 参考思路

1. 原始验证 MAE 为 `(0 + 1)/2 = 0.5` 分钟，测试 MAE 为 `(2 + 1)/2 = 1.5` 分钟。按预先声明合并重训时，前 7 条开发记录的残差都是 1，B8 的残差是 2，因此新偏移量为 `9/8 = 1.125`；测试预测变为 `[19.125, 21.125]`，新测试 MAE 为 `(1.875 + 0.875)/2 = 1.375` 分钟。前者刻画的是仅训练集拟合的模型，后者刻画的是合并开发集重训的模型；但不能在看完测试结果后才倒推选择重训方案。
2. 同一事故的 3 次重试必须归入同一分组，同时按贴合后续事故预测的时间边界划分数据集，并对跨边界分组作出明确处理。输入只允许包含预测时点可用字段，剔除事后最终根因；拟合与选型前需确认标签已按时就绪，并还原预测时点的原始数据状态。随机种子只能复现某次随机划分，修复不了样本依赖和时序错误。
3. 两处违规分别是：预处理统计量偷用了留出集信息；测试结果直接参与了模型选型。正确做法是在训练集上拟合缺失值统计量，借助验证集或合适的交叉验证对比候选配置，冻结完整流程后再用全新的独立测试集评估；旧测试集已经渗入开发流程，不能再充当未受污染的最终对照。
