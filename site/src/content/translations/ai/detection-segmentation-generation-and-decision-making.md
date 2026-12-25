---
title: "检测、分割、生成与决策"
description: "沿着一次包裹巡检，从边界框和像素掩码走到报告草稿与许可动作，配套可复现的重叠度指标与期望损失核算。"
socialTitle: "检测、分割、生成与决策"
socialDescription: "定位目标、标出受损区域、起草报告并权衡动作，把这四种截然不同的输出拆开看清。"
lang: zh-CN
draft: false
---

一个包裹巡检工位收到了一张照片。应用需要定位包裹、标出可见破损、起草巡检报告，并建议放行、暂扣还是交由人工复核。一份文笔通顺的报告证明不了破损在哪儿；一个精准的包裹外框也证明不了里面的货品完好无损。每一项需求都有各自独立的输出形式和验证证据。

本文承接[分类、回归、排序与聚类](/ai/classification-regression-ranking-and-clustering/)，只需具备模型输出与应用动作的区别、基础分数运算以及 0 到 1 之间的概率概念。读完本文，你应该能够：

- 区分目标检测、语义分割、实例分割与内容生成。
- 计算边界框或像素掩码的重叠度，并说出该指标漏掉了什么。
- 用显式的结果概率与损失表比较许可动作。
- 设计一套工作流，让生成文本始终可追溯到证据，且无权直接授权任何动作。

## 明确四种截然不同的输出

**目标检测**（object detection）负责识别图像里有哪些目标以及它们的位置。典型输出为每个检出的目标附带类别、边界框（bounding box）和置信分数。一张照片里可能没有目标、有一个目标，也可能有好几个目标，因此输出条目的数量是可变的。检测通常把类别预测和坐标预测合在一起；单给整张图打一个类别标签，提供不了任何位置信息。

