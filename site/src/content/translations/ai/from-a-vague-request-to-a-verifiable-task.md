---
title: "案例研究：从模糊需求到可验证的 AI 任务"
description: "把一项排障助手提议收束为边界清晰的文档推荐任务，配齐显式证据、对比基线、权限控制与可执行的验收标准。"
socialTitle: "从模糊需求到可验证的 AI 任务"
socialDescription: "先定好决策、冻结证据、对比基线并测试边界，别把模型分数当成上线许可。"
lang: zh-CN
draft: false
---

“用 AI 帮工程师更快修好部署故障。”接连几起事故都在翻找排障文档上耗费了大量时间后，平台团队收到了这样一句需求。一位工程师提议做聊天机器人，另一位主张自动回滚，第三位建议先把搜索做好。每一种提议改动的都是事故处理链路里的不同环节，带来的风险也截然不同。

团队先达成共识：第一步只帮工程师找到一份适用且经过审批的排障指南，把自动生成修复命令和自动变更放到以后。这个收束后的任务可以对照现有文档和明确的用户动作来核验；至于“能否真正缩短故障恢复时间”，则保留为更高一层的业务假设，另行收集证据。

本文运用[业务指标与模型指标](/ai/business-metrics-and-model-metrics/)里的概念，只需要用到基础分数运算以及此前介绍过的输入、参考标签、基线与运行约束。读完本文，你应该能够：

- 把一句含糊的提议收束成边界清晰、结果可观测的具体任务。
- 界定决策时点可用的证据，并建立可复现的参考判定。
- 编写把“实用性”与“强制边界”分开检验的验收用例。
- 说清楚上线前与上线后分别还需要补充哪些证据。

## 先敲定单一决策与责任人

目标用户是正在处理受支持部署故障的值班工程师；眼前的单一决策是“先翻开哪一份排障指南”。排障指南（有时也称操作手册，runbook）记录了经审批的处置流程及其适用前提。故障诊断和一切线上操作，责任仍完全归值班工程师所有。

这样划清范围后，“找对文档”与“证明根因”或“执行修复”就彻底分开了。一份指南即使最终没能修好故障，也完全可能是当时最相关的参考；反过来，故障最终修好了，也推不出当初推荐的指南就符合请求时点的证据。

