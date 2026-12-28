---
title: "How Decision Trees Partition Data"
description: "Turn threshold tests into regions, compute Gini, entropy, and variance gains by hand, and build a greedy decision tree in NumPy."
date: 2026-12-28T19:39:00Z
topic: "Decision Trees and Ensemble Learning"
order: 32
lang: en
socialTitle: "How Decision Trees Partition Data"
socialDescription: "Turn threshold tests into regions, compute Gini, entropy, and variance gains by hand, and build a greedy decision tree in NumPy."
socialImage:
  src: /images/ai/decision-tree-partitions/social-en.png
  alt: "How Decision Trees Partition Data with a feature space cut into three rectangles."
  width: 1200
  height: 630
tags: [artificial-intelligence, machine-learning, decision-trees, classification, regression]
draft: false
---

A hypothetical battery lab charges ten packs and records the temperature, the charge rate, and whether a fault appears. A rate of 1C would fill a pack in one hour. In this synthetic dataset, packs fail when they are cold and when they are charged quickly.

<div class="table-scroll" role="region" aria-label="Ten synthetic battery charging tests" tabindex="0">

| Pack | Temperature (°C) | Charge rate (C) | Outcome |
| --- | ---: | ---: | --- |
| 1 | 4 | 0.5 | Fault |
| 2 | 8 | 0.9 | Fault |
| 3 | 14 | 1.1 | Normal |
| 4 | 18 | 1.5 | Fault |
| 5 | 22 | 1.8 | Fault |
| 6 | 26 | 0.6 | Normal |
| 7 | 30 | 1.0 | Normal |
| 8 | 34 | 0.4 | Normal |
| 9 | 38 | 1.6 | Fault |
| 10 | 42 | 0.8 | Normal |

</div>

The segment joining faulty packs 1 and 9 crosses the segment joining normal packs 3 and 6, so no straight line in the temperature–rate plane separates the two outcomes. Two threshold tests do separate them. A rate above 1.3 indicates a fault, and among the slower charges a temperature of 11 °C or less indicates a fault. A decision tree learns tests of this kind from data.

By the end of this section, you should be able to do four things.

- Convert a decision tree into the regions it defines, and read a prediction from either form.
- Compute the Gini, entropy, and squared-error gain of a candidate split.
- Implement the greedy threshold search and state its computational cost.
- Recognize data on which single-feature, one-step-ahead splitting performs poorly.

## From tests to regions

Let `x ∈ ℝᵈ` be a feature vector with entries `x₁, …, x_d`. Each internal node of a binary tree tests one feature. For a numeric or ordered feature the test is `x_j ≤ t` for a threshold `t`. For a categorical feature it is `x_j ∈ S` for a subset `S` of the categories. Points that pass go left and the others go right.

A leaf is reached by passing or failing every test on its path. With numeric features, those conditions together describe a box whose sides are parallel to the feature axes, possibly unbounded in some directions. Every point follows exactly one path, so the `L` leaf regions `R₁, …, R_L` cover the space without overlapping. The tree predicts one constant in each region.

~~~math
\hat f(x)=\sum_{\ell=1}^{L} c_\ell\,\mathbf 1\{x\in R_\ell\}
~~~

The indicator `𝟏{·}` is 1 when its condition holds and 0 otherwise, so exactly one term survives. In a regression tree, `c_ℓ` is the mean training target in the region. In a classification tree, the leaf stores the class proportions of its training samples and predicts the most common class. Those proportions can also be compared with a [cost-based decision threshold](/ai/evaluation-metrics-decision-thresholds-and-probability-calibration/).

<figure>
  <img src="/images/ai/decision-tree-partitions/partition-tree-en.svg" alt="Left, the temperature and charge rate plane is cut at rate 1.3 and then, below that line, at 11 °C, giving regions R1, R2, and R3. Right, the matching tree tests the rate first and the temperature second, with leaf fault counts 3/3, 2/2, and 0/5." width="520" height="348">
  <figcaption>Figure 1. Each internal node draws one edge in the plane, and each leaf owns one rectangle. The temperature test applies only to packs that passed the rate test, so its edge stops at rate 1.3.</figcaption>
