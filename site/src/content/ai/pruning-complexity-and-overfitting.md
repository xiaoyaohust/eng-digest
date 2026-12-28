---
title: "Pruning, Complexity, and Overfitting"
description: "Measure tree complexity, compute weakest-link pruning by hand, and choose a subtree with cross-validation and the one-standard-error rule."
date: 2026-12-28T22:20:00Z
topic: "Decision Trees and Ensemble Learning"
order: 33
lang: en
socialTitle: "Pruning, Complexity, and Overfitting"
socialDescription: "Measure tree complexity, compute weakest-link pruning by hand, and choose a subtree with cross-validation and the one-standard-error rule."
socialImage:
  src: /images/ai/pruning-complexity-overfitting/social-en.png
  alt: "Pruning, Complexity, and Overfitting with training error falling and test error turning upward as leaves are added."
  width: 1200
  height: 630
tags: [artificial-intelligence, machine-learning, decision-trees, pruning, cross-validation]
draft: false
---

A hypothetical battery lab measures the capacity loss of 240 packs, each tested at one temperature and one charge rate. The data are synthetic, and the measurement noise has a standard deviation of 1.5 percentage points. The lab grows a regression tree until every leaf holds a single pack. The tree then has 240 leaves and a training error of exactly zero.

On 5,000 new packs from the same source, its mean squared error (MSE) is 5.050 squared percentage points. A version cut back to nine leaves has a training error of 1.997 and a test error of 2.995. The full tree encloses single noisy measurements in thin rectangles and repeats that noise for every new pack inside them.

By the end of this section, you should be able to do four things.

- Explain why training error falls as a tree grows while its leaf estimates become less reliable.
- Compare stopping rules with pruning, and recognize the horizon effect.
- Compute the effective penalty of each branch and derive a sequence of pruned trees by hand.
- Choose a pruned tree by cross-validation and the one-standard-error rule without leaking held-out data.

## Measure tree complexity

Three quantities describe the size of a tree. The leaf count `|T|` is the number of constants that the tree `T` fits. The depth `d` is the largest number of tests on any path, and it allows at most `2ᵈ` leaves. The smallest leaf size says how little evidence can support a prediction.

### Small leaves give noisy estimates

Consider a leaf `ℓ` with `N_ℓ` training samples. Suppose its region was fixed before the targets were observed, and each target in it equals a common mean `μ_ℓ` plus independent noise with variance `σ²`. The leaf predicts the sample mean `ȳ_ℓ`. A new target `Y` from the same region has its own independent noise.

~~~math
\begin{aligned}
\operatorname{Var}(\bar y_\ell)
&=\frac{1}{N_\ell^2}\sum_{i\in I_\ell}\sigma^2
=\frac{\sigma^2}{N_\ell}\\
\mathbb E\big[(Y-\bar y_\ell)^2\big]
&=\sigma^2+\frac{\sigma^2}{N_\ell}
\end{aligned}
~~~

Here `I_ℓ` is the set of sample indices in the leaf. The first error term is noise that no model can remove. The second is the variance of the estimate, which grows like `1/N_ℓ` as the leaf shrinks. A leaf with one sample doubles the error, from 2.25 to 4.5 in the battery data. In classification, an estimated class share `p` has variance `p(1 − p)/N_ℓ` under the same assumptions.

Large leaves have the opposite weakness. They average over places where the target differs, which adds bias. Growing a tree therefore exchanges [bias for variance](/ai/bias-variance-and-model-complexity/). The formula is optimistic for real trees, because greedy search uses the noisy targets to choose the regions.

### Training error always favors another split

In this section `t` denotes a node, and `R` denotes training error. For a regression tree, divide the squared error inside a node by `N`, the number of samples at the root. The error of a tree is the sum over its set of leaves.

~~~math
\begin{aligned}
R(t)&=\frac1N\sum_{i\in I_t}(y_i-\bar y_t)^2\\
R(T)&=\sum_{\ell\in\tilde T}R(\ell),\qquad |T|=|\tilde T|
\end{aligned}
~~~

