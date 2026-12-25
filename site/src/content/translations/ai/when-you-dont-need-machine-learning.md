---
title: "什么时候不需要机器学习"
description: "辨别更适合用规则、查询、搜索、优化或人工复核解决的任务，并在引入模型之前先算清证据与运行成本。"
socialTitle: "什么时候不需要机器学习"
socialDescription: "先锚定所需决策，测试更简单的基线，再把误差、维护与缺失信息一并算进账里。"
lang: zh-CN
draft: false
---

一个平台团队想把失败的构建自动路由给对应的研发团队，有人提议拿历史故障消息训练一个分类器。但构建系统本身就会输出组件标识，归属注册表里也记录着每个组件当前的负责团队。路由需求很简单：通知当前负责人。读取组件标识并查注册表，本身就已经直接实现了需求。

反过来，分类器很可能预测出历史上常见的负责人，却漏掉昨天刚刚完成的归属交接。在动手建模之前，必须先说清楚：模型究竟要消除哪一块不确定性，以及为什么直接实现满足不了要求。

本文承接[检测、分割、生成与决策](/ai/detection-segmentation-generation-and-decision-making/)，只需具备预测与应用动作的区分、基础分数运算以及对比基线的概念。读完本文，你应该能够：

- 识别那些靠显式规则或现有记录就能直接实现的需求。
- 区分权威规则与经验启发式规则。
- 在统一误差成本与运行约束下，将模型与更简单的替代方案放在一起对比。
- 明确将来什么证据出现时才值得引入机器学习。

## 区分已规定的答案与未知的结果

机器学习从数据中估计变量之间的关系。当这些关系能帮应用产出原本无法可靠确定的输出时，它才派得上用场。归属查询属于完全不同的结构：注册表本身就定义了路由任务的正确答案。历史样本固然可以用来发现注册表里的缺漏或提出修改建议，但过去的分派记录绝不能取代当前的归属规定。

**权威规则**（authoritative rule）规定系统在给定输入下必须怎样表现；**启发式规则**（heuristic）则是因为看起来管用而挑出来的实用经验，比如“先查耗时最长的构建”。查表行为可以对照规格书逐条验证，而启发式规则需要证据证明它确实改善了目标结果。代码本身是确定性的，并不自动保证它对业务有用。