</figure>

Choosing the best tree is a combinatorial problem because features, thresholds, and tree shapes all interact. Hyafil and Rivest proved that finding a binary tree with the fewest expected tests to identify an object is NP-complete, and other formulations of the optimal tree problem are hard as well. CART, the classification and regression tree method, uses **top-down greedy recursive binary splitting**. It selects the best single split for the current node, sends the samples to two children, and repeats inside each child without revisiting earlier splits.

## Score a split

### Class impurity

Suppose node `m` contains `N_m` training samples with indices in the set `I_m`, and labels take `K` values. The proportion of class `k` is a count divided by the node size.

~~~math
p_{mk}=\frac{1}{N_m}\sum_{i\in I_m}\mathbf 1\{y_i=k\}
~~~

A useful split produces children with less mixed labels. Gini impurity `G` and entropy `H` measure the mixture.

~~~math
\begin{aligned}
G(m)&=\sum_{k=1}^{K}p_{mk}(1-p_{mk})\\
&=1-\sum_{k=1}^{K}p_{mk}^2\\
H(m)&=-\sum_{k=1}^{K}p_{mk}\log_2 p_{mk}
\end{aligned}
~~~

The second form of Gini follows from `Σ p_mk = 1`. Draw two samples from the node with replacement. The sum of squares is the probability that their labels match, so Gini is the probability that they differ. It is also the expected error rate of labeling samples at random with the node's own proportions. Entropy is the average information in a label, measured in bits, with `0 log₂ 0` taken as 0. Both measures are zero in a pure node and largest when all classes are equally common.

Let `I` stand for either measure. A split on feature `j` at threshold `t` sends `N_L` samples to child `m_L` and `N_R` samples to child `m_R`. Its gain is the parent impurity minus the average child impurity, weighted by child size.

~~~math
\begin{aligned}
\Delta I(m;j,t)={}&I(m)-\frac{N_L}{N_m}I(m_L)\\
&-\frac{N_R}{N_m}I(m_R)
\end{aligned}
~~~

The weights keep a tiny pure child from outranking a large improvement elsewhere. With entropy, this quantity is the **information gain**, the mutual information between the test result and the label within the node.

### Why error rate is a weak guide

Write `w_L = N_L / N_m` and `w_R = N_R / N_m`, and let `p_m` be the vector of class proportions. Counting samples shows that the parent proportions are the weighted average of the child proportions. For a concave function `I`, Jensen's inequality then gives a nonnegative gain.

~~~math
\begin{aligned}
p_m&=w_L\,p_L+w_R\,p_R\\
I(p_m)&\ge w_L\,I(p_L)+w_R\,I(p_R)
\end{aligned}
~~~

Gini and entropy are strictly concave, so the inequality is strict whenever the two children have different proportions. Any split that changes the class mixture earns a positive gain. The misclassification error of a majority vote is `min(p, 1 − p)` for two classes, where `p` is the share of one class. This function is linear on each side of 1/2. When both children keep the parent's majority class, the average lies on the same straight line and the gain is exactly zero.

<figure>
  <img src="/images/ai/decision-tree-partitions/impurity-curves-en.svg" alt="Gini, half the entropy, and misclassification error against the fault share p. All are zero at the ends and 0.5 in the middle. Splitting a node at p = 2/7 into children at 0 and 1/2 gains 0 under error and 0.1224 under Gini." width="460" height="520">
  <figcaption>Figure 2. Entropy is halved so that all three curves peak at 0.5. In the lower panels, the dashed chord gives the weighted child impurity at the parent's share. The chord lies on the error curve and below the Gini curve.</figcaption>
</figure>

### Squared error for regression

For numeric targets, measure a node by the mean squared error of its best constant `c`.