With this scaling, `R(T)` is the training MSE. The previous section showed that a split with child weights `w_L` and `w_R` reduces the variance in a node by `w_L w_R (ȳ_L − ȳ_R)²`, which is never negative. A legal split therefore cannot raise `R(T)`, and it lowers `R(T)` whenever the child means differ. With noisy targets they almost always differ. Training error alone prefers the largest tree available.

<figure>
  <img src="/images/ai/pruning-complexity-overfitting/complexity-curve-en.svg" alt="Training and test MSE against leaf count on a logarithmic axis. Training error falls from 12.99 at one leaf to 0 at 240 leaves. Test error falls from 11.63 to 2.88 at 5 leaves, then rises to 5.05 at 240 leaves." width="460" height="420">
  <figcaption>Figure 1. Measured errors of the pruned trees derived from one full tree. Test error is lowest at five leaves, and the shading is an approximate guide. The test curve is drawn for diagnosis on synthetic data and played no part in choosing a tree.</figcaption>
</figure>

## Stop growth early

**Pre-pruning** refuses a split when a stopping rule applies. The names follow scikit-learn.

- `max_depth` limits the number of tests on a path.
- `min_samples_split` sets the smallest node that may be split.
- `min_samples_leaf` rejects splits that leave too few samples in a child.
- `min_impurity_decrease` requires each split to reduce `R(T)` by at least `δ`.
- `max_leaf_nodes` caps the leaf count and expands the most useful nodes first.

These rules save computation because the discarded branches are never built. Their thresholds are hyperparameters and need validation data.

A minimum-gain rule judges a split before seeing what the split makes possible. Take four points with label 0 at (0, 0) and (1, 1) and label 1 at (0, 1) and (1, 0). The root has `R(t) = 0.25`. Any first cut leaves both children half zeros and half ones, so its gain is 0, and every `δ > 0` stops the tree at the root. A second level of splits would bring the error to zero. This failure is the **horizon effect**, named for a search that cannot see past its next step. A depth limit of 2 would permit both levels here, but it grants the same depth to every part of the feature space, including parts that need only one test.

## Grow first, then remove branches

**Post-pruning** builds a large tree and then replaces selected branches with leaves. It can judge a split together with everything beneath it.

**Reduced-error pruning**, described by Quinlan, reserves a separate pruning set. In its usual bottom-up form, it visits each internal node after its descendants and replaces the branch with a leaf if the error on the pruning set does not increase. It withholds data from growth, and in a small dataset only a handful of pruning samples may reach a given branch.

### Charge for each leaf

**Minimal cost-complexity pruning**, developed for CART by Breiman and colleagues, uses the training samples to build a short list of candidate trees. Held-out data then choose from the list. The objective adds a penalty for size.

~~~math
R_\alpha(T)=R(T)+\alpha|T|
~~~

The coefficient `α ≥ 0` is the price of one leaf, in the units of `R`. At `α = 0` size is free. The candidates are the subtrees obtained from the full tree by collapsing branches, so all of them keep the same root.

Let `T_t` be the branch rooted at an internal node `t`, and let `{t}` be the single leaf that would replace it. The rest of the tree contributes equally to both options, so compare only this part. Collapsing is at least as good under the following condition.

~~~math
\begin{aligned}
R_\alpha(\{t\})&\le R_\alpha(T_t)\\
R(t)+\alpha&\le R(T_t)+\alpha|T_t|\\
R(t)-R(T_t)&\le \alpha\,(|T_t|-1)\\
\alpha&\ge g(t)=\frac{R(t)-R(T_t)}{|T_t|-1}
\end{aligned}
~~~

