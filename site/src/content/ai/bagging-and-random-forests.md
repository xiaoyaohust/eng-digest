---
title: "Bagging and Random Forests"
description: "Derive the variance floor of averaged trees, lower it with random feature subsets, and estimate error from out-of-bag samples in NumPy."
date: 2026-12-29T04:40:00Z
topic: "Decision Trees and Ensemble Learning"
order: 34
lang: en
socialTitle: "Bagging and Random Forests"
socialDescription: "Derive the variance floor of averaged trees, lower it with random feature subsets, and estimate error from out-of-bag samples in NumPy."
socialImage:
  src: /images/ai/bagging-random-forests/social-en.png
  alt: "Bagging and Random Forests with two variance curves that flatten at different floors as trees are added."
  width: 1200
  height: 630
tags: [artificial-intelligence, machine-learning, decision-trees, bagging, random-forests]
draft: false
---

A hypothetical battery lab predicts the capacity loss of a pack from 18 sensor channels. It grows a deep regression tree on 240 synthetic packs, with at least five packs per leaf. It then deletes five packs at random and grows the tree again. Over 100 such deletions, the predictions for new packs move by 1.74 percentage points, measured as a root mean square.

A split near the root decides which samples every later split sees, so a small change at the top alters the structure below it. Pruning removes unstable lower branches, but it adds bias and leaves the top splits exposed. This section keeps the trees deep and averages many of them.

By the end of this section, you should be able to do four things.

- Construct bootstrap samples and compute the share of data that each one leaves out.
- Derive the variance of an average of correlated trees and identify the part that more trees cannot remove.
- Explain how random feature subsets at each node reduce the correlation between trees.
- Compute an out-of-bag prediction by hand and judge when the resulting error estimate can be trusted.

## Resample the training set

Averaging needs trees that differ, and the lab has only one training set `D` with `n` samples. A **bootstrap sample** `D_b` is made by drawing `n` samples from `D` uniformly **with replacement**. Some samples appear several times and others are absent. Repeating this gives `B` samples of size `n`, indexed by `b = 1, …, B`.

A single draw misses sample `i` with probability `1 − 1/n`. The `n` draws are independent, so the probabilities multiply.

~~~math
\begin{aligned}
P(i\notin D_b)
&=\Big(1-\frac1n\Big)^n\\
&\xrightarrow{\,n\to\infty\,}e^{-1}\approx0.368
\end{aligned}
~~~

The probability is already 0.335 for `n = 6`, 0.349 for `n = 10`, and 0.367 for `n = 240`. Each tree therefore sees about 63.2% of the distinct samples, and the other 36.8% are **out-of-bag** (OOB) for that tree.

## Average the trees

**Bagging**, short for bootstrap aggregating, grows one tree on each bootstrap sample and combines the results. Let `f_b(x)` be the prediction of tree `b` for the input `x`, a vector of `p` features. For regression, the ensemble takes the mean.

~~~math
f_{\text{bag}}(x)=\frac1B\sum_{b=1}^{B}f_b(x)
~~~

For classification, the trees either vote for a class or average their estimated class probabilities.

### Correlated trees leave a variance floor

Fix one input `x` and imagine repeating the whole procedure on new training sets from the same source. Each `f_b(x)` is then a random variable. The trees follow the same recipe, so they share a variance `σ²`, and any two of them have the same correlation `ρ`. If the trees were independent, the mean would have variance `σ²/B`, which falls to zero.

Bagged trees are not independent, because their bootstrap samples come from the same `D`. An unusual training set shifts all of them in the same direction, which makes `ρ` nonnegative. Expanding the variance of the sum gives `B` variance terms, each equal to `σ²`, and `B(B − 1)` covariance terms for ordered pairs, each equal to `ρσ²`.

~~~math
\begin{aligned}
&\operatorname{Var}\big(f_{\text{bag}}(x)\big)\\
&=\frac{1}{B^2}\Big[\sum_{b}\operatorname{Var}(f_b)
+\sum_{b\ne c}\operatorname{Cov}(f_b,f_c)\Big]\\
&=\frac{1}{B^2}\big[B\sigma^2+B(B-1)\rho\sigma^2\big]\\
&=\frac{\sigma^2}{B}+\rho\sigma^2-\frac{\rho\sigma^2}{B}\\
&=\rho\sigma^2+\frac{1-\rho}{B}\sigma^2
\end{aligned}
~~~