~~~math
\begin{aligned}
0&=\frac{d}{dc}\sum_{i\in I_m}(y_i-c)^2=-2\sum_{i\in I_m}(y_i-c)\\
c&=\bar y_m,\qquad
L(m)=\frac{1}{N_m}\sum_{i\in I_m}(y_i-\bar y_m)^2
\end{aligned}
~~~

The sum is a convex quadratic in `c`, so the mean `ȳ_m` is its minimizer and `L(m)` is the target variance within the node. The gain `ΔL` has the same weighted form as `ΔI`. Splitting the parent variance into variation within and between the children simplifies it.

~~~math
\begin{aligned}
\Delta L&=w_L(\bar y_L-\bar y_m)^2\\
&\quad+w_R(\bar y_R-\bar y_m)^2\\
\bar y_L-\bar y_m&=w_R(\bar y_L-\bar y_R)\\
\bar y_R-\bar y_m&=w_L(\bar y_R-\bar y_L)\\
\Delta L&=w_Lw_R(\bar y_L-\bar y_R)^2
\end{aligned}
~~~

The last line uses `w_L + w_R = 1`. A regression split scores well when the child means are far apart and neither child is tiny. For targets 2, 3, 10, and 11, cutting in the middle gives means 2.5 and 10.5 and gain `0.5 × 0.5 × 8² = 16`, out of a parent variance of 16.25. For labels coded 0 and 1, the variance is `p(1 − p)`, half the binary Gini impurity, so the two criteria select the same splits.

<div class="table-scroll" role="region" aria-label="Comparison of splitting criteria" tabindex="0">

| Criterion | Node value | Task | Behavior | Main limitation |
| --- | --- | --- | --- | --- |
| Gini | `2p(1 − p)` for two classes | Classification | Strictly concave, no logarithm | Looks one split ahead |
| Entropy | `−p log₂ p − (1 − p) log₂(1 − p)` | Classification | Strictly concave, steep near pure nodes | Looks one split ahead |
| Misclassification error | `min(p, 1 − p)` | Reporting tree errors | Piecewise linear | Zero gain for many useful splits |
| Mean squared error | Variance of `y` | Regression | Rewards separated means | Outliers can dominate a split |

</div>

## Work through the battery data

The root contains five faults and five normal packs, so its Gini impurity is 0.5, its entropy is 1 bit, and its error is 0.5. Consider the cut at rate 1.3. The left child has two faults among seven packs, and the right child has three faults among three.

~~~math
\begin{aligned}
G(m_L)&=1-(2/7)^2-(5/7)^2=20/49\\
\Delta G&=0.5-\tfrac{7}{10}\cdot\tfrac{20}{49}-\tfrac{3}{10}\cdot 0\\
&=0.2143\\
H(m_L)&=-\tfrac27\log_2\tfrac27-\tfrac57\log_2\tfrac57\\
&=0.8631\\
\Delta H&=1-\tfrac{7}{10}(0.8631)-\tfrac{3}{10}\cdot 0\\
&=0.3958
\end{aligned}
~~~

The other candidates follow in the same way. Counts list faults, then normal packs.

<div class="table-scroll" role="region" aria-label="Gains of three root splits" tabindex="0">

| Root cut | Left counts | Right counts | Gini gain | Entropy gain | Error gain |
| --- | --- | --- | ---: | ---: | ---: |
| Temperature ≤ 11 | 2, 0 | 3, 5 | 0.1250 | 0.2365 | 0.2000 |
| Temperature ≤ 24 | 4, 1 | 1, 4 | 0.1800 | 0.2781 | 0.3000 |
| Rate ≤ 1.3 | 2, 5 | 3, 0 | **0.2143** | **0.3958** | 0.3000 |

</div>

Gini and entropy both choose the rate. Error rate ties the last two cuts because each leaves two packs misclassified, even though the rate cut finishes a pure region and leaves only seven packs to resolve. After this split the plane has two regions, above and below rate 1.3. In the lower region, temperature 11 isolates the two remaining faults and yields the three rectangles of Figure 1.

