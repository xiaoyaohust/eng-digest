---
title: "训练、推理与部署"
description: "追踪一个拟合好的邮件分类器从训练数据走向带版本发布的全过程，理清预测、评估与部署的边界。"
lang: zh-CN
socialTitle: "训练、推理与部署"
socialDescription: "从拟合模型、守住输入契约到灰度发布与回滚，串起实验与线上服务之间的检查。"
draft: false
---

在一个假想的邮件服务里，团队拟合出一个分类器：当邮件中命中可疑词的次数达到 2 时，标记为垃圾邮件。离线实验产出了预期预测，可一经发布，线上应用开始放行实验里原本能拦住的邮件。原因在于上线代码对重复出现的词计数方式不同，同一封邮件送到模型面前时，输入的特征值已经变了。

拟合出的阈值原封不动地渡过了发布，变掉的是整套预测流程。要看清这种区别，必须把训练、推理与部署拆开来看，同时盯紧把三者连起来的信息契约。

本节只需要大小比较、分数运算与基础 Python 函数，复用[《从规则系统到机器学习》](/ai/from-rules-to-machine-learning/)里的合成分类器，并衔接[《大语言模型与智能体》](/ai/large-language-models-and-agents/)。读完本节，你应当能够：

- 指明每个阶段接收什么、改变什么、产出什么。
- 追踪同一个拟合模型从实验进入预测服务的全过程。
- 识别不一致的预处理，并将预测质量与服务健康区分开来。
- 说明发布、监控或回滚一个模型各自需要哪些证据。

## 三项职责各异的活动

**训练（training）**利用数据与目标函数选定模型参数。参数是模型内部可供学习过程调整的数值。我们的分类器只有一个参数，即词数阈值；神经网络则可能拥有组织在向量与矩阵里的海量参数。训练算法各不相同，在这个极小示例里，逐一尝试候选阈值就够了。

**推理（inference）**把模型应用到输入上算出输出，例如垃圾邮件标签、预计送达时间或生成的词元。在本节采用的常规固定模型设定中，推理不会修改已学习的参数。应用依然可能更新对话历史、缓存或请求计数器，但这些更新的目的与学习模型参数截然不同。

**部署（deployment）**让选定的模型及配套软件在目标应用中可用，涵盖打包、加载、兼容性校验、资源配置，以及决定哪些请求走该版本。部署目标既可以是服务端、定时批处理作业，也可以是终端设备，HTTP 接口只是众多可能形态之一。

<div class="table-scroll" role="region" aria-label="训练、推理与部署的职责对比" tabindex="0">

| 活动 | 主要输入 | 改变什么 | 主要产出 |
| --- | --- | --- | --- |
| 训练 | 训练样本、模型族、目标函数 | 学得的参数 | 拟合好的模型与实验记录 |
| 推理 | 兼容输入与已加载模型 | 单次请求计算及可选应用状态 | 预测结果或生成输出 |
| 部署 | 选定模型、依赖、输入契约、发布策略 | 应用对外可用的版本 | 经校验、可承接流量的发布版本 |

</div>

这三项活动在时间上可以重叠：一个工作节点在训练明天的候选版本，另一个节点同时在线上服务今天的版本。评估同样用到推理：在留出样本上算出预测，再同标签比对。单纯算出这些预测本身不会拟合模型；但如果依据评估结果回头去挑参数或模型，这些样本就成了开发过程的一部分，不能再充当未接触过的最终测试。

## 追踪拟合出的阈值

设标量 `x` 为非负整数词数，`t` 为整数阈值，`ŷ_t(x)` 为预测标签（1 表示垃圾邮件，0 表示正常邮件）：

```math
\hat{y}_t(x)=\mathbf{1}[x\geq t],
\qquad
L(t)=\frac{1}{n}\sum_{i=1}^{n}\mathbf{1}[\hat{y}_t(x_i)\ne y_i].
```

示性函数在条件成立时取 1，否则取 0。这里 `n` 是训练邮件总数，`x_i` 是第 `i` 封邮件的词数，`y_i` 是其参考标签，标量损失 `L(t)` 为错分比例。全部量都是标量，不涉及向量或矩阵运算；我们暂且赋予两类错误同等权重，并要求训练集非空。

沿用六封合成训练样本：词数 `0, 1, 2, 3, 4, 5`，标签 `0, 0, 1, 1, 0, 1`。原有阈值 3 犯错 2 次；阈值 2 预测 `0, 0, 1, 1, 1, 1`，只错判了词数为 4 的那封正常邮件。因此其训练损失为 `1/6`（约 `0.167`），低于基线的 `2/6`（约 `0.333`）。