The second term vanishes as `B` grows. The first term stays, however many trees are added. The table evaluates the formula for `σ² = 1` and two illustrative correlations.

<div class="table-scroll" role="region" aria-label="Ensemble variance for two correlations and five ensemble sizes" tabindex="0">

| Correlation | B = 1 | B = 10 | B = 50 | B = 200 | B → ∞ |
| --- | ---: | ---: | ---: | ---: | ---: |
| `ρ = 0.7` | 1.0000 | 0.7300 | 0.7060 | 0.7015 | 0.7000 |
| `ρ = 0.25` | 1.0000 | 0.3250 | 0.2650 | 0.2538 | 0.2500 |

</div>

For `ρ = 0.7` and `B = 10`, the variance is `0.7 + 0.3/10 = 0.73`. Another 190 trees lower the variance by only 0.0285. Reducing the correlation to 0.25 with the same ten trees lowers it by 0.405.

<figure>
  <img src="/images/ai/bagging-random-forests/variance-floor-en.svg" alt="Ensemble variance against the number of trees on a logarithmic axis, for a single-tree variance of 1. The curve for correlation 0.7 falls from 1 to 0.7015 at 200 trees, just above its floor of 0.7. The curve for correlation 0.25 falls to 0.2538, just above its floor of 0.25." width="460" height="400">
  <figcaption>Figure 1. The formula evaluated for <code>σ² = 1</code>. Dashed lines mark the floors <code>ρσ²</code>. Adding trees moves along a curve, while lowering the correlation moves to a lower curve.</figcaption>
</figure>

### Averaging leaves the bias in place

The expected value of a mean of identically distributed trees equals the expected value of one tree. Averaging therefore does not correct the [bias](/ai/bias-variance-and-model-complexity/) of its trees. That bias can be slightly higher than the bias of a tree grown on all of `D`, because a bootstrap sample contains fewer distinct samples.

Deep trees have low bias and high variance, so averaging acts on their main weakness. A linear regression with many samples and few features is already stable, and its bootstrap refits average to almost the same line. In classification, voting can make a poor classifier worse, a result Breiman showed in the original bagging paper.

## Decorrelate the trees with random feature subsets

Suppose one channel predicts the target far better than the rest. Greedy search selects it at the root of almost every bootstrap tree, and similar splits follow. The trees repeat each other's decisions, `ρ` stays high, and the floor stays high with it.

A **random forest** changes one step of tree growing. At each internal node, it draws `m` of the `p` features at random without replacement and searches for the best split among those `m` candidates only. The next node makes a fresh draw. Everything else follows bagging, so `m = p` gives bagged trees.

<figure>
  <img src="/images/ai/bagging-random-forests/bagging-vs-forest-en.svg" alt="A training set of six packs yields three bootstrap samples with repeated packs, and the omitted packs are marked as out-of-bag. Below, a bagged tree searches all six features at each of three nodes and uses feature 1 at the root. A random forest tree searches a different pair of features at each node. Both ensembles average their trees." width="460" height="632">
  <figcaption>Figure 2. Both methods grow trees in parallel on bootstrap samples. They differ in the features searched at each node. Filled squares are candidates, and the outlined square is the chosen feature. The draws are illustrative.</figcaption>
</figure>

Drawing at every node matters. If a tree received one subset for its whole life, a tree without the strong channel could never use it. With `p = 18` and `m = 6`, a given channel is absent from one node's draw with probability `1 − 6/18 = 2/3`. It is absent from all five nodes on a path with probability `(2/3)⁵ ≈ 0.13`. Most paths still get access to the strong channel, but at different depths and after different splits.

The value of `m` balances two effects. A small `m` lowers `ρ`, but it also forces some nodes to split on weak features, which can raise the bias of each tree. It can move `σ²` in either direction. Common starting points are `⌊√p⌋` for classification and `⌊p/3⌋` for regression, the defaults in the R package `randomForest`. The regressor in scikit-learn defaults to all `p` features, which its documentation describes as equivalent to bagged trees. Set `max_features` explicitly and tune it on validation data.