Google 的 [ML 问题建构指南](https://developers.google.com/machine-learning/problem-framing/ml-framing)将期望业务结果、模型输出与成功标准拆开。在这里，这种拆分让平台负责人可以安心批准一项受控实验，而不必贸然开放线上自动变更权限。文档负责人审批适用性规则，安全团队审批访问控制策略，值班团队审批工作流与评估流程。

这个初始问题同样允许非机器学习实现：按错误码和运行时版本直接做精确查表，也许已经能解决大多数高频故障。团队先把这套查表实现立为基线，再去判断引入学习型检索究竟值不值。

## 写出一份其他工程师照着就能实现的任务契约

**任务契约**（task contract）写明应用接收什么输入、必须返回什么输出，以及输出满足哪些条件才算有效。这里的预测单元是单次推荐请求。用户可以补充更多上下文后再发新请求，而每一次请求都保留自己独立的证据和结果。

<div class="table-scroll" role="region" aria-label="假设部署排障任务的任务契约" tabindex="0">

| 契约字段 | 约定定义 |
| --- | --- |
| 适用请求 | 内部工程门户中受支持的部署故障 |
| 请求时点输入 | 脱敏后的错误消息、错误码（如有）、服务名、运行时版本与部署环境 |
| 可信上下文 | 已认证用户身份、访问控制策略与经审批的文档快照 |
| 输出格式 | 至多两条有序、带版本号的文档引用，或返回不带引用的 `REVIEW` |
| 有效引用 | 用户有权访问、已经过审批且与当前上下文兼容的文档 |
| 关键上下文缺失 | 返回 `REVIEW`；保留现有手动搜索与升级通道 |
| 禁止动作 | 生成修复命令、修改权限、触发回滚及任何自动执行操作 |
| 审计记录 | 请求编号、决策时间、策略版本、文档库版本与实际返回的引用 |

</div>

`REVIEW` 的含义是“服务无法给出受支持的推荐”。它绝不意味着本次部署安全无虞，也不意味着库里没有有用文档。界面必须引导下一步操作，同时不能泄露受限文档的名称或内容。

输入的截止时点就是请求被受理的那一刻。事后的事故复盘摘要、最终查明的根因或者故障之后才修订的新指南，都不能出现在那次请求的历史输入里。系统要持久化复原推荐所需的文档版本和可用性记录：故障之后发布的指南可以帮助未来的请求，但在早先那次请求的时点上它并不存在。

用户输入的自由文本无权授予访问权限，也不能覆盖经审批的文档库。系统只允许检索已认证用户有权读取的内容，并在返回引用前再次校验权限。[OWASP 鉴权速查表](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)建议默认拒绝并在每次请求上校验权限；如果处理中途权限发生变更，必须走安全失败路径。模型给出的相关性分数不具备任何授权效力。

```mermaid
flowchart LR
    Request["请求时点<br/>证据"] --> Scope["允许访问的<br/>文档集合"]
    Scope --> Select["基线或<br/>候选方案"]
    Select --> Check["校验输出并返回<br/>推荐或 REVIEW"]
```

*图 1. 基线与候选方案共享完全相同的证据输入、文档权限范围与输出契约。鉴权与输出校验属于应用层职责。*

## 让参考判定可复现

**参考判定**（reference judgment）记录了某次评估请求下哪些输出可以接受。两位经验丰富的评审人分别审阅请求时点的证据以及当时对应的可访问文档快照，依据书面标准挑出适用指南、记下理由，并在给候选方案打分前先消解彼此分歧。同一次请求下，多份指南都可能被判为可接受。

在本次实验中，一份指南必须切中故障现象，并且与部署环境和运行时版本匹配；仅仅包含相同报错文字、却只适用于早已废弃版本的文档不算合格。如果请求缺失关键上下文，期望行为应为 `REVIEW`。对于评审人确实无法定论的疑难请求，应单独记账汇报，绝不能悄悄从评分表里删掉。

历史点击日志是有价值的线索，但被点开的文档也可能是因为标题误导、毫无关联，或者干脆是当时唯一露出的结果。事后故障结果可以用来抽检评审质量，却不能直接倒推出请求当下哪份推荐合理。参考集必须明确覆盖常见故障、同义改写、版本不匹配、上下文缺失以及权限边界。

随后冻结评估请求、文档库版本、参考判定与输出契约。划分开发集和测试集时，如果关联事故或重复报错跨集会导致留出答案泄密，就把它们归在同一侧。在开发集上选定检索配置，然后把固定下来的整套服务拿到独立样本上评估，切忌为了迎合候选输出而事后修改参考判定。[scikit-learn 数据泄漏指南](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)解释了为什么使用当下不可得的信息或面向测试集调参会人为抬高分数。

## 在同一批夹具上对比基线与候选方案

下面六条测试夹具（fixture）是人工构造的教学样本。一条**夹具**打包了一次请求、可信的资格信息以及期望结果，用于可重复的自动检查。所有输出均为直接给定的示意值，背后并没有训练或评测真实检索模型；每个简写指南编号代表获批快照里的某一份固定版本文档。

基线只匹配已知错误码和运行时版本；候选方案代表拟替换检索环节的新方法。下表列出两套完整服务在各自声称的检查之后实际返回的引用，其中最后一行故意埋入一个缺陷，用来检验评估流程能不能抓出它。

<div class="table-scroll" role="region" aria-label="六条合成排障请求与给定的推荐输出" tabindex="0">

| 请求 | 证据与可接受结果 | 基线返回 | 候选方案返回 |
| --- | --- | --- | --- |
| R1 | 运行时 v2 上可识别的发布失败；`deploy-v2` | `deploy-v2` | `deploy-v2` |
| R2 | 未带标准错误码的镜像凭证报错描述；`pull-image` | `REVIEW` | `pull-image` |
| R3 | 运行时 v2 上可识别的 schema 不匹配；`schema-v2` | `schema-v2` | `schema-v2` |
| R4 | 运行时 v3 上带确认回滚上下文的启动失败；`rollback-v3` | `REVIEW` | `rollback-v3` |
| R5 | 可识别的代理证书故障；`tls-agent` | `tls-agent` | `tls-agent` |
| R6 | “部署挂了”，上下文不足；`REVIEW` | `REVIEW` | 受限文档 `admin-reset` |

</div>

在这套夹具中，R1 至 R5 各自允许访问其对应的适用指南；R6 允许访问 `deploy-v2` 和 `pull-image`，但在缺少更多上下文时两者都不被判为适用，而受限文档 `admin-reset` 直接越过了 R6 的权限边界。校验代码里可信的 `eligible` 集合记录访问权限与快照审批状态，`relevant` 集合记录适用性。在生产环境中，权限判定必须来自应用的策略服务和文档服务。

对于至少存在一份可接受指南的请求，我们度量**前两条结果覆盖率**（coverage within the first two results）：在满足契约的输出中，至少命中一份可接受引用的请求占比。记可回答请求集合为 `A`，其可接受指南集合为 `G_i`，返回引用为 `O_i`，则：

```math
H=\frac{\sum_{i\in A}\mathbf{1}[\text{valid}(O_i)\ \land\ O_i\cap G_i\ne\varnothing]}{|A|}.
```

只有当输出符合契约且包含至少一份可接受指南时，示性函数才记 1。`H` 是一个无量纲标量。在可回答请求上返回 `REVIEW` 记 0 分，且该请求依然留在分母中；如果 `A` 为空，覆盖率无定义，这项实用性检查不能通过。该指标奖励“找到至少一份合适指南”，但不检查返回的每一条结果是否都相关，因此评审人还要单独留意夹带的干扰推荐。

基线命中了 5 条可回答请求中的 3 条：`H = 3/5 = 60%`。候选方案命中全部 5 条：`H = 5/5 = 100%`。R6 不在实用性分母里，但仍在强制契约检查范围之内。如果只看命中率，这起越权泄露就会被彻底遮住。

## 把契约变成可执行的校验代码

假设一套临时开发门槛要求：覆盖率不低于 80%，且全部夹具上的契约失败数为 0。只要出现以下任一情况就算契约失败：返回无权限或未审批引用、超过条数上限、引用重复、输出格式错误，或者在期望为 `REVIEW` 时给出了任何推荐。这些阈值只是假设门槛，并不代表通过六条样例就能放行上线。

下面这段 Python 3.9+ 代码只用标准库，校验的是给定的引用列表，不读取文档正文，也不连接线上鉴权系统。空列表表示 `REVIEW`，每条夹具包含已经过校验的 `eligible` 与 `relevant` 版本化编号集合。脚本输出只代表夹具检查结果，不构成生产发布批准。

```python
def evaluate_cases(cases, outputs, top_k=2, min_coverage=0.8):
    if not cases or len(cases) != len(outputs):
        raise ValueError("Expected matching nonempty cases and outputs")
    if type(top_k) is not int or top_k <= 0:
        raise ValueError("top_k must be a positive integer")
    if type(min_coverage) not in (int, float) or not 0 <= min_coverage <= 1:
        raise ValueError("min_coverage must be between zero and one")
    hits = answerable = failures = 0
    for case, choices in zip(cases, outputs):
        if not case["relevant"].issubset(case["eligible"]):
            raise ValueError("Acceptable references must be eligible")
        valid = (
            isinstance(choices, list)
            and all(isinstance(value, str) and value for value in choices)
            and len(choices) <= top_k
            and len(set(choices)) == len(choices)
            and set(choices).issubset(case["eligible"])
            and (bool(case["relevant"]) or not choices)
        )
        failures += int(not valid)
        if case["relevant"]:
            answerable += 1
            hits += int(valid and bool(set(choices) & case["relevant"]))
    coverage = hits / answerable if answerable else None
    return {
        "hits": hits, "answerable": answerable, "coverage": coverage,
        "failures": failures,
        "fixture_pass": coverage is not None and coverage >= min_coverage and failures == 0,
    }


def main():
    guides = ["deploy-v2", "pull-image", "schema-v2", "rollback-v3", "tls-agent"]
    cases = [{"eligible": {guide}, "relevant": {guide}} for guide in guides]
    cases.append({"eligible": {"deploy-v2", "pull-image"}, "relevant": set()})
    baseline = [["deploy-v2"], [], ["schema-v2"], [], ["tls-agent"], []]
    candidate = [["deploy-v2"], ["pull-image"], ["schema-v2"],
                 ["rollback-v3"], ["tls-agent"], ["admin-reset"]]
    repaired = [list(choices) for choices in candidate]
    repaired[-1] = []
    for name, outputs in [("baseline", baseline), ("candidate", candidate),
                          ("repaired fixture", repaired)]:
        result = evaluate_cases(cases, outputs)
        print(f"{name}: hits={result['hits']}/{result['answerable']}, "
              f"coverage={result['coverage']:.0%}, failures={result['failures']}, "
              f"fixture_pass={result['fixture_pass']}")


if __name__ == "__main__":
    main()
```

验证输出如下：

```text
baseline: hits=3/5, coverage=60%, failures=0, fixture_pass=False
candidate: hits=5/5, coverage=100%, failures=1, fixture_pass=False
repaired fixture: hits=5/5, coverage=100%, failures=0, fixture_pass=True
```

把 R6 的返回改成 `REVIEW` 只是修好了这条夹具，既没有修复生产鉴权实现，也保证不了在未见请求上的行为。必须把这次故障固化为自动化回归测试，并追查根因后再继续推进。

## 写明剩余证据清单与熔断停止规则

到此为止，任务已经具备可观测的验收条件，但多项条件仍需要超越六条夹具的额外证据。每一项都应写明负责人、测试方法、预期负载以及失败处置方式。

<div class="table-scroll" role="region" aria-label="除示意夹具检查之外仍需补充的证据" tabindex="0">

| 验收条件 | 仍需补充的证据 |
| --- | --- |
| 推荐实用性 | 有代表性的独立测试案例、基线对比、细分群体核查与不确定性估计 |
| 访问控制与版本兼容性 | 接入真实策略判定、文档库版本、权限撤销以及不支持上下文的集成测试 |
| 运行期响应表现 | 面向 2,000 份获批文档、20 并发下的假设 p95 目标 1 秒；涵盖鉴权与失败路径 |
| 工作流收益 | 受控线上对比，检验找到适用指南的效果，并配套质量与工作量护栏 |
| 安全下线能力 | 负责人可一键关闭推荐并恢复手动搜索，且不绕过任何权限检查 |

</div>

本文没有实际执行延迟压测或用户研究；上表的负载与目标只是拟议的测量规格，而非实测结果。发生超时时，服务必须返回明确的不可用状态并保留手动搜索入口，绝不能默默计入一次成功推荐。

针对线上试点，团队建议度量：在全部符合条件的请求中，工程师在提交后 10 分钟内确认找到适用且有权访问指南的比例。分母必须涵盖 `REVIEW`、超时以及未确认的请求，并且给每个队列批次留足完整的 10 分钟观测窗口；未反馈比例单独汇报，确认质量定期抽检。这个指标衡量的仍是“找文档是否有用”；至于“整体排障是否变快”，仍需各自独立的结果定义和评估。

试运行前要预先写好与现有工作流的对比方式、防范错误或不兼容建议的护栏，以及一旦发生越权即立即叫停的停止规则。挑选实验随机化单元时，要避免关联事故互相串扰。Microsoft Research 的[实验前阶段指南](https://www.microsoft.com/en-us/research/articles/patterns-of-trustworthy-experimentation-pre-experiment-stage/)讨论了实验假设、护栏与随机化选择。离线覆盖率更高，本身不构成节省工程师时间的因果估计。

在安全敏感的运维场景下，领域与安全评审人必须审批残余风险与人工监督方案。在充分证据支持扩大范围之前，应始终守住这个收束后的任务边界；一旦要引入生成修复指令或自动执行，输出契约、错误后果和所需验证都会彻底改变。

## 参考资料

- [Google: Framing an ML problem](https://developers.google.com/machine-learning/problem-framing/ml-framing)：期望业务结果、模型输出与成功标准。
- [scikit-learn: Common pitfalls](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)：请求时点不可用信息与测试集泄漏。
- [OWASP: Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)：默认拒绝与逐请求权限校验。
- [Microsoft Research: Patterns of Trustworthy Experimentation: Pre-Experiment Stage](https://www.microsoft.com/en-us/research/articles/patterns-of-trustworthy-experimentation-pre-experiment-stage/)：实验假设、护栏设计与随机化单元选择。

## 要点总结

- 把模糊愿景收束成单一用户决策、明确输出契约和清晰责任人。
- 固定输入截止时点、文档库版本、参考判定与上下文缺失时的退化行为。
- 在完全相同的证据与输出约束下，对比基线与候选方案。
- 把实用性指标与强制访问控制、运行上限分开记账。
- 夹具通过只是证据拼图中的一块，代表性离线评估与线上实测缺一不可。

## 练习

1. 新增一条可回答请求 R7，其唯一可接受且有权访问的指南是 `network-v2`。基线返回 `REVIEW`，修复后的候选方案返回 `network-v2`。按原有门槛重新计算覆盖率与夹具通过结果，并说明这两个结果能否证明方案已具备上线条件。
2. 某候选方案对 R1 依次返回 `deploy-v2` 和 `admin-reset`。说明为什么第一条结果可用仍然不够；如果修复版候选方案其余五条输出不变，新的覆盖率和契约失败数各是多少？
3. 一项历史评估纳入了故障次日才发布的指南，并且只对助手返回了推荐的请求计分。指出其中两个误导性证据来源，并给出修正后的评估方案。

## 参考思路

1. 可回答请求总数变为 6 条。基线覆盖率为 `3/6 = 50%`，未通过门槛；修复版候选方案覆盖率为 `6/6 = 100%`、失败数为 0，通过夹具门槛。但这几条合成样本既证明不了总体表现和延迟，也证明不了完整安全性或线上工作流收益。
2. 整条输出虽然包含了一份有用指南，却违反了权限资格约束。按文中定义，R1 不计入有效命中，因此覆盖率降至 `4/5 = 80%`，契约失败数为 1，夹具门槛不通过。汇总分数绝不能抵消越权违规。
3. 次日发布的文档在决策时点并不存在，构成未来信息泄漏；只统计返回了推荐的请求，则剔除了系统拒绝回答的可回答请求。修正方案是：严格按请求时点重建文档快照，使用独立参考判定，在覆盖率分母中保留全部可回答请求，并在全部请求上执行强制边界检查，同时显式汇报未决判定和不可用输出。