That lower node also contains a zero-gain case. Cutting it at 28 °C leaves two faults and two normal packs on the left and three normal packs on the right. Both the parent and the children misclassify two of seven packs, so the error gain is 0. The Gini gain is `20/49 − (4/7)(1/2) = 0.1224`, as in Figure 2.

## Search the candidate splits

Between two adjacent observed values of a numeric feature, every threshold produces the same training partition. Sort the distinct values and test the midpoint of each adjacent pair. For classification with Gini or entropy, the search can skip midpoints inside a run of samples with the same label, since concavity places the best cut at an end of the run. Tied feature values with mixed labels must stay together as one group.

After sorting, a single pass updates the left counts and obtains the right counts by subtraction. For `n` samples in a node, sorting `d` features costs `O(d n log n)` and scanning them costs `O(d n)` for a fixed number of classes. Nodes at one depth contain at most `N` samples in total. A balanced tree has about `log₂ N` levels, so sorting again at every node costs `O(d N log² N)` overall. Sorting once and preserving the order in each child lowers this to `O(d N log N)`. A tree that removes one sample at a time can have `N − 1` levels.

A categorical feature with `C` values has `2^(C−1) − 1` ways to form two nonempty groups. For two classes or squared error, Breiman and colleagues showed that sorting categories by their mean target and checking the `C − 1` cuts along that order finds an optimal grouping. Once the category totals are known, this takes `O(C log C)` time. With more than two classes, this ordering result does not apply in general.

A feature that offers many candidate cuts has more chances to match noise. An identifier with one value per sample is the extreme case, since grouping its categories by label produces pure children and tells us nothing about new identifiers. This **high-cardinality bias** also favors continuous features over binary ones when neither carries signal.

Splits depend on numeric features only through their order. A strictly increasing transformation, such as a change of units or the logarithm of a positive feature, leaves the available training partitions and their gains unchanged, so trees do not require standardized inputs. Midpoints can shift relative to the data, and a new point that falls between two training values may change sides. For missing values, CART can use a **surrogate split**, a test on another feature that closely reproduces the primary split. Other implementations learn a default branch during training or treat missing as its own category.

## Measure the partitions in NumPy

This illustrative experiment asks how the criterion and the depth limit affect a tree on two boundaries. It needs Python and NumPy. The script checks the hand calculations, then draws 2,400 synthetic points uniformly from the square `[−1, 1]²`, using 400 for training and 2,000 for validation. In the disk problem, points with `x₁² + x₂² < 0.5` are positive. In the diagonal problem, points with `x₂ > x₁` are positive. The labels contain no noise. A least-squares linear classifier serves as the baseline. Validation scores show the effect of depth, and no model is selected from them.

The feature matrix has shape `(n, 2)`, and labels are 0 or 1, so a node's mean label is its positive share. Each internal node is a tuple holding the feature index, the threshold, and two subtrees. Each leaf is a single number.

~~~python
import numpy as np


def gini(p):
    return 2 * p * (1 - p)


def entropy(p):
    q = np.stack([p, 1 - p])
    return -np.sum(q * np.log2(np.where(q > 0, q, 1)), axis=0)


def error(p):
    return np.minimum(p, 1 - p)


def split_gains(x, y, impurity):
    # Sort once, then read every left-child count from a prefix sum.
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    n, n_left = len(y), np.arange(1, len(y))
    left = np.cumsum(y)[:-1]
    right = y.sum() - left
    children = n_left * impurity(left / n_left)
    children += (n - n_left) * impurity(right / (n - n_left))
    distinct = x[1:] > x[:-1]
    cuts = (x[1:] + x[:-1]) / 2
    return cuts[distinct], (impurity(y.mean()) - children / n)[distinct]


