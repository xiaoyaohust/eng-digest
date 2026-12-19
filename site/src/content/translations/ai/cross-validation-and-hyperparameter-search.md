---
title: "11.5 交叉验证与超参数搜索"
description: "选择验证划分方式，在折内调节岭回归的惩罚强度，并在留出的数据上评价选定流程。"
lang: zh-CN
socialTitle: "交叉验证与超参数搜索"
draft: false
---

某团队有 120 条构建记录，希望预测下一次构建需要多长时间。多项式回归曲线可以弯曲以拟合观测到的耗时，岭回归的惩罚项可以控制曲线弯曲的程度。但每次重新划分单个验证集，选出的惩罚强度都可能变化。如果用为最终报告留出的数据评估每个候选项，报告结果就会受到调参决策的影响。团队需要在开发数据的多个划分上比较候选项，同时保留一组独立数据供最终评估。

本节算例使用平方误差，以及[正则化与模型选择](/zh/ai/regularization-and-model-selection/)一节介绍的岭回归惩罚项。学完本节后，你应当能够完成以下四项任务。

- 选择与未来预测的单位和时间顺序一致的数据划分。
- 在每折独立拟合预处理步骤，计算交叉验证得分。
- 在候选设置之间分配固定的调参预算。
- 用嵌套交叉验证比较搜索流程，用预留测试集评价最终重训的模型。

## 每一折衡量什么

**参数**在拟合模型时从数据中学得。岭回归的截距和特征系数都是参数。**超参数**控制拟合过程。惩罚强度是超参数，因为每个强度对应不同的拟合目标。本节用 `λ` 表示一个设置。在本例中，`λ` 是标量。如果同时搜索惩罚强度和多项式次数，`λ` 就表示一对取值。

先预留测试集。K 折交叉验证将剩余 `N` 条开发数据的行索引划分为 `K` 个互不相交的非空验证折 `V₁,…,V_K`，用 `k` 表示折编号。对第 `k` 折，用 `Vₖ` 的补集 `Tₖ` 拟合整个流程，再对 `Vₖ` 上的预测评分。每个候选设置都会为每条开发数据生成一次折外预测。

<figure>
  <img src="/images/ai/cross-validation/k-fold-zh.svg" alt="三折轮流用于验证。第 2 轮在第 1、3 折学习缩放参数并拟合模型，再对第 2 折评分。" width="480" height="260">
  <figcaption>图 1。第 2 轮用第 1、3 折学习变换并拟合模型，随后应用已保存的变换，对第 2 折评分。</figcaption>
</figure>

对于平方误差，输入矩阵 `X` 的形状为 `N × p`，其中 `p` 是特征数，目标向量 `y` 有 `N` 个元素。索引 `i` 标识一行，对应长度为 `p` 的特征向量 `xᵢ` 和标量目标 `yᵢ`。预测器 `f̂ₖ,λ` 输出标量，包含在 `Tₖ` 上学得的变换。损失 `ℓ` 是预测值与目标值之差的平方。用 `rₖ(λ)` 表示第 `k` 折的平均验证损失，`|Vₖ|` 表示该折的行数。

~~~math
\begin{aligned}
r_k(\lambda)
  &= \frac{1}{|V_k|}\sum_{i\in V_k}
      \ell\bigl(y_i,\hat f_{k,\lambda}(x_i)\bigr),\\
\hat R_{\mathrm{CV}}(\lambda)
  &= \sum_{k=1}^{K}\frac{|V_k|}{N}\,r_k(\lambda).
\end{aligned}
~~~

将折内均值乘以该折行数，就得到该折的损失总和。将各折总和相加再除以 `N`，即使各折大小不同，也能得到平均每行的损失。若三折分别有 3、3、4 行，折内平均损失分别为 1、2、3，则汇总得分为 `(3·1 + 3·2 + 4·3)/10 = 2.1`。对三折取简单平均则得到 `2.0`。当目标评估中每行权重相等时，采用按行加权。如果每个客户的权重应当相同，即使各自的记录数不同，也应在客户层面汇总损失。

令 `Λ` 表示实际评估的有限非空候选集合。各候选项共用划分，以便在相同的样本上比较。搜索选取估计风险最低的设置，并提前规定分数相同时的选择规则。