An internal node has `|T_t| ≥ 2`, so the division is valid and keeps the direction of the inequality. The numerator is the training error removed by the whole branch, and the denominator is the number of leaves it adds. The **effective penalty** `g(t)` is thus the average error reduction per extra leaf. In the four-point example, the root has `g(t) = (0.25 − 0)/(4 − 1) = 0.0833`. Its first split gains nothing, yet the branch survives for every `α` below 0.0833.

### Remove the weakest link

The node with the smallest `g(t)` is the first whose branch stops paying for itself as `α` rises. **Weakest-link pruning** repeats one step.

1. Start from the full tree and collapse every branch with `g(t) = 0`. Call the result `T₀` and set `α₀ = 0`.
2. Compute `g(t)` for all remaining internal nodes.
3. Set the next threshold to the smallest value, and collapse every node that attains it.
4. Repeat steps 2 and 3 until only the root remains.

Each collapse changes the ancestors of the collapsed node, which is why step 2 is repeated. The removed branch had the lowest reduction per leaf. An ancestor's average over its remaining leaves can only stay equal or rise, so the thresholds increase.

~~~math
\begin{gathered}
T_0\supset T_1\supset\cdots\supset T_m\\
0=\alpha_0<\alpha_1<\cdots<\alpha_m
\end{gathered}
~~~

Breiman and colleagues proved that for each `α ≥ 0` there is a unique smallest subtree that minimizes `R_α`, and that it is `T_k` whenever `α_k ≤ α < α_{k+1}`. The last tree, a single leaf, serves every `α ≥ α_m`. The number of subtrees can grow exponentially with the size of the tree, but only this nested list needs to be examined. The guarantee concerns training error plus the penalty, among subtrees of one greedy tree. It says nothing direct about error on new data.

## Prune a small tree by hand

Ten synthetic packs are tested at 5, 10, …, 50 °C. Their capacity losses, in percentage points, are 7, 5, 1, 3, 3, 5, 9, 11, 12, and 14. A greedy tree with at least two packs per leaf has four internal nodes and five leaves. Each leaf holds two targets that differ by 2, so its squared error is 2 and its `R` is 2/10 = 0.2. The last four columns of the table give `R(t)`, `R(T_t)`, `|T_t|`, and `g(t)`.

<div class="table-scroll" role="region" aria-label="Branch statistics of the small full tree" tabindex="0">

| Node | Test | Packs | Node error | Branch error | Leaves | Effective penalty |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `t₁` | Temperature ≤ 32.5 | 10 | 17.0 | 1.0 | 5 | 4.0 |
| `t₂` | Temperature ≤ 12.5 | 6 | 2.2 | 0.6 | 3 | 0.8 |
| `t₃` | Temperature ≤ 22.5 | 4 | 0.8 | 0.4 | 2 | **0.4** |
| `t₄` | Temperature ≤ 42.5 | 4 | 1.3 | 0.4 | 2 | 0.9 |

</div>

Node `t₂` is the left child of the root, `t₃` is a child of `t₂`, and `t₄` is the right child of the root. For `t₂`, the six targets have mean 4 and total squared error 22, so `R(t₂) = 2.2`. Its three leaves contribute 0.6, and `g(t₂) = (2.2 − 0.6)/(3 − 1) = 0.8`.

The weakest link is `t₃`. Collapsing it gives `T₁` with four leaves. Its former leaves contributed 0.4, and it now contributes 0.8 as a leaf. Both ancestors must be updated.

~~~math
\begin{aligned}
\alpha_1&=g(t_3)=0.4\\
g(t_2)&=\frac{2.2-(0.2+0.8)}{2-1}=1.2\\
g(t_1)&=\frac{17-1.4}{4-1}=5.2\\
\alpha_2&=g(t_4)=0.9
\end{aligned}
~~~

At the start, `t₂` had a smaller value than `t₄`. Now `t₄` is the weakest link. Collapsing it gives `T₂` with three leaves and `R(T₂) = 2.3`. The process then removes `t₂` at `α₃ = 1.2` and the root at `α₄ = (17 − 3.5)/(2 − 1) = 13.5`.