def best_split(X, y, impurity):
    best = (1e-12, None, None)  # Demand a gain above rounding error.
    for j in range(X.shape[1]):
        cuts, gains = split_gains(X[:, j], y, impurity)
        if len(cuts) and gains.max() > best[0]:
            best = (float(gains.max()), j, float(cuts[gains.argmax()]))
    return best


def grow(X, y, impurity, depth):
    if depth == 0 or y.min() == y.max():
        return float(y.mean())
    _, j, t = best_split(X, y, impurity)
    if j is None:
        return float(y.mean())
    left = X[:, j] <= t
    return (j, t, grow(X[left], y[left], impurity, depth - 1),
            grow(X[~left], y[~left], impurity, depth - 1))


def predict(tree, X):
    if isinstance(tree, float):
        return np.full(len(X), tree)
    j, t, left, right = tree
    return np.where(X[:, j] <= t, predict(left, X), predict(right, X))


def leaves(tree):
    return 1 if isinstance(tree, float) else leaves(tree[2]) + leaves(tree[3])


def accuracy(score, y):
    return np.mean((score >= 0.5) == y)


# Columns are temperature, charge rate, and fault label.
packs = np.array([
    [4, 0.5, 1], [8, 0.9, 1], [14, 1.1, 0], [18, 1.5, 1], [22, 1.8, 1],
    [26, 0.6, 0], [30, 1.0, 0], [34, 0.4, 0], [38, 1.6, 1], [42, 0.8, 0],
])
X, y = packs[:, :2], packs[:, 2]
slow = X[:, 1] <= 1.3
print("Cut                 Gini Entropy   Error")
for label, rows, j, t in [
    ("root: temp 11", slow | ~slow, 0, 11), ("root: temp 24", slow | ~slow, 0, 24),
    ("root: rate 1.3", slow | ~slow, 1, 1.3), ("then: temp 28", slow, 0, 28),
]:
    results = [split_gains(X[rows, j], y[rows], f) for f in (gini, entropy, error)]
    print(f"{label:16s}", *(f"{gain[np.isclose(cuts, t)][0]:7.4f}" for cuts, gain in results))
print("Tree:", grow(X, y, gini, depth=2))
changed = X.copy()
changed[8, 1] = 0.7  # Alter one recorded charge rate.
print("Changed root:", "gain %.4f, feature %d, cut %.1f" % best_split(changed, y, gini))
corners = np.array([[0, 0], [0, 1], [1, 0], [1, 1]])
print("XOR root feature:", best_split(corners, np.array([0, 1, 1, 0]), gini)[1])

points = np.random.default_rng(42).uniform(-1, 1, size=(2400, 2))
train, valid = points[:400], points[400:]
rules = {
    "disk": lambda Z: (np.sum(Z**2, axis=1) < 0.5).astype(int),
    "diagonal": lambda Z: (Z[:, 1] > Z[:, 0]).astype(int),
}
print("Data     Model    Depth Leaves   Train   Valid")
for name, rule in rules.items():
    y_train, y_valid = rule(train), rule(valid)
    # Baseline: least squares on an intercept and the two features.
    A, B = (np.column_stack([np.ones(len(Z)), Z]) for Z in (train, valid))
    w = np.linalg.lstsq(A, y_train, rcond=None)[0]
    print(f"{name:8s} linear       -      -"
          f" {accuracy(A @ w, y_train):7.4f} {accuracy(B @ w, y_valid):7.4f}")
    for impurity in (gini, entropy):
        for depth in (2, 4, 6, 12):
            tree = grow(train, y_train, impurity, depth)
            print(f"{name:8s} {impurity.__name__:7s} {depth:6d} {leaves(tree):6d}"
                  f" {accuracy(predict(tree, train), y_train):7.4f}"
                  f" {accuracy(predict(tree, valid), y_valid):7.4f}")
~~~

The local run printed the following output. In the printed tree, feature 0 is temperature and feature 1 is charge rate.