The number of trees `B` plays a different role. As `B` grows, the ensemble approaches a fixed average and its test error settles at a limit, so adding trees does not normally cause overfitting. Training time, memory, and prediction time grow linearly with `B`.

## Estimate error from the omitted samples

For sample `i`, collect the trees that did not train on it and average only those. Let `I` contain the samples that have at least one such tree.

~~~math
\begin{aligned}
S_i&=\{b: i\notin D_b\}\\
f_{\text{OOB}}(x_i)&=\frac{1}{|S_i|}\sum_{b\in S_i}f_b(x_i)\\
\mathrm{Err}_{\text{OOB}}
&=\frac{1}{|I|}\sum_{i\in I}\big(y_i-f_{\text{OOB}}(x_i)\big)^2
\end{aligned}
~~~

For classification, replace the average with a vote and the squared error with the error rate.

### Work through six packs

Six synthetic packs have one feature, temperature, and five trees are limited to a single split.

<div class="table-scroll" role="region" aria-label="Five bootstrap samples and their single-split trees" tabindex="0">

| Tree | Packs drawn | Cut (°C) | Left mean | Right mean |
| --- | --- | ---: | ---: | ---: |
| 1 | 1, 1, 2, 4, 5, 5 | 24.5 | 2.667 | 10.333 |
| 2 | 2, 3, 3, 4, 6, 6 | 28.0 | 4.667 | 11.667 |
| 3 | 1, 2, 3, 5, 5, 6 | 31.0 | 3.667 | 11.667 |
| 4 | 1, 2, 2, 4, 4, 6 | 24.5 | 3.333 | 10.333 |
| 5 | 2, 3, 4, 4, 5, 6 | 28.0 | 4.500 | 10.500 |

</div>

<div class="table-scroll" role="region" aria-label="Out-of-bag predictions for six packs" tabindex="0">

| Pack | Temperature (°C) | Loss | OOB trees | OOB prediction | Squared error |
| --- | ---: | ---: | --- | ---: | ---: |
| 1 | 8 | 2 | 2, 5 | 4.583 | 6.674 |
| 2 | 15 | 4 | none | none | none |
| 3 | 22 | 5 | 1, 4 | 3.000 | 4.000 |
| 4 | 34 | 9 | 3 | 11.667 | 7.111 |
| 5 | 40 | 11 | 2, 4 | 11.000 | 0.000 |
| 6 | 48 | 13 | 1 | 10.333 | 7.111 |

</div>

Pack 3 is absent from trees 1 and 4. At 22 °C it falls in the left leaf of both, so its OOB prediction is `(2.667 + 3.333)/2 = 3.000`, and its squared error is `(5 − 3)² = 4`. Pack 2 was drawn for every tree and is skipped. The OOB error is the mean over the remaining five packs, `24.896/5 = 4.979`. Averaging all five trees on their own training packs gives 2.121, which is lower because most trees had already seen the answers.

### Conditions for a trustworthy estimate

A sample has no OOB tree with probability of about `0.632ᴮ`, which is 0.10 for five trees and about `10⁻¹⁰` for 50. Each OOB prediction also uses only about `0.37B` trees, so with a small `B` the OOB error overstates the error of the full ensemble. With enough trees, OOB error is usually close to a [K-fold cross-validation](/ai/cross-validation-and-hyperparameter-search/) estimate and needs no additional fits.

The estimate relies on omitted samples being independent of the drawn ones. If the lab records several rows per pack, copies of one pack fall on both sides, and the OOB error is too low. Draw whole packs instead. Time-ordered data have a similar problem, because trees trained on later records help predict earlier ones. If OOB error was used to choose `m` or other settings, evaluate the chosen forest once on an untouched test set.

## Compare the ensembles in NumPy

This illustrative experiment asks whether feature subsets lower the correlation enough to improve on bagging. It requires Python and NumPy. Three hidden conditions, heat, charge rate, and damp, are each read by one accurate sensor and five noisier ones, which gives `p = 18`. Heat dominates the loss, and the target noise has a standard deviation of 3 percentage points.

The baselines are a single tree and bagging with `m = 18`. The experiment uses 20 training sets of 240 packs, 100 trees per ensemble, and a fixed test set of 1,000 packs. `votes` has shape `(100, 240)`, with one row per tree, and `test` has shape `(100, 1000)`.