<figure>
  <img src="/images/ai/pruning-complexity-overfitting/weakest-link-en.svg" alt="Three trees. T0 has five leaves and node t3 is weakest at 0.4. T1 has four leaves, t2 has risen to 1.2, and node t4 is weakest at 0.9. T2 has three leaves, and node t2 is weakest at 1.2." width="460" height="574">
  <figcaption>Figure 2. The first two collapses. Each internal node shows its current effective penalty, each leaf shows its mean loss, and the orange node is the weakest link. Collapsing t₃ raises the value of its parent t₂ from 0.8 to 1.2.</figcaption>
</figure>

A direct check at `α = 1` gives costs of 6.0, 5.4, 5.3, 5.5, and 18.0 for `T₀` through `T₄`. The minimum is `T₂`, since 0.9 ≤ 1 < 1.2.

## Choose the penalty with held-out data

Training error cannot choose among the candidates, because it is smallest at `α = 0`. Use [cross-validation](/ai/cross-validation-and-hyperparameter-search/) on the training samples.

1. Grow and prune a tree on all `N` training samples. Take one value from each interval of its path. The usual choice is the geometric mean `√(α_k α_{k+1})`, with infinity for the last interval.
2. For each of `K` folds, grow and prune a new tree on the other folds. Score it on the held-out fold at every candidate `α`.
3. Average the fold errors at each `α`, choose a value, and use it to select a subtree from the path in step 1.

Because `R` is divided by the number of samples at the root, one `α` has a comparable meaning for the full sample and the smaller fold samples. Let `e_k(α)` be the MSE on fold `k`, with folds of equal size.

~~~math
\begin{aligned}
\widehat{\mathrm{Err}}(\alpha)
&=\frac1K\sum_{k=1}^{K}e_k(\alpha)\\
s^2(\alpha)
&=\frac{1}{K-1}\sum_{k=1}^{K}
\big(e_k(\alpha)-\widehat{\mathrm{Err}}(\alpha)\big)^2\\
\mathrm{SE}(\alpha)&=\frac{s(\alpha)}{\sqrt K}
\end{aligned}
~~~

The curve is often flat near its minimum, so a new assignment of samples to folds can move the minimizing `α` a long way. The **one-standard-error rule** (1-SE) accepts any candidate whose error is within one standard error of the minimum and selects the largest such `α`.

~~~math
\widehat{\mathrm{Err}}(\alpha)\le
\widehat{\mathrm{Err}}_{\min}+\mathrm{SE}_{\min}
~~~

Here `SE_min` is the standard error at the minimizing `α`. The result is the smallest tree whose score is close to the best. The fold errors share training samples and are correlated, so the standard error is approximate and the rule is a convention. It can underfit when the folds are few or noisy.

Step 2 must regrow each tree. If the full-data tree were pruned and then scored on a fold, that fold's targets would already have shaped its splits. The score would be too low, a form of [data leakage](/ai/why-data-leakage-distorts-evaluation/). In step 1 the full data supply only candidate values of `α`.

## Compare the choices in NumPy

This illustrative experiment asks how much pruning reduces test error, and how cost-complexity pruning (CCP) compares with a depth limit. It needs Python and NumPy. Temperatures are uniform on 0–50 °C and charge rates are uniform on 0.2–2.0C. Expected loss is 2 plus twice the charge rate, plus 6 when the pack is below 12 °C and charged faster than 1C, plus 5 above 36 °C.

Each run uses 240 training packs, ten folds, and 5,000 test packs drawn after every choice has been made. The baselines are the training mean and the full tree. The depth limit is chosen from 0 to 8 on the same folds. Greedy growth proceeds from the top, so cutting the full tree at depth `d` gives exactly the tree that a depth limit would have grown.

The feature matrix has shape `(n, 2)`. Each node is a dictionary, and `collapse` stores the `α` at which an internal node becomes a leaf. One annotated tree therefore represents the whole path, and `predict` stops at the first node whose price has been reached.