~~~math
\hat\lambda=\arg\min_{\lambda\in\Lambda}\hat R_{\mathrm{CV}}(\lambda).
~~~

平方误差的单位为平方分钟，数值越小越好。如果两种惩罚强度的交叉验证得分分别为 2.1 和 1.9 平方分钟，就选第二种。每个分数估计的是在折内训练样本规模下，拟合流程的表现。最终拟合使用更多数据，因此风险可能不同。

在全部 `N` 行上拟合标准化步骤，会让验证数据影响每个训练集的变换。用所有目标值选择特征，泄漏路径更加直接。均值、缺失值填充值、选中的列以及其他需要拟合的预处理状态，都应在 `Tₖ` 上学得，再将其用于 `Tₖ` 和 `Vₖ`。把输入取八次方这类固定变换可以提前计算，因为每个结果只依赖本行。

## 让划分与预测任务一致

当各行是从未来预测所面向的总体独立抽样时，可以使用打乱后的 K 折划分。在分类中，**分层 K 折**使各折的类别比例大致相同。如果有 10 条正例和五折，每个验证折可以分到两条正例。如果只有三条正例，五个验证折无法各分到一条。如果指标要求每折都有正例，可减小 `K` 或调整评估计划。分层控制类别数量，行与行之间的依赖仍然存在。

**分组划分**把同一组的所有行放在一起。若目标是预测未见过的代码仓库，应留出完整仓库。按行随机划分可能把同一仓库中几乎相同的构建记录放到训练和验证两边，使未见仓库的得分偏乐观。**时间序列划分**用较早的数据训练，在较晚的数据上评分。若要预测现有仓库明天的构建耗时，就按时间向前验证，并使验证区间对应实际预测时距。如果某条训练标签要到验证开始之后才可获取，可在划分时预留时间间隔。

当 `K = N` 时，**留一交叉验证**（LOOCV）每次使用 `N − 1` 行训练。如果更多训练数据能改善预测，这种做法可以减小由训练样本较少带来的偏差。每次验证得分只来自一行，而各训练集几乎相同，可能产生相关的误差。均值的波动取决于这些协方差，因此留一法没有普遍的方差优势。直接实现还需要为每个候选项拟合 `N` 次。训练成本较高时，五折或十折可以节省大量算力。应检查得分在合理划分下如何变化，避免把各折得分当作独立观测来计算置信区间。

## 分配搜索预算