~~~text
Cut                 Gini Entropy   Error
root: temp 11     0.1250  0.2365  0.2000
root: temp 24     0.1800  0.2781  0.3000
root: rate 1.3    0.2143  0.3958  0.3000
then: temp 28     0.1224  0.2917  0.0000
Tree: (1, 1.3, (0, 11.0, 1.0, 0.0), 1.0)
Changed root: gain 0.1800, feature 0, cut 24.0
XOR root feature: None
Data     Model    Depth Leaves   Train   Valid
disk     linear       -      -  0.6275  0.6145
disk     gini         2      4  0.7800  0.7475
disk     gini         4     10  0.9650  0.9145
disk     gini         6     18  0.9900  0.9225
disk     gini        12     20  1.0000  0.9315
disk     entropy      2      4  0.7800  0.7475
disk     entropy      4     10  0.9650  0.9145
disk     entropy      6     18  0.9900  0.9210
disk     entropy     12     21  1.0000  0.9350
diagonal linear       -      -  0.9800  0.9770
diagonal gini         2      4  0.9000  0.8675
diagonal gini         4     13  0.9825  0.9345
diagonal gini         6     18  0.9975  0.9415
diagonal gini        12     19  1.0000  0.9425
diagonal entropy      2      4  0.8325  0.8275
diagonal entropy      4     11  0.9600  0.9105
diagonal entropy      6     14  0.9875  0.9315
diagonal entropy     12     17  1.0000  0.9440
~~~

<figure>
  <img src="/images/ai/decision-tree-partitions/measured-partitions-en.svg" alt="Four measured partitions. On the disk at depth 4, both criteria give the same 10 leaves and validation accuracy 0.9145. On the diagonal, Gini at depth 2 gives 0.8675, entropy at depth 2 gives 0.8275, and Gini at depth 6 gives 18 leaves and 0.9415." width="460" height="590">
  <figcaption>Figure 3. Fitted regions over the 400 training points. Orange regions predict the positive class. With greater depth, the tree follows the diagonal with a staircase of horizontal and vertical edges.</figcaption>
</figure>

On the disk, the linear baseline predicts the negative class for every point, while a tree with ten leaves encloses the positive region and reaches 0.9145 on validation data. Gini and entropy build the same tree at depths 2 and 4. On the diagonal, they agree on the root and then separate. In the right half, entropy cuts `x₂` near −0.02 to obtain a pure child, leaving the other child with a positive share of 0.51. Gini cuts near 0.46 and leaves shares of 0.09 and 0.76. Gini validates better at depth 2, and entropy is slightly ahead at depth 12. One sample on two synthetic problems gives no general ranking of the criteria.

The diagonal also shows the cost of **axis-aligned bias**. The linear model fits three coefficients and scores 0.9770, while the tree uses 18 leaves to reach 0.9415. To see why, approximate the diagonal of a unit square with `k` equal steps. Each step misclassifies two right triangles with legs `1/(2k)`, a total area of `1/(4k²)`. Summing over `k` steps gives `1/(4k)`, so halving the error takes twice as many steps.

## Judge where a tree fits

Greedy search can miss a pattern that needs two cooperating splits. In the XOR problem, the points (0, 0) and (1, 1) have label 0, and (0, 1) and (1, 0) have label 1. Any single cut leaves both children evenly mixed, so every root gain is zero. The script stops there, although a tree of depth 2 classifies all four points. Lookahead, constructed features, or permission to make a zero-gain split can expose such interactions.

Trees also have high variance. If the recorded rate of pack 9 changes from 1.6 to 0.7, the root of the battery tree moves from rate 1.3 to temperature 24, and everything below it is rebuilt. Refit the tree on bootstrap samples and count how often the root feature changes before attaching meaning to it. In regression, a point beyond the training range receives the constant of an outer leaf, so predictions cannot continue a trend.

<div class="table-scroll" role="region" aria-label="Axis-aligned trees and linear models by data condition" tabindex="0">