~~~python
import numpy as np


def grow(X, y, min_leaf=1, total=None):
    total = total or len(y)
    n, mean, n_left = len(y), y.mean(), np.arange(1, len(y))
    # "risk" is R(t): squared error in this node over the root sample size.
    node = {"mean": mean, "risk": np.sum((y - mean) ** 2) / total}
    best = (-1.0, None, None)
    for j in range(X.shape[1]):
        order = np.argsort(X[:, j], kind="stable")
        x, shift = X[order, j], np.cumsum(y[order] - mean)[:-1]
        gain = shift**2 * n / (n_left * (n - n_left))
        gain[(x[1:] == x[:-1]) | (np.minimum(n_left, n - n_left) < min_leaf)] = -1
        if len(gain) and gain.max() > best[0]:
            k = gain.argmax()
            best = (gain[k], j, (x[k] + x[k + 1]) / 2)
    if y.min() < y.max() and best[1] is not None:  # Zero gain is allowed.
        _, j, cut = best
        left = X[:, j] <= cut
        node.update(feature=j, cut=cut, collapse=np.inf, children=[
            grow(X[side], y[side], min_leaf, total) for side in (left, ~left)])
    return node


def collect_links(node, links):
    # Return R(T_t) and |T_t|. Record g(t) for each branch still standing.
    if node.get("collapse", 0) < np.inf:
        return node["risk"], 1
    (r1, n1), (r2, n2) = (collect_links(c, links) for c in node["children"])
    links.append((max(0.0, (node["risk"] - r1 - r2) / (n1 + n2 - 1)), node))
    return r1 + r2, n1 + n2


def weakest_links(root):
    # Store in each internal node the alpha at which it becomes a leaf.
    alphas = [0.0]
    while collect_links(root, links := [])[1] > 1:
        weakest = max(alphas[-1], min(g for g, _ in links))
        for g, node in links:
            if g <= weakest + 1e-12:
                node["collapse"] = weakest
        if weakest > alphas[-1]:
            alphas.append(weakest)
    return np.array(alphas)


def predict(node, X, alpha=0.0, depth=np.inf):
    if node.get("collapse", 0) <= alpha or depth == 0:
        return np.full(len(X), node["mean"])
    left = X[:, node["feature"]] <= node["cut"]
    out = np.empty(len(X))
    for side, child in zip((left, ~left), node["children"]):
        out[side] = predict(child, X[side], alpha, depth - 1)
    return out


def leaves(node, alpha=0.0, depth=np.inf):
    if node.get("collapse", 0) <= alpha or depth == 0:
        return 1
    return sum(leaves(c, alpha, depth - 1) for c in node["children"])


def mse(y, prediction):
    return np.mean((y - prediction) ** 2)


# Worked example: capacity loss of ten packs at ten temperatures.
temps = np.arange(5.0, 55.0, 5.0)[:, None]
loss = np.array([7.0, 5, 1, 3, 3, 5, 9, 11, 12, 14])
small = grow(temps, loss, min_leaf=2)
print("alpha  Leaves   R(T)")
for a in weakest_links(small):
    print(f"{a:5.2f} {leaves(small, a):7d} {mse(loss, predict(small, temps, a)):6.2f}")

corners = np.array([[0.0, 0], [0, 1], [1, 0], [1, 1]])
xor = grow(corners, np.array([0.0, 1, 1, 0]))
gain = xor["risk"] - sum(child["risk"] for child in xor["children"])
print(f"XOR root: one-step gain {gain:.4f}, collapse alpha {weakest_links(xor)[-1]:.4f}")


def draw(rng, n):
    X = rng.uniform([0, 0.2], [50, 2.0], size=(n, 2))
    temp, rate = X.T
    signal = 2 + 2 * rate + 6 * ((temp < 12) & (rate > 1)) + 5 * (temp > 36)
    return X, signal + rng.normal(0, 1.5, n)