Repeated training sets make `ρ` measurable at a fixed input. The variance among trees within a forest estimates `(1 − ρ)σ²`. The variance of the forest mean between training sets estimates the full formula, so subtracting the first quantity divided by `B` leaves the floor `ρσ²`. This differs from the correlation of two trees' outputs across packs, which is high whenever both trees follow the same signal.

~~~python
import numpy as np


def grow(X, y, m, rng, min_leaf=5, depth=np.inf):
    n, node = len(y), {"mean": y.mean()}
    if n < 2 * min_leaf or depth == 0 or y.min() == y.max():
        return node
    # Random forest step: this node may search only m of the p features.
    pool = rng.choice(X.shape[1], size=m, replace=False)
    order = np.argsort(X[:, pool], axis=0, kind="stable")
    x = np.take_along_axis(X[:, pool], order, axis=0)
    shift = np.cumsum(y[order] - y.mean(), axis=0)[:-1]
    n_left = np.arange(1, n)[:, None]
    gain = shift**2 / (n_left * (n - n_left))
    small = np.minimum(n_left, n - n_left) < min_leaf
    gain[(x[1:] == x[:-1]) | small] = -1
    k, j = np.unravel_index(gain.argmax(), gain.shape)
    if gain[k, j] < 0:
        return node
    feature, cut = pool[j], (x[k, j] + x[k + 1, j]) / 2
    left = X[:, feature] <= cut
    node.update(feature=feature, cut=cut, children=[
        grow(X[side], y[side], m, rng, min_leaf, depth - 1) for side in (left, ~left)])
    return node


def predict(node, X):
    if "cut" not in node:
        return np.full(len(X), node["mean"])
    left, out = X[:, node["feature"]] <= node["cut"], np.empty(len(X))
    for side, child in zip((left, ~left), node["children"]):
        out[side] = predict(child, X[side])
    return out


def running_mean(values, use):
    # Row b averages the first b + 1 trees, counting only entries where use is true.
    count = np.cumsum(use, axis=0)
    total = np.cumsum(np.where(use, values, 0.0), axis=0)
    return np.divide(total, count, out=np.full(total.shape, np.nan), where=count > 0)


# Hand example: row b lists the packs drawn for tree b, numbered from 0.
temps = np.array([8.0, 15, 22, 34, 40, 48])[:, None]
loss = np.array([2.0, 4, 5, 9, 11, 13])
draws = np.array([[0, 0, 1, 3, 4, 4], [1, 2, 2, 3, 5, 5], [0, 1, 2, 4, 4, 5],
                  [0, 1, 1, 3, 3, 5], [1, 2, 3, 3, 4, 5]])
rng = np.random.default_rng(0)
stumps = [grow(temps[d], loss[d], 1, rng, min_leaf=1, depth=1) for d in draws]
votes = np.array([predict(tree, temps) for tree in stumps])
out = np.array([~np.isin(np.arange(6), d) for d in draws])
oob = running_mean(votes, out)[-1]
print("OOB trees     ", out.sum(axis=0))
print("OOB prediction", np.round(oob, 3))
print(f"OOB MSE {np.nanmean((loss - oob) ** 2):.3f}, "
      f"training MSE {np.mean((loss - votes.mean(axis=0)) ** 2):.3f}")

P, NOISE = 18, 3.0


def draw(rng, n):
    # Three hidden conditions, each read by one accurate and five noisy sensors.
    hidden = rng.normal(size=(n, 3))
    scale = np.tile([0.2] + [0.6] * 5, 3)
    X = np.repeat(hidden, 6, axis=1) + scale * rng.normal(size=(n, P))
    heat, rate, damp = hidden.T
    signal = 12 + 3 * heat + 1.2 * rate + 1.2 * damp + (heat > 0) * rate
    return X, signal + rng.normal(0, NOISE, n)


def forest(X, y, X_test, m, trees, rng):
    votes, test, out, roots = [], [], [], []
    for _ in range(trees):
        rows = rng.integers(len(y), size=len(y))  # n draws with replacement.
        tree = grow(X[rows], y[rows], m, rng)
        votes.append(predict(tree, X))
        test.append(predict(tree, X_test))
        out.append(~np.isin(np.arange(len(y)), rows))
        roots.append(tree["feature"])
    return np.array(votes), np.array(test), np.array(out), np.array(roots)