**图像分割**（segmentation）在像素粒度上刻画区域。在语义分割（semantic segmentation）中，每个像素都会被分到一个类别，例如背景、包裹表面或可见破损。实例分割（instance segmentation）还会进一步区分单个物体，让紧挨着的两个包裹拥有各自独立的身份。[TorchVision 目标检测教程](https://docs.pytorch.org/tutorials/intermediate/torchvision_tutorial.html)演示了边界框和单物体掩码的用法，[TensorFlow 图像分割教程](https://www.tensorflow.org/tutorials/images/segmentation)则讲解了像素级类别分配。

**生成**（generation）产出具体内容，例如一份报告、一张图片或一段音频。在这个巡检应用里，它根据图像观测结果与给定记录起草报告草稿。**决策**（decision-making）则在既定目标和约束下挑选动作，它可以依托预测结果、显式规则、最优化方法或学到的策略。系统并不是只要做了“选动作”，就一定需要上强化学习。

<div class="table-scroll" role="region" aria-label="包裹巡检的四类输出及其评估边界" tabindex="0">

| 任务类型 | 在本应用中的输出 | 参考真相或检查项 | 尚未消除的不确定性 |
| --- | --- | --- | --- |
| 检测 | 包裹边界框、类别与分数 | 标注目标与匹配规则 | 边界框说明不了内部货品状况 |
| 分割 | 标记为可见破损的像素 | 像素级标注与边界检查 | 可见受损面积不等于破损严重程度 |
| 生成 | 关联证据的报告草稿 | 事实一致性、必填字段与复核检查 | 措辞自然仍可能夹带毫无依据的断语 |
| 决策 | 放行、暂扣或复核建议 | 结果代价、操作限制与实际运营表现 | 动作带来的实际效果需要单独验证 |

</div>

## 目标检测需要坐标约定与匹配规则

设图像高为 `H`、宽为 `W`，包含三个颜色通道，其数组形状可表示为 `H × W × 3`。我们用四个数 `(x_min, y_min, x_max, y_max)` 表示一个边界框，其中水平坐标 `x` 与垂直坐标 `y` 均以左上角为原点。这里采用左闭右开（half-open）边界约定：左边缘和上边缘包含在框内，右边缘和下边缘不包含在框内。因此面积直接等于宽乘以高，两个维度都不需要额外加 1。

如果有 `N` 个检出目标，边界框数组形状为 `N × 4`，类别数组与分数数组长度各为 `N`。图像经过缩放或裁剪后，坐标必须同步变换。坐标约定一旦错位，即便类别全都判对，每个预测位置依然会整体跑偏。

对于两个区域 `A` 和 `B`，**交并比**（intersection over union，简称 IoU）把二者的公共面积与合并面积相除：

```math
\mathrm{IoU}(A,B)=\frac{|A\cap B|}{|A\cup B|}
=\frac{|A\cap B|}{|A|+|B|-|A\cap B|}.
```

竖线对边界框表示面积，对像素掩码表示前景像素数。只要并集为正，IoU 就是一个介于 0 和 1 之间的标量：1 表示两个区域完全重合，互不相交则为 0。并集为空时，需要事先明确汇报约定。

假设一张合成的 `6 × 8` 图像里，包裹的参考边界框为 `(2, 1, 6, 5)`，给定的预测框为 `(3, 1, 7, 5)`。两者面积均为 `4 × 4 = 16`。交集宽为 3、高为 4，面积为 12；并集面积为 `16 + 16 − 12 = 20`，因此边界框 IoU 为 `12/20 = 0.60`。

这只评估了一对给定的框。面对多目标检测，还必须规定类别一致条件、分数过滤阈值以及与参考目标的一对一匹配规则，重复框选和漏检目标都必须正确计入惩罚。单凭一对框拿到不错的 IoU，既推不出检测精确率和召回率，也代表不了整批图片的表现。

## 图像分割改变了预测的基本单元

接着看同一张图片里用来标出“可见破损”的独立参考掩码（mask）。这份掩码标记的是破损区域，而非整个包裹。二值掩码形状为 `H × W`，1 表示被标记的像素，0 表示背景。包含 `C` 个类别的语义分割模型通常会先输出形状为 `H × W × C` 的分数张量，再从中选出类别；不同框架对轴的排列顺序也可能不同。

采用从 0 开始的行列索引 `(y, x)`。参考破损像素为 `(1,2), (1,3), (2,2), (2,3), (3,3), (4,3)`，给定预测标记的像素为 `(1,3), (1,4), (2,3), (2,4), (3,3), (4,3)`。两份掩码各含 6 个前景像素，其中 4 个重合，并集共有 `6 + 6 − 4 = 8` 个像素，因此破损掩码 IoU 为 `4/8 = 0.50`。

<div class="table-scroll" role="region" aria-label="参考掩码、预测掩码与重叠区域对比" tabindex="0">

<img src="/ai/parcel-inspection-masks.svg" alt="三张六行八列网格对比了参考破损像素、预测破损像素，以及其中四个重合像素、两个漏检像素和两个多检像素。" width="960" height="330" loading="lazy" style="min-width: 720px;" />

</div>

*图 1. 行号向下递增，列号向右递增。最右侧网格将重合前景与漏检、多检区域区分开，其余像素均为共同背景。在窄屏设备上可横向滚动以对比三张面板。*

整张图共有 40 个共同背景像素和 4 个重合前景像素，因此像素准确率高达 `44/48 = 91.7%`，哪怕前景预测错了一半。一个永远只预测背景的傻瓜基线，都能轻松拿到 `42/48 = 87.5%`。背景占主导，正是像素准确率会掩盖小片破损区域错误的原因。评估时必须按类别查看重叠度与边缘贴合度，并写清楚如何排除未知或未标注像素。

当参考和预测都是全背景掩码时，下文代码把未定义的 IoU 返回为 `None`，同时照常汇报像素准确率。其他评测体系可能采用不同约定，但在跨图片汇总平均分之前必须把口径写明；悄悄给空前景塞进满分，会彻底改变平均值的含义。

此外，这里的图像像素并没有绑定固定物理尺度。标出 6 个像素既换算不出多少平方厘米的受损面积，也推不出严重破损的概率。要得出这些量，还需要额外的标定测量、定义和验证。

## 生成产出的草稿必须经过证据核验

条件生成器（conditional generator）依据提供的上下文产出内容。自回归文本模型根据上下文和此前生成的 token，逐个预测下一个 token（文本片段）。解码策略负责决定如何挑选下一个 token，例如选得分最高的候选项，或按概率采样。[Transformers 生成策略指南](https://huggingface.co/docs/transformers/en/generation_strategies)介绍了这些选择方式。更换解码策略会改变文字表述，但它绝不可能凭空补出缺失的巡检测量值。

在本应用中，传给生成器的输入可以包含图像编号、预测区域、模型版本以及经批准的状态字段。一份示意草稿可以写成：“图像 IMG-001 存在预测的可见破损区域，等待确认。”它不应该臆测破损原因、断言内装货品已损坏，或宣称复核员已经批准放行。

评估草稿必须对照给定证据和报告规格，逐项核查编号、数字表述、不确定性措辞、遗漏项以及无根据的添油加醋。同一份事实允许有多种合格表述，因此只做字面精确匹配并不是完整测试。如果报告本身只包含结构化事实，固定模板就是非常实用的基线。

即使行文流畅通顺，生成出来的断言依然可能出错。NIST 的[生成式 AI 风险档案（Generative AI Profile）](https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-generative-artificial-intelligence)专门梳理了生成式系统的相关风险。务必保留数据溯源信息；只要一句错话可能影响重要决策，就必须引入人工复核，同时把原始证据和充裕的检查时间交给复核人员。

## 决策在许可动作范围内权衡后果

把“严重破损”定义为按约定流程需要专门检验的独立结果，并假设一套经过独立验证的评估方法为该结果给出了概率 `p`。下面的计算采用假设输入，上文的边界框 IoU 与掩码 IoU 不会推导出这个 `p`。

记无严重破损时执行动作 `a` 的损失为 `L(a,0)`，存在严重破损时的损失为 `L(a,1)`。条件期望损失（conditional expected loss）为：

```math
R(a)=(1-p)L(a,0)+pL(a,1),\qquad
a^*=\operatorname*{arg\,min}_{a\in\mathcal A}R(a).
```

所有损失值均为同一假设单位下的标量，许可动作集合 `A` 必须非空。将每种可能结果的损失乘以对应概率再相加，就得到该动作的期望损失。这种对比默认结果概率、条件损失和可选动作已经充分刻画了当前决策；一旦漏掉重要后果或者概率估计失准，最优动作就会改变。

<div class="table-scroll" role="region" aria-label="概率 0.10 时各假设包裹动作的损失与期望值" tabindex="0">

| 动作 | 无严重破损 | 存在严重破损 | p = 0.10 时的期望损失 |
| --- | ---: | ---: | ---: |
| 放行（Release） | 0 | 40 | 4.0 |
| 暂扣（Hold） | 6 | 2 | 5.6 |
| 复核（Review） | 2 | 3 | 2.1 |

</div>

复核在给定参数下的期望损失最小：`0.9 × 2 + 0.1 × 3 = 2.1`。这里的复核损失代表全部条件成本，既包括人工处理耗时，也包含残余误判，并没有假定复核员百发百中。这些数字只是示意偏好，既不是实测运营成本，也不代表任何场景下都该选复核。

处理容量、强制查验规定与操作权限共同限定了哪些动作被允许执行；期望损失再低，也不能绕过这些硬性限制。[NIST AI 风险管理框架核心内容（AI RMF Core）](https://airc.nist.gov/airmf-resources/airmf/5-sec-core/)讨论了预期用途、边界限制与人工监督。对于安全攸关的检验场景，上线前必须由具备资质的领域专家验证结果定义、可接受误差以及人工职责。

```mermaid
flowchart LR
    Analysis["图像<br/>分析"] --> Evidence["结构化<br/>证据"]
    Evidence --> Policy["决策策略与<br/>人工复核"]
    Evidence --> Draft["报告<br/>草稿"]
    Policy --> Draft
```

*图 2. 报告可以转述结构化证据和已获批准的状态，但决策流程绝不从生成文本里读取指令。原始图像与评估记录始终向复核人员开放。*

## 复现重叠度与决策损失的计算

下面这段 Python 3.9+ 代码需要 NumPy 1.24 及以上版本（`pip install numpy`）。它不下载模型或数据，也不需要凭证，只对给定的区域和损失表做算术核算，既不训练模型，也不生成报告，也不触发任何包裹动作。

```python
import numpy as np


def box_iou(first, second):
    boxes = np.asarray([first, second], dtype=float)
    if (boxes.shape != (2, 4) or not np.isfinite(boxes).all()
            or np.any(boxes[:, 2:] <= boxes[:, :2])):
        raise ValueError("Expected finite positive-area xyxy boxes")
    overlap = np.maximum(0, np.minimum(boxes[0, 2:], boxes[1, 2:])
                         - np.maximum(boxes[0, :2], boxes[1, :2]))
    intersection = np.prod(overlap)
    areas = np.prod(boxes[:, 2:] - boxes[:, :2], axis=1)
    return float(intersection / (areas.sum() - intersection))


def mask_scores(reference, prediction):
    reference, prediction = np.asarray(reference), np.asarray(prediction)
    if (reference.ndim != 2 or reference.size == 0
            or reference.shape != prediction.shape
            or not np.isin(reference, [0, 1]).all()
            or not np.isin(prediction, [0, 1]).all()):
        raise ValueError("Expected matching nonempty binary image masks")
    reference, prediction = reference.astype(bool), prediction.astype(bool)
    intersection = np.logical_and(reference, prediction).sum()
    union = np.logical_or(reference, prediction).sum()
    iou = float(intersection / union) if union else None
    return iou, float(np.mean(reference == prediction))


def expected_losses(probabilities, costs):
    probabilities = np.asarray(probabilities, dtype=float)
    costs = np.asarray(costs, dtype=float)
    if (probabilities.ndim != 1 or probabilities.size == 0
            or not np.isfinite(probabilities).all() or np.any(probabilities < 0)
            or not np.isclose(probabilities.sum(), 1, rtol=0, atol=1e-12)
            or costs.ndim != 2 or costs.shape[0] == 0
            or costs.shape[1] != probabilities.size
            or not np.isfinite(costs).all() or np.any(costs < 0)):
        raise ValueError("Expected a probability vector and nonnegative action-by-state costs")
    return costs @ probabilities


def main():
    height, width = 6, 8
    reference = np.zeros((height, width), dtype=bool)
    prediction = np.zeros_like(reference)
    for row, col in [(1, 2), (1, 3), (2, 2), (2, 3), (3, 3), (4, 3)]:
        reference[row, col] = True
    for row, col in [(1, 3), (1, 4), (2, 3), (2, 4), (3, 3), (4, 3)]:
        prediction[row, col] = True
    iou, accuracy = mask_scores(reference, prediction)
    print(f"parcel box IoU: {box_iou([2, 1, 6, 5], [3, 1, 7, 5]):.2f}")
    print(f"damage-mask IoU: {iou:.2f}")
    print(f"pixel accuracy: {accuracy:.1%}")
    print(f"always-background accuracy: {np.mean(~reference):.1%}")

    actions = ["release", "hold", "review"]
    costs = np.array([[0, 40], [6, 2], [2, 3]], dtype=float)
    p = 0.10  # Hypothetical severe-damage probability, independent of the IoUs.
    losses = expected_losses([1 - p, p], costs)
    for action, loss in zip(actions, losses):
        print(f"{action} expected loss: {loss:.1f}")
    print("recommendation: " + actions[int(losses.argmin())])


if __name__ == "__main__":
    main()
```

验证输出如下：

```text
parcel box IoU: 0.60
damage-mask IoU: 0.50
pixel accuracy: 91.7%
always-background accuracy: 87.5%
release expected loss: 4.0
hold expected loss: 5.6
review expected loss: 2.1
recommendation: review
```

通用期望损失函数接收长度为 `S` 的状态概率向量，以及针对 `M` 个许可动作的 `M × S` 损失矩阵，矩阵每一行对应一个动作在各状态下的损失。上例包含两种状态和三种动作。当多个动作的期望损失并列最小时，`argmin` 会挑出给定顺序里的第一个动作；真实策略必须显式规定平局处理规则。

## 验证串联起来的完整流程

感知模块要对照独立标注来评测，报告草稿要对照给定证据来核查。划分数据时要把同一包裹的关联视角归到同一侧，避免评估集里出现与训练图几乎一模一样的照片。还要覆盖弱光、遮挡、空工位、评估缺失以及未见过的破损类型，并记录图像变换参数和模型版本，确保下游能正确解析坐标。

每个环节都要同步度量误差与运营结果，包括复核工作量和决策延迟，并与恰当的基线（如人工巡检、固定报告模板）比较。当上游结果本身不确定时，生成文案必须保留这份不确定性；评估不可用时应触发明确回退，绝不凭空编造概率。在开启任何自动对外动作之前，必须在目标运行条件下完成端到端流程验证。

## 参考资料

- [PyTorch: TorchVision Object Detection Finetuning Tutorial](https://docs.pytorch.org/tutorials/intermediate/torchvision_tutorial.html)：边界框、类别标签与实例掩码。
- [TensorFlow: Image segmentation](https://www.tensorflow.org/tutorials/images/segmentation)：像素级类别分配与不均衡区域处理。
- [Hugging Face Transformers: Generation strategies](https://huggingface.co/docs/transformers/en/generation_strategies)：文本生成阶段的 token 选择策略。
- [NIST: Generative Artificial Intelligence Profile](https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-generative-artificial-intelligence)：生成式系统的风险与评估要点。
- [NIST: AI RMF Core](https://airc.nist.gov/airmf-resources/airmf/5-sec-core/)：使用语境、能力边界与人工监督。

## 要点总结

- 检测负责定位目标，分割负责刻画像素级区域或独立目标轮廓。
- 边界框重叠度、前景掩码重叠度与像素准确率度量的是预测结果的不同侧面。
- 生成草稿必须对照给定证据做事实核验，绝不能用来授权业务动作。
- 决策需要同时具备结果概率、后果损失和许可动作集合。
- 既要验证各个独立组件的输出，也要验证串联后的整套流程，包括缺失数据回退与人工复核环节。

## 练习

1. 保持包裹参考框不变，将预测框移至 `(4, 1, 8, 5)`。计算新的交集面积、并集面积和 IoU，并说明为什么这项边界框计算决定不了可见破损掩码的准确度。
2. 对文中 6 像素的参考破损掩码给出全背景预测，计算破损 IoU 与像素准确率。再写出当参考和预测都只有背景时代码会返回什么，并解释为什么必须把约定写清楚。
3. 沿用文中的损失表，分别在严重破损概率为 0.02 和 0.90 时比较三种动作的期望损失。此外，如果生成草稿多写了一句“已批准放行”，但系统里并无已授权决策记录，请写出期望损失对应的建议动作，并说明应用该如何处理这句话。

## 参考思路

1. 交集宽 2、高 4，面积为 8；并集面积为 `16 + 16 − 8 = 24`，IoU 为 `8/24 = 1/3`。边界框描述的是整个包裹的位置，而破损掩码拥有各自独立的参考像素和预测输出。
2. 前景交集为 0、并集为 6，因此破损 IoU 为 0；48 个像素里答对 42 个，像素准确率为 87.5%。当参考与预测前景皆为空时，函数返回 `(None, 1.0)`。在此约定下前景 IoU 无定义，跨图求平均时必须明确规定剔除或替代规则。
3. 当 `p = 0.02` 时，放行、暂扣、复核的期望损失依次为 `0.8、5.92、2.02`，放行最小；当 `p = 0.90` 时，依次为 `36、2.4、2.9`，暂扣最小。这些建议仍须服从授权与运行规则。对于那句无依据的放行宣称，系统应直接拦截或标记异常：生成报告无权创建已授权的放行记录。