| Condition | Axis-aligned tree | Linear model | Check |
| --- | --- | --- | --- |
| Thresholds that apply only in some regions | Can represent them with few leaves | Needs constructed interaction features | Validation score against leaf count |
| Boundary oblique to the axes | Needs many steps | Needs one weight per feature | Errors along the fitted boundary |
| Numeric features in unrelated units | Same training partitions after rescaling | Scaling matters under regularization | Fits before and after rescaling |
| Targets outside the training range | Returns an outer leaf constant | Extends the fitted slope, which may be wrong | Holdout from the extreme range |

</div>

A readable path describes how the model reached a prediction. It does not show that changing a feature would change the outcome. Before a tree is used to release batteries, approve credit, or triage patients, validate it on data from the deployment setting, compare error rates across relevant groups, inspect leaves supported by few samples, and give qualified people authority to review and override its decisions.

## References

**Consulted**

- Hastie, Tibshirani, and Friedman (2009), [The Elements of Statistical Learning](https://hastie.su.domains/ElemStatLearn/), second edition, Section 9.2.
- Hyafil and Rivest (1976), [Constructing Optimal Binary Decision Trees Is NP-Complete](https://people.csail.mit.edu/rivest/pubs/HR76.pdf).
- scikit-learn developers, [Decision Trees](https://scikit-learn.org/stable/modules/tree.html), user guide.

**Further reading**

- Breiman, Friedman, Olshen, and Stone (1984), [Classification and Regression Trees](https://doi.org/10.1201/9781315139470).
- Quinlan (1986), [Induction of Decision Trees](https://doi.org/10.1007/BF00116251).
- Fayyad and Irani (1992), [On the Handling of Continuous-Valued Attributes in Decision Tree Generation](https://doi.org/10.1007/BF00994007).

## Takeaways

- Each leaf corresponds to one axis-aligned region, and the tree predicts a constant inside it.
- Gini and entropy reward any split that changes the class mixture, while misclassification error can give a useful split zero gain.
- The squared-error gain equals the product of the child weights and the squared difference between the child means.
- Sorting and running counts make each greedy search efficient, but the search looks only one split ahead.

## Exercises

1. A node has four faults and four normal packs. Split A gives children with counts (3, 1) and (1, 3). Split B gives (2, 4) and (2, 0). Compute the Gini, entropy, and error gains of both splits and explain which split each criterion prefers.
2. A colleague replaces every charge rate with its logarithm and refits the battery tree. State what happens to the training partition, the gains, and the numeric threshold. Describe a new pack whose prediction could change.
3. A depth-limited tree that requires positive gain returns a single leaf on a balanced XOR dataset, and the colleague concludes that the features carry no information. Explain the error in this reasoning and propose two changes that would test it.

### Answer guidance

1. The parent has Gini 0.5, entropy 1, and error 0.5. Split A gains `0.5 − 0.375 = 0.125` in Gini, `1 − 0.8113 = 0.1887` in entropy, and 0.25 in error. Split B gains `0.5 − (6/8)(4/9) = 0.1667` in Gini, `1 − (6/8)(0.9183) = 0.3113` in entropy, and 0.25 in error. Gini and entropy prefer B because it creates a pure child. Error rate ties them.
2. The order of the rates is unchanged, so the training partition and the gains are the same. The threshold becomes the midpoint of `ln 1.1` and `ln 1.5`, about 0.2504, which corresponds to a rate of about 1.285. A pack above 11 °C with a rate of 1.29 was normal under the original tree and becomes a fault under the refitted tree.
3. Zero gain at the root says that no single cut changes the class mixture. The two features together still determine the label. Permit zero-gain splits and grow to depth 2, or add the product of the two centered features as a third input, then compare validation accuracy.

Repeated splitting can continue until every leaf is pure, including leaves created to fit a mislabeled sample. The next section, **Pruning, Complexity, and Overfitting**, examines how to limit a tree's size so that its regions generalize to new data.