def experiment(seed, n=240, folds=10):
    rng = np.random.default_rng(seed)
    X, y = draw(rng, n)
    full = grow(X, y)
    alphas = weakest_links(full)
    # One candidate inside each interval of the path, and infinity for the root.
    grid = np.append(np.sqrt(alphas[:-1] * alphas[1:]), np.inf)
    settings = [(a, np.inf) for a in grid] + [(0.0, d) for d in range(9)]
    fold = rng.permutation(n) % folds
    errors = np.empty((folds, len(settings)))
    for k in range(folds):
        held = fold == k
        tree = grow(X[~held], y[~held])  # Regrow and reprune without fold k.
        weakest_links(tree)
        errors[k] = [mse(y[held], predict(tree, X[held], *s)) for s in settings]
    cv, se = errors.mean(axis=0), errors.std(axis=0, ddof=1) / np.sqrt(folds)
    m = len(grid)
    best = int(cv[:m].argmin())
    simple = int(np.flatnonzero(cv[:m] <= cv[best] + se[best]).max())
    depth = m + int(cv[m:].argmin())
    # The test points are drawn after every choice has been made.
    X_test, y_test = draw(rng, 5000)
    table = [(leaves(full, *settings[i]), mse(y, predict(full, X, *settings[i])),
              cv[i], mse(y_test, predict(full, X_test, *settings[i])))
             for i in (m - 1, 0, depth, best, simple)]
    curve = {"full": full, "X": X, "y": y, "X_test": X_test, "y_test": y_test,
             "grid": grid, "cv": cv[:m], "se": se[:m], "best": best,
             "simple": simple, "depth": depth - m}
    return np.array(table), curve


names = ["Root mean", "Full tree", "Depth limit", "CCP minimum", "CCP 1-SE"]
table, curve = experiment(seed=42)
best, simple = curve["best"], curve["simple"]
print(f"\nSeed 42: depth limit {curve['depth']}, minimum CV {curve['cv'][best]:.3f}"
      f" with SE {curve['se'][best]:.3f}")
print(f"alpha minimum {curve['grid'][best]:.4f}, alpha 1-SE {curve['grid'][simple]:.4f}")
print("Model        Leaves   Train      CV    Test")
for name, row in zip(names, table):
    print(f"{name:12s} {row[0]:6.0f} {row[1]:7.3f} {row[2]:7.3f} {row[3]:7.3f}")
repeats = np.array([experiment(seed)[0] for seed in range(20)])
print("\nMean of 20 new datasets")
print("Model        Leaves   Train      CV    Test")
for name, row in zip(names, repeats.mean(axis=0)):
    print(f"{name:12s} {row[0]:6.1f} {row[1]:7.3f} {row[2]:7.3f} {row[3]:7.3f}")
test = repeats[:, :, 3]
print("CCP minimum below depth limit:", np.sum(test[:, 3] < test[:, 2]), "of 20")
print("CCP 1-SE below CCP minimum:", np.sum(test[:, 4] < test[:, 3]), "of 20")
~~~

The local run printed the following output.

~~~text
alpha  Leaves   R(T)
 0.00       5   1.00
 0.40       4   1.40
 0.90       3   2.30
 1.20       2   3.50
13.50       1  17.00
XOR root: one-step gain 0.0000, collapse alpha 0.0833

Seed 42: depth limit 4, minimum CV 2.866 with SE 0.332
alpha minimum 0.0956, alpha 1-SE 0.6536
Model        Leaves   Train      CV    Test
Root mean         1  12.986  13.099  11.630
Full tree       240   0.000   4.870   5.050
Depth limit      15   1.790   3.069   3.216
CCP minimum       9   1.997   2.866   2.995
CCP 1-SE          5   2.605   3.138   2.879