Google 的[机器学习法则（Rules of Machine Learning）](https://developers.google.com/machine-learning/guides/rules-of-ml)指出，产品完全可以先不带机器学习上线，并从启发式方法起步；其[问题定义指南](https://developers.google.com/machine-learning/problem-framing/problem)也建议在押注机器学习之前，先确立业务目标与非机器学习基线。这些都是务实的工程起点；当然，不断膨胀、彼此牵扯的脆弱规则集合，日后同样可能变得难以维护。

## 让需求匹配现成的工程手段

数据库查询可以直接取出已有的事实；显式计算可以实现明确的计费或容量公式；搜索可以通过标识符或关键词召回文档；优化求解器可以在既定目标和约束下选出分派方案（尽管大规模实例依然可能消耗可观算力）；只要请求量和响应时间允许，人工复核就能稳妥处理例外情况。

<div class="table-scroll" role="region" aria-label="需求类型与训练机器学习模型的替代方案" tabindex="0">

| 需求 | 优先考察的初始方案 | 重新考虑建模的理由 |
| --- | --- | --- |
| 查找组件当前负责人 | 带版本的注册表查询 | 元数据缺失，或归属本身需要排查判定 |
| 执行文档化的准入规则 | 经过测试的策略代码 | 所需事实存在不确定性，需要估计 |
| 检索已知文档 | 标识符查找或关键词搜索 | 用户请求需要超越基线的语义匹配 |
| 根据固定字段生成报告 | 带显式缺失标记的模板 | 灵活措辞或摘要能带来可度量的收益 |
| 在已知约束下分派任务 | 搜索、优化求解或调度启发式规则 | 关键输入必须预测，或求解器达不到运行目标 |
| 处理少量异常案例 | 配备人力的复核队列 | 实测工作量、延迟或误判成本足以支撑进一步自动化 |

</div>

每一种替代方案都需要测试与维护。搜索可能漏掉相关文档，模板可能照抄错误的数据库字段，人工复核员也会犯错。轻量实现只有在以可接受的总成本和风险满足需求时，才算真正有优势。

许多生产系统会把不同手段组合起来：让学到的到达时间预测去喂给常规调度器，或者让文本模型猜测故障涉及的组件，再由当前注册表决定最终负责人。务必把这两层职责划清，避免一个估计出来的字段悄悄越权变成权威策略。

## 把强制控制留在明确的执行路径里

鉴权（authorization）明确规定某个用户或服务被允许做什么。一个“此人看起来很像过去获批用户”的预测结果，本身构不成权限依据。[OWASP 鉴权速查表](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)建议默认拒绝访问，并在每一次请求上校验权限。

回到故障路由场景：可信的生产方元数据与保持更新的注册表，是必须通过工程落地的先决条件。自由格式的日志文本不能当作组件标识的可信替代品；缺少标识的记录应当进入显式的异常处理流程。生产代码还需要覆盖注册表不可用时的退化处理、归属版本留痕、重试机制以及派单权限校验。下文代码仅演示对比逻辑，不包含鉴权与实际派单。

在更完整的安全设计里，机器学习检测器可以提供一个风险信号，但它的误报、漏报和失效模式都必须经过验证。强制性的权限检查始终属于应用契约的一部分，哪怕模型不可用时也必须照常生效。

## 拆解一份故障路由规格

假设某套构建系统能够提供可信的组件标识，且经审批的注册表将 `catalog` 映射到 Catalog、`checkout` 映射到 Payments、`auth` 映射到 Identity。这项任务的目标是按系统上报的组件做路由，而不是排查故障的根本原因；涉及多个组件的故障则需要单独的归属规则。

遇到未知或缺失的组件时，必须转交人工分诊（manual triage）。人工复核是一个配有排班与追踪的显式未决状态，而不是随便猜一个负责人。下面六条记录和分类器提议均属人工构造，只用于展示对比方法，背后并没有训练或评测真实分类器。

<div class="table-scroll" role="region" aria-label="合成构建故障与归属路由提议" tabindex="0">

| 故障单 | 组件 | 注册表结果 | 给定分类器提议 | 带未知组件回退的分类器 |
| --- | --- | --- | --- | --- |
| B1 | catalog | Catalog | Catalog | Catalog |
| B2 | checkout | Payments | Payments | Payments |
| B3 | auth | Identity | Identity | Identity |
| B4 | catalog | Catalog | Payments | Payments |
| B5 | checkout | Payments | Payments | Payments |
| B6 | 缺失 | 人工分诊 | Catalog | 人工分诊 |

</div>

注册表查询把五条记录准确路由到指定负责人，并将 B6 转交人工分诊。加上同样回退逻辑的分类器虽然也转交了 B6，却把 B4 派错了部门。B4 这一次输出直接违反了归属规格，在当前要求下足以拦住上线。哪怕可以给这次失误标上一个金钱罚金，也并不意味着这种违反规格的行为就变得可以接受。

为了做算术对比，记错误自动路由数为 `E`，转交人工复核的记录数为 `R`。假设一次错误自动路由代价为 5 个假设单位，发起一次人工复核代价为 1 个单位：

```math
J=5E+R.
```

这些都是同一单位下的标量计数与代价，`J` 统计当前批次的总代价。在这份简化核算里，正确的自动路由代价为 0；复核出错、排队等待以及系统建设维护成本尚未计入，实际决策时需要单独测量。公式也没有假设人工复核就能百分之百解决每起故障。

<div class="table-scroll" role="region" aria-label="三种方案的示意路由误差与复核成本" tabindex="0">

| 方案 | 自动路由数 | 错误自动路由数 | 人工复核数 | 批次成本 |
| --- | ---: | ---: | ---: | ---: |
| 注册表查询 | 5 | 0 | 1 | 1 |
| 带回退的给定分类器 | 5 | 1 | 1 | 6 |
| 全部转人工复核 | 0 | 0 | 6 | 6 |

</div>

注册表查询在这组对比中胜出，原因在于它的输入本身已经完全决定了目标输出。这是一条带前提的规格论证：一旦元数据失真、归属表过时或任务定义改变，结论也会随之失效。同时，这六条样本并不能用来推估文本分类器在真实故障日志上的一般表现。

```mermaid
flowchart LR
    Input["可信<br/>组件标识"] --> Lookup{"注册表中<br/>有记录？"}
    Lookup -->|是| Owner["当前<br/>负责人"]
    Lookup -->|否| Review["可追踪的<br/>人工分诊"]
```

*图 1. 注册表直接给出规定负责人。元数据缺失或注册表不可用时，必须走显式失败路径；即便路由命中，后续仍需经过应用的派单权限控制。*

## 不训练模型，复现这组对比

下面这段 Python 3.9+ 程序只使用标准库，不下载数据、不需要凭证，也不会发送任何故障通知。代码用 `None` 表示转交人工复核；注册表假定已是经过校验的“非空组件标识 → 团队名”映射，鉴权与注册表维护不在本例范围内。

```python
import math


def route_incident(component, owners):
    if component is not None and (not isinstance(component, str) or not component):
        raise ValueError("Expected a nonempty component identifier or None")
    return owners.get(component) if component is not None else None


def evaluate_routes(decisions, expected, wrong_cost=5, review_cost=1):
    if not expected or len(decisions) != len(expected):
        raise ValueError("Expected matching nonempty decisions and reference lists")
    if any(value is not None and (not isinstance(value, str) or not value)
           for value in [*decisions, *expected]):
        raise ValueError("Expected team names or None")
    for cost in [wrong_cost, review_cost]:
        if type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0:
            raise ValueError("Costs must be finite nonnegative numbers")
    reviews = sum(decision is None for decision in decisions)
    wrong = sum(decision is not None and decision != target
                for decision, target in zip(decisions, expected))
    return len(decisions) - reviews, wrong, reviews, wrong_cost * wrong + review_cost * reviews


def main():
    owners = {"catalog": "Catalog", "checkout": "Payments", "auth": "Identity"}
    components = ["catalog", "checkout", "auth", "catalog", "checkout", None]
    expected = ["Catalog", "Payments", "Identity", "Catalog", "Payments", None]
    proposals = ["Catalog", "Payments", "Identity", "Payments", "Payments", "Catalog"]
    lookup = [route_incident(component, owners) for component in components]
    candidate = [proposal if component in owners else None
                 for component, proposal in zip(components, proposals)]
    for name, decisions in [("registry", lookup), ("classifier", candidate),
                            ("all review", [None] * len(components))]:
        automatic, wrong, reviews, cost = evaluate_routes(decisions, expected)
        print(f"{name}: automatic={automatic}, wrong={wrong}, reviews={reviews}, cost={cost}")
    owners["catalog"] = "Commerce"
    print("after ownership update: " + route_incident("catalog", owners))


if __name__ == "__main__":
    main()
```

验证输出如下：

```text
registry: automatic=5, wrong=0, reviews=1, cost=1
classifier: automatic=5, wrong=1, reviews=1, cost=6
all review: automatic=0, wrong=0, reviews=6, cost=6
after ownership update: Commerce
```

修改注册表后，路由结果立即更新，无需重新训练模型。这正是理想行为，因为归属本来就以获批注册表为准。如果要改成从非结构化日志里推断可能的根因，那就是另一个预测目标，必须另起一套评估方案。

## 哪怕预测更准，也要算清落地成本

再看一组独立的假设月度核算（与上面六条批次无关）。假设基线方案每笔案例的平均误差与处理损失为 0.10 单位，候选模型方案为 0.08 单位，二者单笔基础设施费用相同，但候选方案每月多出 `F = 600` 的固定运维成本。设每月业务量为 `N`，候选方案的净节省为：

```math
\Delta=N(\ell_0-\ell_1)-F.
```

其中 `ℓ_0` 与 `ℓ_1` 是同一单位下的单笔损失，`F` 是每月固定成本。当 `N = 20,000` 时，毛节省为 `20,000 × 0.02 = 400`，扣掉 600 固定成本反而净亏 200。盈亏平衡点在 `600/0.02 = 30,000` 笔/月。超过这个量级，算术上在这些假设下开始偏向候选方案，但处理容量、输出质量与强制控制依然需要单独验证。如果单笔损失差为零或为负，按这个公式算，业务量涨得再高也补不回正的固定成本。

真实对比必须把数据采集、标注、部署、监控、重训、回滚、人工复核与故障处置全部算进去。使用现成的预训练模型虽然能省去一部分开发开销，但依然少不了面向具体任务的评估与运行期管控。

## 明确什么证据足以让你改变选择

标注样本少，单凭这一点并不足以宣判机器学习不适用：预训练系统、无监督方法或换一种任务建构方式都可能帮上忙。真正务实的问题是：手头的证据是否足以支撑目标用途。只要结果定义含糊、输入不可观测或动作路径跑不通，模型再大也做不出有意义的实验。

先从量化现有方案的错误和异常入手。在合适场景下，可以用常量或多数类预测器作弱参照，例如 [scikit-learn 的 DummyClassifier](https://scikit-learn.org/stable/modules/generated/sklearn.dummy.DummyClassifier.html) 就提供了这类基准策略。它们有助于解读结果，但面向生产的正式对比，必须纳入当下最强的实用非机器学习方案。

如果把元数据补齐之后，仍留下大量非结构化故障文本需要人工研判，就应当针对这项独立的预测任务收集有代表性的样本，划出独立评估集，并按时间或组件做恰当切分。正如 [scikit-learn 常见陷阱指南](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)强调的，带参数的预处理只允许在训练集上拟合。随后在相同条件下对比成本、不确定性处理和失效表现。

只有当实测证据证明模型带来切实改进、且有团队负责长期维护时，才值得把学习组件接进系统。凡是属于规格硬性要求的部分，直接查询、策略校验与异常处理都要继续保留。在后果重大的场景里，领域专家还必须核验可接受误差与人工监督机制。

## 参考资料

- [Google: Rules of Machine Learning](https://developers.google.com/machine-learning/guides/rules-of-ml)：先不带机器学习上线，从更简单的方案起步。
- [Google: Understand the problem](https://developers.google.com/machine-learning/problem-framing/problem)：业务目标、可行动输出、数据基础与非机器学习对比。
- [OWASP: Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)：默认拒绝与逐请求权限校验。
- [scikit-learn: DummyClassifier](https://scikit-learn.org/stable/modules/generated/sklearn.dummy.DummyClassifier.html)：简单预测参考基线策略。
- [scikit-learn: Common pitfalls](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)：独立评估与预处理阶段的数据泄漏。

## 要点总结

- 当可信输入与现有记录已经能直接确定答案时，用显式规则和查询把规格落地。
- 经验启发式规则同样必须拿结果检验；确定性代码照样可能做出糟糕决策。
- 在同一套需求下，把机器学习与查询、搜索、模板、优化求解以及配备人力的人工复核放在一起比较。
- 在看预测指标的同时，算清运维成本并守住强制约束。
- 当实测故障暴露出一项有价值且可评估的预测任务时，再回头重新评估是否引入模型。

## 练习

1. 新增一条组件为 `inventory` 的故障记录（该组件不在注册表中），并假设分类器提议路由给 Catalog。写出注册表查询与带门控分类器各自的输出，连同原有六条记录一起按原成本重新计算批次成本。在自动派发新的 `inventory` 故障之前，还需要完成哪一步？
2. 在月度成本对比中，保持单笔损失 0.10 与 0.08、固定成本 600 不变，把月度案例数提高到 50,000，计算净节省。接着假设候选方案每笔案例还会额外增加 0.01 的运行成本，重新计算净节省与盈亏平衡业务量。
3. 注册表查询已经满足当前路由规格，但工程师现在希望系统对缺少组件元数据的故障给出可能的根因建议。说明这项新需求下，预测目标、对比基线、验证证据以及权限边界分别发生了什么变化。

## 参考思路

1. 两种方案都会输出人工分诊（代码中用 `None` 表示）。多出一次人工复核后，注册表查询的批次成本变为 2，带门控分类器的批次成本变为 7。在自动派发之前，必须先通过经审批的注册表更新确定 `inventory` 的当前负责人，同时常规的元数据校验与派单权限控制仍然照常生效。
2. 初始净节省为 `50,000 × 0.02 − 600 = 400`。加上每笔 0.01 的额外运行成本后，单笔净收益降为 0.01，净节省变为 `50,000 × 0.01 − 600 = −100`，盈亏平衡点升至每月 60,000 笔。这些财务核算并不能替代其他上线准入条件。
3. 新任务的目标变成了从不完整证据中推断可能的根因或组件，而不再是查询已规定的归属关系。对比基线应改为现有的日志搜索与人工分诊，并在有代表性的独立案例上收集验证证据；同时保留不确定性提示和人工复核通道。模型给出的建议本身无权修改获批注册表，也无权授权自动派单。