检查阈值 0 到 6 可以确证 2 是这批样本上的唯一最小值。但这是针对指定训练集和模型族的陈述，不构成对未来准确率的保证；真实垃圾邮件分类还依赖这个单一词数所丢失的大量信息。

到了推理阶段，一封词数为 3 的新邮件通过比较 `3 >= 2` 得到标签 1，计算过程不需要它的参考标签。如果事后收到用户反馈，可以送入独立受控的评估或下一次训练流程；若每次请求后都自动改参数，就进入了在线学习范式，随之需要额外的校验与恢复保障。

```mermaid
flowchart TB
    Examples["带标签训练样本"] --> Fit["拟合候选参数"]
    Fit --> Candidate["候选模型"]
    Candidate --> Evaluate["在留出样本上推理<br/>并与标签比对"]
    Evaluate --> Gate{"满足发布标准？"}
    Gate -->|否| Revise["基于开发数据<br/>修订实验"]
    Gate -->|是| Bundle["带版本的模型与输入契约"]
    Bundle --> Load["部署加载并校验版本"]
    Load --> Serve["在应用中提供推理"]
    Input["新的兼容输入"] --> Serve
    Serve --> Output["预测结果与模型版本"]
```

*图 1。评估在选定发布版本之前就用到了预测。测试结果应独立于开发选择，线上反馈则经由明确流程进入后续实验。*

## 守住输入特征的语义

**模型制品（model artifact）**是重建拟合模型所需的持久化表示。单靠一个阈值数字，根本说不清该如何处理原始邮件。完整发布还必须标明特征定义、标签含义、预测代码与所需软件依赖；这些既可以打进同一个包，也可以通过带版本的清单文件指向兼容组件。

在本例中，假定词表固定，且特征定义是在指定分词和大小写归一化后统计命中词的总出现次数：同一个词出现三次就计 3。如果线上服务改成了统计命中词的去重个数，同一个重复词就只计 1。两种实现返回的都是整数，单做类型检查根本发现不了这处分歧。

给特征定义分配版本号（例如 `flagged-count-v1`），携带不同标识的请求必须直接拒绝或路由到兼容模型。版本号能抓住声明不一致，但证明不了上游生产者真的按定义实现了逻辑；因此还需要共享预处理代码，并用已知精确词数的原始邮件样本跑回归测试。