Mean of 20 new datasets
Model        Leaves   Train      CV    Test
Root mean       1.0  11.389  11.512  11.639
Full tree     240.0   0.000   4.883   4.899
Depth limit    10.8   2.060   3.058   3.151
CCP minimum     6.6   2.224   2.956   3.070
CCP 1-SE        5.2   2.447   3.101   3.164
CCP minimum below depth limit: 14 of 20
CCP 1-SE below CCP minimum: 4 of 20
~~~

<figure>
  <img src="/images/ai/pruning-complexity-overfitting/cv-one-se-en.svg" alt="Ten-fold cross-validation MSE with one-standard-error bars against alpha on a logarithmic axis, with test MSE as a dashed line. The minimum is 2.866 at alpha 0.0956 with 9 leaves. The one-standard-error choice is 3.138 at alpha 0.6536 with 5 leaves, below the limit of 3.198." width="460" height="450">
  <figcaption>Figure 3. Cross-validation scores for the seed 42 dataset. Bars show one standard error on each side. The shaded band ends at the minimum plus one standard error, and the 1-SE choice is the rightmost point inside it.</figcaption>
</figure>

On the first dataset, the minimum score is 2.866 and its standard error is 0.332, so the limit is 3.198. The largest `α` under this limit keeps five leaves. It splits at rate 1.003 and at temperatures 12.363, 36.105, and 36.234, close to the values 1, 12, and 36 that generated the data. The noise variance of 2.25 is a floor for the expected test error of any model, and the five-leaf tree reaches 2.879.

The averages over 20 new datasets give a more cautious picture. Every pruned tree is far better than the full tree. CCP at the minimum averages 3.070 against 3.151 for the depth limit, and it wins on 14 of 20 datasets. The 1-SE rule averages 5.2 leaves and has a slightly higher test error, 3.164. It beats the minimum on only 4 datasets, so its good result with seed 42 is not typical. These results describe one synthetic source, and other data could reverse the ranking.

## Judge the pruned tree

<div class="table-scroll" role="region" aria-label="Comparison of three approaches to limiting tree size" tabindex="0">

| Property | Pre-pruning | Reduced-error pruning | Cost-complexity pruning |
| --- | --- | --- | --- |
| Controls | Depth, node size, or gain per split | Error on a pruning set | Price `α` per leaf |
| Data needed | Validation data for the thresholds | A separate pruning set | Cross-validation or a validation set |
| Computation | Lowest per tree | One full tree and one pass | One full tree and path per fold, plus one |
| Horizon effect | High for minimum-gain rules | Low, since branches are judged after growth | Low, since `g(t)` covers the whole branch |
| Suitable when | Data are large or memory is tight | Samples are plentiful | Samples are limited and a compact tree is wanted |

</div>

**Pruning can only subtract.** Every candidate is a subtree of one greedy tree. If the root split is poor, all candidates with more than one leaf contain it. Refitting on resampled data shows whether the top splits are stable.

**The error measure matters in classification.** Trees are usually grown with Gini or entropy. The traditional choice for `R(t)` during pruning is the misclassification rate, which matches a goal of correct labels. It produces many ties, and it removes a branch whose leaves predict the same class with different probabilities. Weighted impurity, the scikit-learn choice, gives credit for those differences. Prefer it when the leaf shares will be used as probabilities, and then check their [calibration](/ai/evaluation-metrics-decision-thresholds-and-probability-calibration/).

**A short tree still needs review.** In medical triage or credit approval, a simplified tree may merge a small group with a larger one that behaves differently. Evaluate the final tree once on an untouched test set, report errors for each relevant group, and compare the selected rules across resamples. Qualified people should approve the rules and be able to override individual decisions.

## References

**Consulted**