**网格搜索**评估预设取值的全部组合。它便于检查，适合超参数少、各档取值有明确含义的情况。候选数随各轴取值数相乘。如果有五个轴，每轴取四个值，折数尚未计入就已有 `4⁵ = 1,024` 个候选项。**随机搜索**从指定分布中抽取配置。如果只有一个轴明显影响损失，四乘四的网格做 16 次评估，也只试了该坐标的四个值。从连续分布中独立抽取 16 次，则可以尝试该坐标的 16 个不同值。这样做的优势取决于哪些维度影响损失，以及采样分布赋予有效取值多大的概率。[Bergstra 与 Bengio，2012](https://jmlr.org/papers/v13/bergstra12a.html)

<figure>
  <img src="/images/ai/cross-validation/search-coverage-zh.svg" alt="两幅图各有 16 个候选项。四乘四的网格错过了敏感坐标上的阴影区间，示意的随机样本有些落在区间内。" width="480" height="280">
  <figcaption>图 2。在这幅示意图中，只要横坐标落在阴影区间内，无论纵坐标取何值，损失都较低。两幅图的预算相同，随机搜索展示的是一次可能的抽样结果。</figcaption>
</figure>

令 `α` 表示采样分布在有效区域上的概率质量。在均匀采样下，它等于该区域在采样坐标下所占的搜索空间体积比例。每次抽样未命中的概率是 `1 − α`。对 `n` 次独立抽样，全部未命中的概率等于 `n` 个此类概率相乘。取补集就得到至少抽中一次有效配置的概率。

~~~math
P(\text{at least one hit})=1-(1-\alpha)^n,
\qquad 0\le\alpha\le1,\quad n\ge1.
~~~

当 `α = 0.1` 且 `n = 20` 时，命中概率约为 `0.878`。如果 `α = 0`，增加试验次数也无济于事。这个计算说明候选项会落在哪里。验证噪声仍可能让搜索错过已抽到的有效配置。

合理的惩罚强度可能跨越几个数量级。从 `[−6, 0]` 中均匀抽取 `u`，再令 `λ = 10ᵘ`，每个十倍区间的概率相等。因此，平均有六分之一的样本落入 `[0.001, 0.01]`。若希望评估零，需要单独加入该候选项。在拟合成本低且只调一个超参数时，可以先用粗粒度的对数网格，再在最低得分附近加密。粗搜可能错过很窄的最小值区域。保留部分预算扩大覆盖范围，并把每次加密也视为调参决策。

**贝叶斯优化**根据已观测的候选得分拟合一个概率近似模型，再根据预期提升和不确定性选择下一个候选项。如果每次拟合成本很高，且相近设置的得分存在关联，这样可以减少评估次数。如果拟合便宜，或有许多工作进程可以同时启动，独立试验更容易调度。**逐次减半**先给许多候选项分配少量资源，在每一阶段保留得分较好的候选项，再给它们增加迭代次数或训练数据量。它属于多保真方法，因为它在多个资源水平上比较拟合结果。如果早期排名能预测后期排名，就能节省计算。如果好的候选项学习较慢，它们可能在早期被淘汰。采用淘汰门槛前，先用少量完整预算的拟合核对早期排名。[Snoek 等，2012](https://papers.neurips.cc/paper_files/paper/2012/hash/05311655a15b75fab86956663e1819cd-Abstract.html) · [Jamieson 与 Talwalkar，2016](https://proceedings.mlr.press/v51/jamieson16.html)

## 分开调参与评估

候选项的验证得分含有抽样噪声。从许多候选项中取最小值，会偏向那些因噪声而得分偏低的设置。反复根据同一批验证结果修改模型，也会产生类似的乐观偏差。扩大搜索可能改善拟合得到的模型，同时使胜出的内层得分更难作为可靠的性能估计。

**嵌套交叉验证**给两个决策分配不同的数据。在每个外层训练分区内，从头运行内层交叉验证，包括所有自适应搜索与预处理。用该轮完整的外层训练分区重训选定流程，然后对未参与选择的外层验证行评分。汇总各轮外层损失，可以估计调参流程在外层训练样本规模下的表现。不同外层轮次可能选出不同的设置。如果还用外层结果比较多个流程并选出优胜者，其胜出的外层得分也会受到选择偏差影响。可以用预留测试集评估最终选择。[Varma 与 Simon，2006](https://pmc.ncbi.nlm.nih.gov/articles/PMC1397873/)

<figure>
  <img src="/images/ai/cross-validation/nested-cv-zh.svg" alt="每次外层划分只将外层训练行用于内层搜索和重训。外层验证数据只参与评分，最终测试集单独预留。" width="480" height="286">
  <figcaption>图 3。内层搜索在每个外层训练分区内选择设置。外层验证数据仅用于评分，预留测试集独立于内外两层循环。</figcaption>
</figure>

选定搜索方案后，在全部开发数据上重新运行该方案，包括此前用过的验证行。用选定的设置在这整组数据上重新拟合预处理状态和模型参数。只对预留测试集评分一次。如果测试结果促成了新的修改，应收集新的测试数据，再给出最终性能估计。

## 构建耗时预测算例

这个合成实验比较两种均使用七个候选项的搜索方法，判断哪种获得的预测损失估计值更低。基线采用按十倍间隔取值的网格，对照方法在对数尺度上均匀抽取七个惩罚强度。模拟器从 `[−1, 1]` 均匀抽取 120 个相互独立的工作负载 `x`，对 `10 + 8x + 3x²` 加上独立高斯噪声，噪声均值为零、标准差为一分钟。模型使用从 `x` 到 `x⁸` 的八列特征。拟合使用 96 条开发数据，并预留 24 条测试数据。两种搜索使用同一组四折外层划分，并在每个外层轮次中共用同一组三折内层划分。随机候选列表在交叉验证前确定，并在整个过程中重复使用。

每次拟合时，用 `Z` 表示形状为 `m × p` 的标准化训练矩阵，其中 `m` 是训练行数，`p = 8`。斜率向量 `β` 有 `p` 个元素。由于各列已经中心化，截距等于训练目标的均值。将训练目标减去该均值，得到长度为 `m` 的 `y_c`。平方损失下的训练均方误差就是经验风险。岭回归最小化该风险与 `λ` 乘以 `β` 的平方长度之和。把目标函数乘以 `m` 不会改变最优解。在 `Z` 后追加 `√(mλ) Iₚ`，恰好得到下式的惩罚项，其中 `Iₚ` 是 `p × p` 的单位矩阵，`0ₚ` 是长度为 `p` 的零向量。

~~~math
\left\|
\begin{bmatrix}Z\\ \sqrt{m\lambda}\,I_p\end{bmatrix}\beta-
\begin{bmatrix}y_c\\ 0_p\end{bmatrix}
\right\|_2^2
=\|Z\beta-y_c\|_2^2+m\lambda\|\beta\|_2^2.
~~~

增广系统共有 `m + p` 行。当只有一个特征，且 `m = 2`、`λ = 0.5` 时，追加的一行取值为 `1`，给平方和增加 `β²`。若训练折中某个特征恒定，就将该列的缩放因子设为一，以避免除以零。这里所有候选强度都为正，所以即使特征列线性相关，斜率解仍然唯一。脚本使用 Python 和 NumPy，无需数据文件。

~~~python
import numpy as np


def folds(n, k, seed):
    indices = np.random.default_rng(seed).permutation(n)
    blocks = np.array_split(indices, k)
    for i, valid in enumerate(blocks):
        train = np.concatenate(blocks[:i] + blocks[i + 1:])
        yield train, valid


def squared_errors(x_train, y_train, x_valid, y_valid, strength):
    # 用训练行学习变换。
    mean = x_train.mean(axis=0)
    scale = x_train.std(axis=0)
    scale = np.where(scale == 0, 1.0, scale)
    z_train = (x_train - mean) / scale
    z_valid = (x_valid - mean) / scale

    # 将目标值中心化，使截距不受惩罚。
    intercept = y_train.mean()
    m, p = z_train.shape
    matrix = np.vstack((z_train, np.sqrt(m * strength) * np.eye(p)))
    target = np.concatenate((y_train - intercept, np.zeros(p)))
    weights, *_ = np.linalg.lstsq(matrix, target, rcond=None)
    return (y_valid - (intercept + z_valid @ weights)) ** 2


def choose_strength(x, y, candidates, seed):
    splits = list(folds(len(y), 3, seed))
    scores = []
    for strength in candidates:
        total = sum(
            squared_errors(x[tr], y[tr], x[va], y[va], strength).sum()
            for tr, va in splits
        )
        scores.append(total / len(y))
    return candidates[np.argmin(scores)]


def run():
    rng = np.random.default_rng(42)
    workload = rng.uniform(-1, 1, 120)
    y = 10 + 8 * workload + 3 * workload**2 + rng.normal(0, 1, 120)
    x = workload[:, None] ** np.arange(1, 9)
    development, test = np.split(rng.permutation(len(y)), [96])

    searches = {
        "grid": np.logspace(-6, 0, 7),
        "random": 10.0 ** np.random.default_rng(8).uniform(-6, 0, 7),
    }
    x_dev, y_dev = x[development], y[development]
    outer = list(folds(len(y_dev), 4, 21))
    outer_mse = {}
    for name, candidates in searches.items():
        total = 0.0
        for fold, (tr, va) in enumerate(outer):
            strength = choose_strength(x_dev[tr], y_dev[tr], candidates, 30 + fold)
            total += squared_errors(
                x_dev[tr], y_dev[tr], x_dev[va], y_dev[va], strength
            ).sum()
        outer_mse[name] = total / len(y_dev)
        print(f"{name} outer MSE: {outer_mse[name]:.4f}")

    winner = min(outer_mse, key=outer_mse.get)
    strength = choose_strength(x_dev, y_dev, searches[winner], 50)
    test_mse = squared_errors(x_dev, y_dev, x[test], y[test], strength).mean()
    print(f"selected: {winner}, lambda={strength:.6g}")
    print(f"test MSE: {test_mse:.4f}")


if __name__ == "__main__":
    run()
~~~

以下是使用固定随机种子得到的实测输出。

~~~text
grid outer MSE: 1.1962
random outer MSE: 1.2438
selected: grid, lambda=0.001
test MSE: 1.1295
~~~

每个外层训练分区有 72 行，每次内层拟合使用其中 48 行。第一轮外层循环中，每种搜索先进行 21 次内层拟合，再在 72 行上重训一次，并对 24 条外层验证行评分。四轮外层循环合计每种搜索拟合 88 次。最终网格搜索在 96 条开发数据的不同划分上拟合 21 次，再用全部 96 行重训一次。测试均方误差来自重训后的 24 个测试预测。网格搜索在这次固定运行中胜出。单份模拟样本和一份随机候选列表无法给出两种策略的普遍优劣顺序。

## 用得分辅助工程决策

如果候选项的拟合成本高，先计算拟合次数并为重训预留预算，再扩大搜索范围。记录划分索引、候选分布、随机种子、指标和停止规则。如果两个候选项的分差小于合理划分之间的得分波动，可比较其预测延迟或内存占用。对于构建耗时预测，可以按仓库和工作负载大小检查误差。平均平方误差可能掩盖模型对最长构建持续低估的问题。

在高风险应用中，应在评估前明确验收阈值和错误代价。用目标人群和运行时段的数据验证，检查关键子群的错误情况，并为超出已验证条件的预测建立人工复核流程。仅凭单次历史数据划分的表现，无法验证数据采集方式改变后的性能。

## 学习检查

- 划分方式应复现预测任务中的独立性、分组关系和时间顺序。
- 依赖数据的变换须在每个训练分区内拟合。
- 搜索预算、采样分布和验证噪声都会影响选出的设置。
- 用内层折调参、外层折评价调参流程，最后用预留测试集评价重训模型。

### 练习

1. 三个验证折分别包含 8、8、4 行，均方误差分别为 2、3、5。求按行加权的交叉验证得分，以及三个折得分的简单平均。
2. 某团队想预测未见过的仓库的构建耗时。它先对全部行做标准化，再用全部标签选择特征，最后随机划分构建记录。指出三项使实验与目标一致的改动。
3. 在所选搜索分布下，有效区域的概率质量为 0.05。至少需要多少次独立抽样，才能以不低于 90% 的概率命中一次？解释最终选中的模型为何仍可能落在该区域之外。

### 参考解答

1. 各折的误差总和是 `8·2 + 8·3 + 4·5 = 60`，除以 20 得 `3.0`。简单平均为 `10/3`，约 `3.33`。
2. 按仓库划分。采用嵌套交叉验证时，内外两层都要按组划分。每次拟合仅用训练行估计缩放参数，并仅用训练标签重新选择特征。如果要进行最终测试，应当预留完整仓库。
3. 未命中概率须满足 `0.95ⁿ ≤ 0.10`。两边取对数再相除，得到 `n ≥ log(0.10)/log(0.95) ≈ 44.89`，因此 45 次抽样足够。区域内的候选项仍可能因为验证分数中的噪声而落选。

### 已查阅的参考文献

- James Bergstra 与 Yoshua Bengio（2012）。[Random Search for Hyper-Parameter Optimization](https://jmlr.org/papers/v13/bergstra12a.html)。*Journal of Machine Learning Research*，13，281–305。
- Sudhir Varma 与 Richard Simon（2006）。[Bias in error estimation when using cross-validation for model selection](https://pmc.ncbi.nlm.nih.gov/articles/PMC1397873/)。*BMC Bioinformatics*，7，91。
- Jasper Snoek、Hugo Larochelle 与 Ryan P. Adams（2012）。[Practical Bayesian Optimization of Machine Learning Algorithms](https://papers.neurips.cc/paper_files/paper/2012/hash/05311655a15b75fab86956663e1819cd-Abstract.html)。*Advances in Neural Information Processing Systems*，25。
- Kevin Jamieson 与 Ameet Talwalkar（2016）。[Non-stochastic Best Arm Identification and Hyperparameter Optimization](https://proceedings.mlr.press/v51/jamieson16.html)。*Proceedings of the 19th International Conference on Artificial Intelligence and Statistics*，51，240–248。

11.6 节《从头实现一个完整学习流程》将把划分、拟合与评估纳入同一个可复现的接口。
