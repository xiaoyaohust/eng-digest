---
title: "CPU、GPU、显存与计算成本"
description: "动手核算模型权重、KV 缓存与在线推理成本，理清 CPU 调度、GPU 执行与显存上限如何共同决定 AI 应用的表现。"
socialTitle: "CPU、GPU、显存与计算成本"
socialDescription: "拆解模型显存预算，理解批处理的取舍，并算出每完成一批请求的真实算力成本。"
lang: zh-CN
draft: false
---

某个团队打算在一张 16 GiB 显存的 GPU 上部署一个假设的 30 亿参数语言模型。每个参数按两字节存放，权重只占大约 5.59 GiB，模型顺利加载。可到了后面，几位用户同时提交长文档，进程直接显存溢出（OOM）。单靠换一块更快的处理器，既解释不了到底是哪一类内存分配撑爆了显存，也算不出这项服务究竟需要多大容量的硬件。

一项 AI 工作负载同时受好几份预算约束：要执行的运算量、要存储和搬运的字节数、用户愿意等待的时间，以及资源运转期间持续产生的费用。本文通过一个完整的部署算例把这些预算串在一起。它承接自[训练、推理与部署](/ai/training-inference-and-deployment/)，只需要用到乘法、分数，以及“模型保存了一组学到的数值参数”这一基本概念。

读完本文，你应该能够：

- 说清楚 CPU 工作、GPU 计算与数据传输之间是如何衔接的。
- 在明确前提下估算模型权重与推理缓存所占的显存。
- 区分延迟、吞吐量与单位已完成请求的成本。
- 选出能够定位慢请求或显存受限瓶颈的观测指标。

## 沿着整台机器追踪计算路径