- scikit-learn developers, [Decision Trees](https://scikit-learn.org/stable/modules/tree.html), user guide, section on minimal cost-complexity pruning.
- Therneau and Atkinson (2026), [An Introduction to Recursive Partitioning Using the RPART Routines](https://cran.r-project.org/web/packages/rpart/vignettes/longintro.pdf), Section 4.

**Further reading**

- Breiman, Friedman, Olshen, and Stone (1984), [Classification and Regression Trees](https://doi.org/10.1201/9781315139470).
- Quinlan (1987), [Simplifying Decision Trees](https://doi.org/10.1016/S0020-7373%2887%2980053-6), International Journal of Man-Machine Studies 27(3), 221–234.
- Hastie, Tibshirani, and Friedman (2009), [The Elements of Statistical Learning](https://hastie.su.domains/ElemStatLearn/), second edition, Section 9.2.

## Takeaways

- A legal split never raises training error, so the size of a tree must be chosen with held-out data.
- A minimum-gain rule can stop before a valuable second split, while `g(t)` scores the whole branch.
- Weakest-link pruning collapses the branch with the lowest error reduction per extra leaf, updates its ancestors, and yields a nested list of trees.
- The 1-SE rule selects the smallest tree whose cross-validation score is within one standard error of the best, sometimes at a small cost in accuracy.

## Exercises

1. A root `t₁` has `R(t₁) = 12.0`. Its right child is a leaf with `R = 3.0`. Its left child `t₂` has `R(t₂) = 5.0` and splits into a leaf with `R = 1.0` and a node `t₃` with `R(t₃) = 2.0`. The two leaves of `t₃` have `R = 0.7` each. Compute the full pruning path, and find the best subtree at `α = 1.5`.
2. Cross-validation gives the scores below for five values of the penalty `α`. Identify the choices made by the minimum and by the 1-SE rule. A colleague proposes to skip the folds and select the `α` with the lowest training error. Another proposes to grow one tree on all the data and score its pruned versions on each fold. Explain the problem with each proposal.

<div class="table-scroll" role="region" aria-label="Hypothetical cross-validation scores for exercise 2" tabindex="0">

| Penalty | Leaves | CV error | Standard error |
| ---: | ---: | ---: | ---: |
| 0 | 40 | 4.60 | 0.50 |
| 0.05 | 14 | 3.20 | 0.30 |
| 0.12 | 8 | 3.00 | 0.28 |
| 0.40 | 5 | 3.25 | 0.30 |
| 0.90 | 3 | 3.50 | 0.40 |

</div>

3. A tree with `min_impurity_decrease = 0.02` returns a single leaf. On the same data, cost-complexity pruning with cross-validation keeps six leaves and has a much lower validation error. Name the likely cause, and describe two measurements on the full tree that would test your explanation.

### Answer guidance

1. The full tree has four leaves and `R(T₀) = 5.4`. Initially `g(t₃) = (2.0 − 1.4)/1 = 0.6`, `g(t₂) = (5.0 − 2.4)/2 = 1.3`, and `g(t₁) = (12.0 − 5.4)/3 = 2.2`. Collapse `t₃` at `α₁ = 0.6`, which gives `R(T₁) = 6.0`. Then `g(t₂) = (5.0 − 3.0)/1 = 2.0` and `g(t₁) = (12.0 − 6.0)/2 = 3.0`, so `t₂` collapses at `α₂ = 2.0` and `R(T₂) = 8.0`. The root follows at `α₃ = 12.0 − 8.0 = 4.0`. At `α = 1.5` the costs are 11.4, 10.5, 11.0, and 13.5, so `T₁` is best.
2. The minimum is 3.00 at `α = 0.12`. The limit is 3.00 + 0.28 = 3.28, so the 1-SE rule selects `α = 0.40` with five leaves. Training error is lowest at `α = 0`, so the first proposal always returns the full tree. In the second, every fold helped to choose the splits on which it is scored, so the errors are too low and favor large trees.
3. The horizon effect is likely. Compare the one-step gain of the root with its `g(t)`. A gain below 0.02 combined with a much larger `g(t)` means that the value lies in later splits. Also record the gains at the second level, which should be large within each child.

Pruning reduces the variance of one tree, but a small change in the data can still alter its top splits and everything below them. The next section, **Bagging and Random Forests**, reduces this variance by averaging many trees grown on resampled data.