任何从样本里学出来的预处理同样带有拟合状态。例如从训练文本里学出的词表必须在推理时原样保留；在评估或线上数据上重新构建词表会改变输入表示，而在留出数据上拟合预处理则会污染评估结果。[scikit-learn 关于不一致预处理与数据泄漏的指南](https://scikit-learn.org/stable/common_pitfalls.html)详细阐明了这些边界。

## 复现拟合、加载与预测

下面这段 Python 3.9+ 程序仅使用标准库，不下载文件、无需凭证、无第三方依赖，也不读写隐藏文件。内存里的 JSON 字符串代表持久化制品，服务类只是进程内模拟，不启动网络服务器，也不向本网站部署任何东西。训练函数接收非空的“词数-标签”二元组列表，在损失相同时选择更小的阈值。

实验在另外四封合成邮件（词数 `1, 2, 2, 4`，标签 `0, 1, 0, 1`）上对比基线阈值 3 与拟合候选。两者各错 1 封，因此候选模型更低的训练损失在这批留出样本上并没有带来提升。这段极小检查演示的是发布决策的输入项，并不构成上线依据。

```python
import json
from dataclasses import asdict, dataclass


FEATURE_VERSION = "flagged-count-v1"


@dataclass(frozen=True)
class Model:
    model_version: str
    feature_version: str
    threshold: int


def fit_model(examples, model_version):
    if not examples:
        raise ValueError("Training examples must be nonempty")
    if any(type(x) is not int or x < 0 or type(y) is not int
           or y not in (0, 1) for x, y in examples):
        raise ValueError("Expected nonnegative integer counts and binary labels")

    # These bounded toy counts permit exhaustive threshold search.
    candidates = range(max(x for x, _ in examples) + 2)
    threshold = min(candidates, key=lambda t: (
        sum(int(x >= t) != y for x, y in examples), t
    ))
    return Model(model_version, FEATURE_VERSION, threshold)


class EmailService:
    def __init__(self, artifact):
        # Load the locally produced bundle; never execute artifact contents.
        model = Model(**json.loads(artifact))
        if (not isinstance(model.model_version, str) or not model.model_version
                or model.feature_version != FEATURE_VERSION
                or type(model.threshold) is not int or model.threshold < 0):
            raise ValueError("Incompatible model artifact")
        self.model = model

    def predict(self, request):
        if not isinstance(request, dict) or set(request) != {"flagged_count", "feature_version"}:
            raise ValueError("Unexpected request fields")
        if request["feature_version"] != self.model.feature_version:
            raise ValueError("Incompatible feature version")
        count = request["flagged_count"]
        if type(count) is not int or count < 0:
            raise ValueError("Expected a nonnegative integer count")
        return {
            "model_version": self.model.model_version,
            "prediction": int(count >= self.model.threshold),
        }


def main():
    training = [(0, 0), (1, 0), (2, 1), (3, 1), (4, 0), (5, 1)]
    held_out = [(1, 0), (2, 1), (2, 0), (4, 1)]
    model = fit_model(training, "email-v1")
    mistakes = sum(int(x >= model.threshold) != y for x, y in training)
    print(f"threshold={model.threshold}, training mistakes={mistakes}/{len(training)}")

    # Compare both fixed candidates using the same held-out examples.
    baseline_errors = sum(int(x >= 3) != y for x, y in held_out)
    candidate_errors = sum(int(x >= model.threshold) != y for x, y in held_out)
    total = len(held_out)
    print(f"held-out mistakes: baseline={baseline_errors}/{total}, "
          f"candidate={candidate_errors}/{total}")

    # The serving object reconstructs the model from its serialized artifact.
    artifact = json.dumps(asdict(model))
    service = EmailService(artifact)
    before = asdict(service.model)
    result = service.predict({"flagged_count": 3, "feature_version": FEATURE_VERSION})
    print("served:", result)
    assert asdict(service.model) == before

    # A different input contract must not silently reach this model.
    try:
        service.predict({"flagged_count": 3, "feature_version": "distinct-count-v2"})
    except ValueError:
        print("mismatched features: rejected")
    else:
        raise AssertionError("The incompatible request was accepted")


if __name__ == "__main__":
    main()
```

验证输出为：

```text
threshold=2, training mistakes=1/6
held-out mistakes: baseline=1/4, candidate=1/4
served: {'model_version': 'email-v1', 'prediction': 1}
mismatched features: rejected
```

训练负责选定阈值，序列化保存选定值与版本号，加载过程重建服务对象，预测则不消耗任何标签或训练样本，断言确认这次请求没有改动模型字段。本示例并未实现制品签名认证、并发控制、持久化存储或发布审批流。

## 发布就绪同样涵盖外围软件

生产工作进程在接流量之前，应该先加载指定版本、核对支持的输入输出，并跑通代表性预测。进程启动成功并不代表它已经就绪，它可能还在加载权重或等待依赖。**就绪检查（readiness check）**回答的正是它现在能不能承接预期工作。

上线假想的新版本时，保留正在正常运转的旧版本同时检验候选版。**金丝雀发布（canary release）**按预设验收标准把有限流量切给新版本；版本号让每次输出都可归因；**回滚（rollback）**则把路由切回此前经过验证的版本。[TensorFlow Serving 的架构](https://www.tensorflow.org/tfx/serving/architecture)展示了加载模型版本与管理可用性的具体工程范例。

```mermaid
sequenceDiagram
    participant Operator as 运维人员
    participant Router as 流量路由
    participant Old as 已就绪版本 v1
    participant New as 候选版本 v2
    Operator->>New: 加载制品并运行就绪检查
    New-->>Operator: 已就绪，可接选定流量
    Operator->>Router: 向 v2 切入有限流量
    Router->>New: 转发带版本归因的请求
    New-->>Router: 返回预测结果
    alt 发布标准持续满足
        Operator->>Router: 逐步扩大流量比例
    else 检测到指标退化
        Operator->>Router: 新请求恢复路由至 v1
        Router->>Old: 下一条请求
        Old-->>Router: 返回预测结果
    end
```

*图 2。这是一条示意性的发布流程。同时驻留两个版本可能需要额外内存；切换后续请求的路由既不能撤销已经发生的动作，也不能立刻取消所有在途请求。*

一条昂贵的输入可能占住工作进程、拖慢其他请求；批处理能提高吞吐，同时增加等待延迟；端侧本地部署省去了预测网络往返，却带来设备资源和版本更新约束。具体架构应当对照真实工作负载测量与可接受延迟来选，这里的阈值示例不提供硬件性能基准。

## 把服务健康与预测行为分开检查

运维监控记录报错、响应耗时、资源占用以及所用的模型版本。但一个响应飞快、可用性拉满的服务，照样可能把邮件判得一塌糊涂。检验预测质量需要有代表性的线上结果和恰当标签，而这些标签常常延迟到达，甚至对部分用户根本缺失。当两类错误代价不等时，必须把误拦正常邮件与漏放垃圾邮件分开追踪。

拿同一批原始邮件测试样本同时跑实验管道和线上服务管道：如果算出的特征值都不一致，连模型准确率都还轮不到讨论，先修预处理。哪怕两端实现完全一致，线上输入分布变化也会暴露过时假设。Google 的[《机器学习规则》](https://developers.google.com/machine-learning/guides/rules-of-ml#training-serving_skew)深入讨论了共享预处理、服务侧特征记录以及监控训练-服务偏差。采集反馈时也要守住隐私边界，无充分理由不要长期留存原始邮件正文。

用验证集做开发选择，为独立评估留好最终测试集；反复看着测试集结果改候选模型，会把测试集变成开发数据。在高风险应用里，发布标准还必须包含领域验证、合格专业审查以及清晰的人工介入通道，部署跑通本身绝不证明这些要求已经达标。

到了神经网络，运行时里又多出一道容易混淆的边界：PyTorch 的 `model.eval()` 会切换 dropout 等在训练与评估期行为不同的层，但它**不会**关闭梯度记录，关闭梯度需要另用 `no_grad()` 或 `inference_mode()`，详见 [PyTorch 自动求导文档](https://docs.pytorch.org/docs/stable/notes/autograd.html#evaluation-mode-nn-module-eval)。普通推理代码同样省略了更新参数的优化器步进。

对语言模型而言，拉长上下文或缓存中间计算结果可以在权重冻结的情况下改变后续输出；微调（fine-tuning）则是通过另一轮训练改变参数。无论是部署新的模型检查点还是新的预处理逻辑，哪怕对外接口纹丝未动，也必须重新评估由此产生的应用行为。

## 参考资料

- [scikit-learn：常见陷阱与推荐实践](https://scikit-learn.org/stable/common_pitfalls.html)：预处理一致性，以及把拟合与留出评估隔离开。
- [TensorFlow Serving：架构](https://www.tensorflow.org/tfx/serving/architecture)：带版本模型、加载、就绪与可用性策略。
- [Google：机器学习规则](https://developers.google.com/machine-learning/guides/rules-of-ml#training-serving_skew)：离线实验行为与线上服务行为之间的偏差。
- [PyTorch：自动求导机制](https://docs.pytorch.org/docs/stable/notes/autograd.html#evaluation-mode-nn-module-eval)：评估模式与梯度记录分别由不同开关控制。

## 核心要点

- 训练在给定目标下选定参数；固定模型推理把参数应用到兼容输入上。
- 评估结合了推理与参考结果，并按职责把数据同拟合、选择过程隔离开。
- 可部署版本除了学得的参数值，还必须标明预处理、标签含义、预测代码与软件依赖。
- 就绪检查、灰度发布、监控与回滚应对的是训练计算之外的线上故障。
- 服务可用性与延迟需要一套证据，预测质量与可接受错误代价需要另一套独立证据。

## 练习

1. 一封邮件在 `flagged-count-v1` 下的可疑词数为 2。分别计算阈值 2 和基线阈值 3 的预测结果。如果其参考标签为 0，哪个预测出错了？观察到这个标签后，线上服务是否需要立刻修改阈值？
2. 训练阶段统计可疑词的全部出现次数。面对一封同一个可疑词出现三次的邮件，新的线上服务改成了统计去重后的匹配词数。在阈值 2 下分别计算两者的特征值与预测结果。请提出两项能拦住这类错误的发布检查，其中一项即使上游错误地继续声明旧特征版本也依然有效。
3. 一个候选版本进程已启动，但尚未加载完模型；加载完成后延迟达标，但人工抽检样本上误拦正常邮件的比例上升了。请分别指出其中的就绪故障、独立的质量问题、回滚能恢复和不能恢复的部分，并说明为什么反复依据这份抽检样本调参会改变它的评估角色。

## 参考解答思路

1. 阈值 2 预测 1，阈值 3 预测 0。参考标签为 0 时，阈值 2 出错。此次比对不需要修改线上参数，该标签应送入受控评估或后续训练流程。
2. 统计总次数得 3、预测 1；统计去重词数得 1、预测 0。第一项检查是拒绝不兼容的特征版本标识；第二项检查是把同一批原始邮件测试夹具分别送入离线和线上特征生产者并逐一比对精确数值，因为哪怕元数据版本号标错了，夹具比对仍能抓出差异。
3. 模型和必需依赖加载完成前，不应让该工作进程接入流量。延迟达标时假阳性上升属于独立的预测质量问题，需结合抽样不确定性与受影响用户群体对照预设发布标准判断。回滚能把后续请求切回已验证旧版本，但撤不回已经执行的动作，也不保证旧模型仍贴合变化后的分布。反复对着同一份抽检样本调参会使其退化为开发数据，需要新的独立评估。