X_test, y_test = draw(np.random.default_rng(999), 1000)

# How much does one tree move when five of 240 packs are deleted?
rng = np.random.default_rng(1)
X, y = draw(rng, 240)
base = predict(grow(X, y, P, rng), X_test)
moves = []
for _ in range(100):
    keep = rng.permutation(240)[5:]
    moves.append(np.mean((predict(grow(X[keep], y[keep], P, rng), X_test) - base) ** 2))
print(f"\nDeleting 5 of 240 packs moves predictions "
      f"by {np.sqrt(np.mean(moves)):.2f} (RMS)")

SIZES, SETS, TREES = (1, 3, 6, 12, 18), 20, 100
single, tests, oobs, means, inner, heat_root = [], {}, {}, {}, {}, {}
for m in SIZES:
    tests[m], oobs[m], means[m], inner[m], heat_root[m] = [], [], [], [], []
for seed in range(SETS):
    rng = np.random.default_rng(100 + seed)
    X, y = draw(rng, 240)
    single.append(np.mean((y_test - predict(grow(X, y, P, rng), X_test)) ** 2))
    for m in SIZES:
        votes, test, out, roots = forest(X, y, X_test, m, TREES, rng)
        path = running_mean(test, np.ones(test.shape, bool))
        tests[m].append(np.mean((y_test - path) ** 2, axis=1))
        oobs[m].append(np.nanmean((y - running_mean(votes, out)) ** 2, axis=1))
        means[m].append(path[-1])
        inner[m].append(test.var(axis=0, ddof=1).mean())  # Estimates (1 - rho) sigma2.
        heat_root[m].append(np.mean(roots == 0))

print(f"Single tree test MSE {np.mean(single):.2f}")
print("  m  root    rho  sigma2  floor   rest    OOB   test")
summary = {}
for m in SIZES:
    # Between training sets, Var(mean) = rho sigma2 + (1 - rho) sigma2 / B.
    spread, trees = np.var(means[m], axis=0, ddof=1).mean(), np.mean(inner[m])
    floor = spread - trees / TREES
    test, out = np.mean(tests[m], axis=0)[-1], np.mean(oobs[m], axis=0)[-1]
    summary[m] = (np.mean(heat_root[m]), floor / (floor + trees), floor + trees,
                  floor, test - spread, out, test)
    print(f"{m:3d} {summary[m][0]:5.2f} {summary[m][1]:6.3f} "
          + " ".join(f"{v:6.2f}" for v in summary[m][2:]))
print("  B bag OOB    test  RF OOB    test")
for b in (1, 5, 10, 25, 50, 100):
    row = [np.mean(c[m], axis=0)[b - 1] for m in (18, 6) for c in (oobs, tests)]
    print(f"{b:3d} " + " ".join(f"{v:7.2f}" for v in row))
wins = sum(a[-1] < b[-1] for a, b in zip(tests[6], tests[18]))
print(f"RF with m = 6 beats bagging on {wins} of {SETS} training sets")

# Far outside the training range: every heat sensor reads 8, all others 0.
hot = np.zeros((1, P))
hot[0, :6] = 8
_, far, _, _ = forest(X, y, hot, 6, TREES, rng)
print(f"Heat 8: signal 36.00, forest {far.mean():.2f}, "
      f"largest training loss {y.max():.2f}")
~~~

The following output is from a local run.

~~~text
OOB trees      [2 0 2 1 2 1]
OOB prediction [ 4.583    nan  3.    11.667 11.    10.333]
OOB MSE 4.979, training MSE 2.121

Deleting 5 of 240 packs moves predictions by 1.74 (RMS)
Single tree test MSE 18.18
  m  root    rho  sigma2  floor   rest    OOB   test
  1  0.06  0.035   9.23   0.32  10.99  11.87  11.40
  3  0.15  0.059   8.94   0.53  10.07  11.25  10.69
  6  0.30  0.075   9.08   0.68   9.92  11.24  10.68
 12  0.50  0.098   9.40   0.92   9.88  11.43  10.89
 18  0.69  0.112   9.53   1.07   9.88  11.51  11.03
  B bag OOB    test  RF OOB    test
  1   20.25   20.63   19.04   18.44
  5   16.30   12.69   15.57   12.19
 10   14.10   11.78   13.82   11.44
 25   12.31   11.30   12.03   10.98
 50   11.72   11.12   11.53   10.77