**CPU**（中央处理器，central processing unit）负责运行应用逻辑、准备输入数据并协调整体任务。**GPU**（图形处理器，graphics processing unit）则擅长大规模并行执行同类运算。在常见的独立 GPU 服务器上，系统内存（RAM）存放 CPU 侧的数据，而独立的设备显存存放 GPU 侧的张量（tensor）。张量就是带有指定形状和数值格式的多维数组。CPU 发起被称为核函数（kernel）的 GPU 计算任务，必要时还要在两块内存空间之间拷贝数据。集成显卡或统一内存架构有不同的数据放置规则，但共享寻址空间并不会消除数据访问本身的开销。NVIDIA 的 [CUDA 编程模型](https://docs.nvidia.com/cuda/cuda-programming-guide/01-introduction/programming-model.html) 对这些关系作了详细说明。

```mermaid
flowchart LR
    CPU["CPU<br/>准备输入"] --> Copy["传输<br/>输入张量"]
    Copy --> GPU["GPU 与显存<br/>运行模型"]
    GPU --> Reply["CPU<br/>返回输出"]
```

*图 1. 独立 GPU 服务器上简化的请求流。模型权重可以跨请求常驻在设备显存中。输入准备、数据传输、模型执行与输出处理都会计入响应时间；具体实现可以把其中一部分工作重叠执行。*

神经网络的核心包含大量矩阵乘法。假设一个批次（batch）包含 `B` 行输入，每行有 `d` 个数值，某网络层为每行输出 `h` 个数值。那么输入矩阵 `X` 的形状是 `B × d`，权重矩阵 `W` 的形状是 `d × h`，输出矩阵 `Y` 的形状则是 `B × h`：

```math
Y=XW,\qquad Y_{ij}=\sum_{k=1}^{d}X_{ik}W_{kj}.
```

输出矩阵里的每一个元素，都由输入的一行与权重的一列做内积得到。总共有 `B × h` 个输出元素，每个元素需要 `d` 次乘法和大约 `d` 次加法，合计约 `2Bdh` 次算术运算。GPU 可以把这些计算分散到大量执行单元里并行完成。但当单次运算规模太小、控制流不规则或数据搬运开销偏高时，并行收益就会受限。如果负载本身很小，或者 CPU 已经能稳稳满足响应时间要求，直接用 CPU 跑完全合理。

**显存容量**（memory capacity）衡量最多能放进多少字节；**显存带宽**（memory bandwidth）衡量字节能以多快的速度搬运。一个任务完全可能放得进显存，却把大部分时间花在读取数据上。在一个批次内复用同一份权重，可以提高每读取一字节数据所对应的算术运算量。NVIDIA 的[矩阵乘法性能指南](https://docs.nvidia.com/deeplearning/performance/dl-performance-matrix-multiplication/index.html) 解释了运算量、访存流量与实际吞吐量之间的这种关系。单看芯片标称的峰值算力，无法预测真实应用的运行速度。

## 显存账本里不止有模型权重

数值格式决定了每个存储值如何编码。FP32 占 4 字节；FP16 和 BF16 各占 2 字节，二者在表示范围和精度上有所区别。如果模型包含 `P` 个参数，每个参数占 `s` 字节，那么权重本身所需的存储空间是：

```math
M_{\mathrm{weights}}=Ps,\qquad
M_{\mathrm{weights,GiB}}=\frac{Ps}{2^{30}}.
```

两个输入都是标量，第一个公式算出的结果单位是字节。1 GB 等于十亿字节，而 1 GiB 等于 `2^30 = 1,073,741,824` 字节。因此我们这个例子的权重占用为 `3,000,000,000 × 2 = 6,000,000,000` 字节，约 5.59 GiB。如果把十进制的 GB 和二进制的 GiB 混着比较，容量估算就会出现误导性的偏差。

训练阶段还需要存放梯度（gradient，用来刻画每个参数对损失的影响）以及更新参数所需的优化器状态（optimizer state）。网络各层的中间输出，即激活值（activation），往往也要留下来供反向传播计算梯度。各种算子的临时缓冲区还会进一步推高峰值显存。Hugging Face 的 [Transformers 显存占用指南](https://huggingface.co/docs/transformers/main/en/model_memory_anatomy) 列出了这些内存类别，它们各自的大小取决于框架实现与训练配置。

另看一个全参数训练的示意配置：假设 FP32 权重、FP32 梯度，以及每个参数对应的两个 FP32 Adam 优化器状态全部同时常驻显存。每个参数就要占 `4 + 4 + 8 = 16` 字节：对这个 30 亿参数模型来说是 480 亿字节，即 44.70 GiB，这还没算激活值和临时缓冲区。这只是一个基于明确前提的核算示例。混合精度、额外的权重副本、分片并行以及不同的优化器都会改变这笔账。单凭两字节权重能在推理模式下成功加载，根本不足以给全参数训练做显存预算。

自回归推理（autoregressive inference）会逐个生成 token（文本的小单位）。**键值缓存**（key-value cache，简称 KV 缓存）把前面已经处理过的 token 对应的注意力键和值保存下来，供后续生成步骤直接复用。这份缓存会随着保留的上下文长度以及同时活跃的序列数量而增长，与固定不变的模型权重完全分开。[Transformers 缓存机制说明](https://huggingface.co/docs/transformers/en/cache_explanation) 解释了这些张量在生成过程中如何不断累积。

## 动手算一份在线推理的显存预算

继续沿用这个假设的 30 亿参数模型，并假定它有 24 个注意力层、每层 8 个键值头（key-value head），每个头包含 128 个数值，每个缓存值占 2 字节。这些只是为了演示计算而设定的虚构架构参数，并不对应某个真实发布的模型。

设批次大小为 `B`、每条序列保留的 token 数为 `T`、层数为 `L`、键值头数为 `H`、每个头的维度为 `D`、每个缓存值占 `s_c` 字节，那么一份未压缩的全上下文 KV 缓存需要：

```math
M_{\mathrm{KV}}=2BLTHDs_c.
```

最前面的系数 2 对应键张量和值张量这两份数据。在每一层中，它们各自的形状都是 `B × H × T × D`，把两份张量在 `L` 层上累加起来就得到上面的公式。所有计数项均为正整数。这个公式假设每条序列保留的长度相同，没有跨序列缓存共享，也没有使用滑动窗口。填充（padding）、分块分配（allocation block）以及其他缓存策略都会改变物理占用。注意这里代入的是键值头数；许多模型的查询头（query head）数量与键值头数并不相等。

对于单条保留 2,048 个 token 的序列，乘积是 `2 × 1 × 24 × 2,048 × 8 × 128 × 2 = 201,326,592` 字节，恰好等于 0.1875 GiB。4 条这样的序列需要 0.75 GiB。如果把上下文拉长到 8,192 个 token，单条序列本身就要占 0.75 GiB。

再假定为激活值、运行时分配和临时计算留出 2 GiB 工作预留，再单独留出 2 GiB 安全余量。这样一来，16 GiB 显存的设备留给规划的上限就是 14 GiB。其中“2 GiB 工作预留”是一个简化假设，真正落到目标批次和上下文长度时必须实测校验。

<div class="table-scroll" role="region" aria-label="不同批次大小与上下文长度下的假设推理显存预算" tabindex="0">

| 活跃序列数 | 每条序列保留 token 数 | 模型权重 | KV 缓存 | 工作预留 | 估算总显存 | 是否在 14 GiB 预算内？ |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 4 | 2,048 | 5.59 GiB | 0.75 GiB | 2 GiB | 8.34 GiB | 是 |
| 8 | 8,192 | 5.59 GiB | 6 GiB | 2 GiB | 13.59 GiB | 是 |
| 12 | 8,192 | 5.59 GiB | 9 GiB | 2 GiB | 16.59 GiB | 否 |

</div>

在这些假设下，第三组配置甚至已经超出了物理显存总量。第二组虽然通过了纸面估算，但依然必须做峰值显存压测。提示词处理（prefill）阶段产生的临时内存分配，往往不同于后续逐个 token 生成的阶段。预留缓存时应当按允许保留的最大总长度（包括生成的输出 token）来算；只按原始提示词长度估算，会低估生成过程中的缓存增长。

下面这段 Python 3.9+ 代码只用到标准库，用来复现这份预算核算。它既不加载真实模型，也不需要 GPU，也不做计时实验；它给出的最大批次数，是在输入预留参数下的纯算术上限。

```python
import math


def memory_budget(*, parameters, weight_bytes, layers, kv_heads, head_dim,
                  context_tokens, batch, cache_bytes, workspace_gib,
                  capacity_gib, safety_gib):
    counts = [parameters, layers, kv_heads, head_dim, context_tokens, batch]
    if any(type(value) is not int or value <= 0 for value in counts):
        raise ValueError("Counts must be positive integers")
    sizes = [weight_bytes, cache_bytes, workspace_gib, capacity_gib, safety_gib]
    if any(type(value) not in (int, float) or not math.isfinite(value)
           for value in sizes):
        raise ValueError("Sizes must be finite numbers")
    if (weight_bytes <= 0 or cache_bytes <= 0 or workspace_gib < 0
            or capacity_gib <= 0 or not 0 <= safety_gib < capacity_gib):
        raise ValueError("Invalid size or safety margin")

    gib = 2 ** 30
    weights = parameters * weight_bytes / gib
    per_sequence = 2 * layers * context_tokens * kv_heads * head_dim * cache_bytes / gib
    usable = capacity_gib - safety_gib
    total = weights + workspace_gib + batch * per_sequence
    max_batch = max(0, math.floor((usable - weights - workspace_gib) / per_sequence))
    return total, total <= usable, max_batch


def cost_per_million(hourly_rate, full_rate, utilization):
    values = [hourly_rate, full_rate, utilization]
    if any(type(value) not in (int, float) or not math.isfinite(value)
           for value in values):
        raise ValueError("Rates must be finite numbers")
    if hourly_rate < 0 or full_rate <= 0 or not 0 < utilization <= 1:
        raise ValueError("Invalid rate or utilization")
    return hourly_rate * 1_000_000 / (3600 * full_rate * utilization)


def main():
    config = dict(parameters=3_000_000_000, weight_bytes=2, layers=24,
                  kv_heads=8, head_dim=128, cache_bytes=2,
                  workspace_gib=2, capacity_gib=16, safety_gib=2)
    for batch, tokens in [(4, 2048), (8, 8192), (12, 8192)]:
        total, fits, limit = memory_budget(**config, batch=batch, context_tokens=tokens)
        print(f"batch={batch}, tokens={tokens}: {total:.2f} GiB, "
              f"within budget={fits}, max batch={limit}")
    for utilization in [1.0, 0.25]:
        cost = cost_per_million(2, 40, utilization)
        print(f"utilization={utilization:.0%}: ${cost:.2f} per million requests")


if __name__ == "__main__":
    main()
```

验证输出如下：

```text
batch=4, tokens=2048: 8.34 GiB, within budget=True, max batch=34
batch=8, tokens=8192: 13.59 GiB, within budget=True, max batch=8
batch=12, tokens=8192: 16.59 GiB, within budget=False, max batch=8
utilization=100%: $13.89 per million requests
utilization=25%: $55.56 per million requests
```

修改 `weight_bytes` 可以估算换用其他数值表示后的原始权重体积。4 比特量化权重的理想紧凑体积是每个参数半个字节，但真实格式往往还要存缩放系数等元数据，而且部分张量可能会保留更高精度。任何格式变更都必须配合输出质量评估，并用受支持的核函数实测性能。单靠这份计算脚本，既证明不了加速效果，也保证不了上线配置安全。

## 把吞吐量换算成账单

**延迟**（latency）是单个请求耗时，**吞吐量**（throughput）是单位时间内完成的工作量。批处理能够提高权重复用率与吞吐量，但也会拉长排队等待时间并增加显存占用。对于文本生成服务，还需要把首 token 延迟（time to first token）与后续 token 间延迟区分开。对比不同配置时，输入输出长度、输出质量要求与延迟上限必须保持一致。

假设一台持续计费的推理实例每小时收费 2 美元，在满足延迟和质量要求的前提下满载每秒能处理 40 个请求。这些都是假设数字，既不是云厂商报价，也不是实测基准。记小时费率为 `r`、满载完成速率为 `q`、实际平均完成速率与 `q` 的比值为 `u`，那么每百万次已完成请求的成本是：

```math
C_{\mathrm{million}}=\frac{10^6r}{3600qu}.
```

分母代表每个计费小时内实际完成的请求数，单次请求成本乘以一百万就是每百万次请求的美元费用。当 `u = 1` 时，一小时完成 `40 × 3,600 = 144,000` 次请求，折合每百万次 13.89 美元。当 `u = 0.25` 时，一小时只完成 36,000 次请求，成本立刻升到每百万次 55.56 美元。这里的 `u` 是工作负载利用率，与监控面板里的 GPU 活跃度百分比不是一回事。如果完成量为零，单次已完成请求的成本就无从定义。

这笔账还没有计入存储、网络流量、配套的 CPU 服务以及失败重试开销。它也默认机器持续计费；引入自动扩缩容后，计费时长和冷启动行为都会随之改变。至于训练任务，应当连同失败实验在内核算全部计费的设备小时数，再结合最终达成的模型质量一起评估。小时单价更便宜的机器，如果把训练时间拉长了，总账单反而可能更高。

## 改动配置之前先做测量

每次评测都应记录模型版本、数值格式、批次大小、输入输出长度、软件版本、峰值显存、延迟分布和实际完成吞吐量。把模型加载、预热与稳态运行分开测量；如果线上用户会撞上冷启动，再单独做端到端测试。每次只改动一个变量，只要条件允许就保留一份 CPU 基线。

PyTorch 的 GPU 运算默认是异步执行的。在 GPU 任务发起代码前后包一层 CPU 计时器，往往还没等设备算完就结束了计时；测量设备端耗时必须配合同步调用或 CUDA 事件（CUDA event）。另外，PyTorch 的缓存分配器会区分活跃张量占用的显存与分配器保留的显存。`empty_cache()` 只会归还未使用的缓存块，并不会释放仍然存活的张量。这些机制都在 [PyTorch CUDA 语义文档](https://docs.pytorch.org/docs/stable/notes/cuda.html#asynchronous-execution) 中有明确说明。应用层的端到端延迟则要单独测，把排队和数据传输都包进去。

遇到显存不足时，先找出占比最大的活跃内存类别以及峰值出现的阶段。在我们的算例里，减少并发序列数或缩短保留上下文长度，可以直接压低 KV 缓存这一项。训练场景则可能需要缩小批次或减少保留的激活值。把数据挪回主机内存会引入额外的拷贝开销；把模型切分到多张卡上会增加卡间通信，并改变单卡的显存账本。每一次调整之后，都要在目标负载下重新核对显存、延迟、质量与成本。

## 参考资料

- [NVIDIA: CUDA programming model](https://docs.nvidia.com/cuda/cuda-programming-guide/01-introduction/programming-model.html)：CPU 与设备端的执行方式和内存空间划分。
- [NVIDIA: Matrix Multiplication Background User's Guide](https://docs.nvidia.com/deeplearning/performance/dl-performance-matrix-multiplication/index.html)：矩阵运算量、数据复用与性能上限。
- [Hugging Face Transformers: GPU memory usage](https://huggingface.co/docs/transformers/main/en/model_memory_anatomy)：训练期各类张量与临时内存分配。
- [Hugging Face Transformers: How caching works](https://huggingface.co/docs/transformers/en/cache_explanation)：生成阶段注意力键和值的缓存累积方式。
- [PyTorch: CUDA semantics](https://docs.pytorch.org/docs/stable/notes/cuda.html)：异步执行计时与显存分配器统计口径。

## 要点总结

- 模型权重只是峰值显存的一部分，训练状态与推理缓存必须单独入账。
- 在上述全上下文缓存模型下，显存占用同时随活跃序列数和保留 token 数线性增长。
- 批次大小同时牵动显存、排队时间和吞吐量，纸面显存塞得下并不代表延迟达标。
- 每完成一次请求的成本取决于计费时长和有效完成量，低谷期的空转同样算在账里。
- 在比较硬件或改动配置之前，先记齐负载条件并正确测量已经执行完毕的 GPU 工作。

## 练习

1. 保持文中推理算例的全部其他假设不变，只把负载改成 8 条序列、每条保留 4,096 个 token。计算此时的 KV 缓存显存、总显存占用，以及在 14 GiB 规划预算内的算术最大批次数。
2. 某假设实例每小时收费 3 美元，满载每秒完成 60 个请求。持续计费期间，它的平均完成速率只有满载的 20%。请计算每百万次已完成请求的成本，并列出与文中 2 美元实例做横向对比所需的两个前提条件。
3. 一位开发者汇报说：模型的两字节权重只占 5.59 GiB，长上下文生成时调用 `empty_cache()` 依然报错，而且在 GPU 启动调用前后打点计时发现几乎不花时间。请指出这份排查里的三个独立问题，并为每个问题指定一项对应的测量方法。

## 参考思路

1. 每条序列的缓存为 0.375 GiB，因此 8 条序列占 3 GiB。总显存为 `5.587935… + 2 + 3 = 10.587935…`，即 10.59 GiB。留给缓存的剩余预算约为 6.4121 GiB，除以 0.375 后向下取整得 17 条序列。这个上限依然依赖于工作预留假设以及实测的峰值分配情况。
2. 平均吞吐量为 `60 × 0.2 = 12` 次请求/秒，即每个计费小时 43,200 次。成本为 `3 × 1,000,000 / 43,200 = $69.44` 每百万次请求。横向对比时必须使用相同的输入输出长度和输出质量标准，并要求两套配置都满足相同的延迟上限；同时要把任何额外的计费组件按同一口径计入。
3. 只算权重漏掉了随生成增长的缓存与临时分配：应在报错对应的上下文长度和并发度下实测峰值显存。未使用的缓存块不同于活跃张量：应对比已分配显存（allocated）与保留显存（reserved），并排查存活张量的分配明细。GPU 异步启动会提前返回：应借助同步或 CUDA 事件测量设备端真正完成的耗时，并单独测量端到端响应时间。