100   11.51   11.03   11.24   10.68
RF with m = 6 beats bagging on 19 of 20 training sets
Heat 8: signal 36.00, forest 17.40, largest training loss 23.99
~~~

In the second block, `root` is the share of trees that split on the accurate heat sensor first. The column `rest` is the test error minus the ensemble variance, so it contains noise and squared bias.

<figure>
  <img src="/images/ai/bagging-random-forests/measured-errors-en.svg" alt="Two panels. The upper panel shows test and out-of-bag error against the number of trees. At 100 trees, bagging has test error 11.03 and out-of-bag error 11.51, and the random forest with six candidate features has 10.68 and 11.24. A single tree has 18.18. The lower panel shows the estimated correlation rising from 0.035 at one candidate feature to 0.112 at 18." width="460" height="640">
  <figcaption>Figure 3. Measured averages over 20 synthetic training sets. Solid lines show test error, and dashed lines show OOB error. The lower panel gives the estimated correlation for each number of candidate features.</figcaption>
</figure>

Averaging accounts for most of the gain. The single tree has a test error of 18.18, and bagging reaches 11.03. Reducing `m` from 18 to 6 cuts the accurate heat sensor's share of root splits from 0.69 to 0.30, the correlation from 0.112 to 0.075, and the floor from 1.07 to 0.68. Test error falls to 10.68, and the forest beats bagging on 19 of the 20 training sets.

The gain is small because these trees have low correlation even under bagging. At `m = 1` the floor is lowest, at 0.32, but `rest` rises from 9.88 to 10.99 and the test error of 11.40 is worse than bagging. The results at `m = 3` and `m = 6` are too close to rank.

At 100 trees, OOB error is above test error by 0.48 for bagging and 0.56 for the forest. Fewer trees per OOB prediction explain part of this gap, and the two errors use different packs. These results describe one synthetic source, and other data may favor a different `m`.

## Judge when a forest fits

<div class="table-scroll" role="region" aria-label="Pruned tree, bagged trees, and random forest compared" tabindex="0">

| Property | Single pruned tree | Bagged trees | Random forest |
| --- | --- | --- | --- |
| Bias | Raised by pruning | Close to a deep tree | Close to a deep tree, higher when `m` is too small |
| Variance | High near the root | Lower, limited by `ρσ²` | Usually lowest, because `ρ` falls |
| Correlation between trees | Not applicable | Higher when a few features dominate | Reduced by the choice of `m` |
| Readability | One set of rules | No single set of rules | No single set of rules |
| Training | One tree and its pruning path | Parallel across trees | Parallel, with fewer features searched per node |
| Prediction cost | One path | `B` paths | `B` paths |
| Suitable conditions | Rules must be read and checked | Few features, or most features relevant | Many related features on tabular data |

</div>

**Forests cannot extrapolate**. A regression leaf returns a mean of training targets, and the forest averages those means. No prediction can leave the range of the training targets. In the last line of the output, all heat sensors read 8, far beyond the training data. The generating formula gives 36.00, the forest predicts 17.40, and the largest training loss is 23.99. Compare incoming features with their training ranges, and use a model with an explicit trend when extrapolation is required.

**A small `m` struggles with many irrelevant features**. With 1,000 features of which five are informative, `m = 31` leaves a node without any informative candidate about 85% of the time. At `m = 333` this share falls to about 13%. Raise `m` or remove irrelevant features, using only the training part of each fold for that choice.

**Votes and averaged probabilities can disagree**. If three trees give a fault probability of 0.9, 0.4, and 0.4, two of three vote for normal, while the mean of 0.567 indicates a fault. Averaging also pulls estimates away from 0 and 1, since every tree would have to agree to reach either end. Check [calibration](/ai/evaluation-metrics-decision-thresholds-and-probability-calibration/) on held-out data before using these values as probabilities.

**Hundreds of deep trees have operating costs**. Each prediction follows `B` paths, and the model stores every node. When latency or memory is limited, plot validation error against `B` and stop where the curve flattens. When a person must read the rule, a pruned tree may be preferable despite a higher error.

**An OOB score is insufficient for high-risk use**. A credit or medical model needs a separate test set that matches deployment, errors reported for each relevant group, and a calibration check. Qualified staff should review uncertain cases and have the authority to override the model.

## References

**Consulted**

- Breiman (1996), [Bagging Predictors](https://doi.org/10.1007/BF00058655), Machine Learning 24(2), 123–140. Consulted in its 1994 technical report version.
- Breiman (2001), [Random Forests](https://doi.org/10.1023/A:1010933404324), Machine Learning 45(1), 5–32. Consulted in its January 2001 manuscript version.
- scikit-learn developers, [Ensembles](https://scikit-learn.org/stable/modules/ensemble.html) and [RandomForestRegressor](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestRegressor.html).
- The R package [randomForest](https://search.r-project.org/CRAN/refmans/randomForest/html/randomForest.html), reference manual.

**Further reading**

- Hastie, Tibshirani, and Friedman (2009), [The Elements of Statistical Learning](https://hastie.su.domains/ElemStatLearn/), second edition, Section 8.7 and Chapter 15.

## Takeaways

- A bootstrap sample leaves out about 36.8% of the distinct samples, and those samples can test the tree that never saw them.
- The variance of `B` averaged trees is `ρσ² + (1 − ρ)σ²/B`, so more trees cannot lower it below `ρσ²`.
- A random forest lowers `ρ` by drawing `m` candidate features at every node, and a very small `m` adds bias.
- OOB error needs enough trees and independent samples, and tuning on it creates a need for a separate test set.
- Regression forests cannot predict outside the range of their training targets.

## Exercises

1. At a fixed input, the trees of a bagged ensemble have `σ² = 4` and `ρ = 0.5`. Compute the ensemble variance for `B = 25` and for `B → ∞`. A smaller `m` changes the values to `σ² = 4.4` and `ρ = 0.3` and raises the squared bias by 0.5. Decide whether the change lowers the expected error at `B = 25`.
2. A sample with target 10 was drawn 1, 0, 2, 0, and 0 times for trees 1 to 5. The trees predict 9, 13, 10, 12, and 8. Compute its OOB prediction and squared error, then repeat the calculation with all five trees. Next, suppose the dataset holds eight nearly identical rows for every pack. Explain what happens to the OOB error and how to repair the procedure.
3. A colleague draws `m = 6` of 18 features once per tree and keeps that subset for all its nodes. One channel carries most of the signal. Calculate the expected share of trees that never use it, and predict the effect on bias. The colleague then applies a correctly built forest to packs at 55 °C, although the training data end at 40 °C and loss rises with temperature. Describe the error you expect and one check that would detect the problem.

### Answer guidance

1. For `B = 25`, the variance is `0.5 × 4 + 0.5 × 4/25 = 2.08`, and the limit is 2.00. After the change it is `0.3 × 4.4 + 0.7 × 4.4/25 = 1.4432`. Adding the bias increase gives 1.9432, which is below 2.08, so the expected error falls by about 0.14. It is also below the limit of 2.00, which more bagged trees could not pass.
2. Trees 2, 4, and 5 are out-of-bag. Their mean is `(13 + 12 + 8)/3 = 11`, with squared error 1. All five trees average 10.4, with squared error 0.16, but two of them trained on this sample. With eight similar rows per pack, a tree that omits one row has almost certainly seen another row of the same pack, so the OOB error is too low. Draw packs with replacement, include all rows of each drawn pack, and treat a row as OOB only when its whole pack is absent.
3. The channel is missing from `1 − 6/18`, or two thirds, of the trees. Those trees must rely on weaker channels at every node, so their bias rises, and averaging does not remove it. At 55 °C the forest returns averages of training losses from the warmest region, so it is likely to predict too low. Compare each incoming temperature with the training range and flag packs outside it. Validation on a held-out block of the hottest packs would also reveal the error.

Averaging reduces the variance of trees that are already accurate on average. When each tree is too simple and the shared error is mostly bias, the average keeps that error. The next section, **Boosting and Gradient Boosted Trees**, builds trees in sequence so that each new tree corrects the errors left by the earlier ones.
