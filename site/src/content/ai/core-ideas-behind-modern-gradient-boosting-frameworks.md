---
title: "Core Ideas Behind Modern Gradient Boosting Frameworks"
description: "Derive regularized split gain, trace histogram and tree-growth strategies, and measure how ordered target statistics affect leakage."
date: 2026-12-29T11:20:01Z
topic: "Decision Trees and Ensemble Learning"
order: 36
lang: en
socialTitle: "Core Ideas Behind Modern Gradient Boosting Frameworks"
socialDescription: "How XGBoost, LightGBM, and CatBoost choose splits, grow trees, and handle categorical data."
socialImage:
  src: /images/ai/gradient-boosting-frameworks/social-en.png
  alt: "Core Ideas Behind Modern Gradient Boosting Frameworks, with a diagram of split sharing in a symmetric tree."
  width: 1200
  height: 630
tags: [artificial-intelligence, machine-learning, decision-trees, gradient-boosting]
draft: false
---

A retailer estimates late deliveries from a million shipment records and several hundred columns. Some depots report package weight sporadically, and the carrier and depot identifiers have thousands of distinct values. The [previous section](/ai/boosting-and-gradient-boosted-trees/) showed how each boosting round fits a tree to correct the current predictions. At this scale, repeatedly sorting values or scanning sorted rows feature by feature makes split search expensive. A new branch also needs to earn its extra complexity, and an identifier encoded with the delivery outcomes can give the model access to the very label it is supposed to predict. XGBoost, LightGBM, and CatBoost address these costs at different stages.

By the end of this section, you should be able to do four things.

- Derive the regularized leaf weight and split gain from the first two loss derivatives.
- Trace a split through histogram aggregation and explain how a tree's growth rule changes its shape.
- Compute an ordered target statistic and distinguish it from ordered boosting.
- Use an experiment and a validation plan to judge tradeoffs among the frameworks.

## Score a split with gradients and curvature

Fix the existing ensemble at round m and write sᵢ = ŷᵢ⁽ᵐ⁻¹⁾ for its current raw score on row i. Each input xᵢ is a vector in ℝᵖ, where p is the number of features. Targets and scores here are scalar. The n first derivatives gᵢ and n second derivatives hᵢ are taken with respect to that score. The negative gradient gives the direction of correction, and curvature measures how fast the slope changes as the correction grows.

~~~math
\begin{aligned}
g_i &= \left.\partial_s l(y_i,s)\right|_{s=s_i},\\
h_i &= \left.\partial_s^2 l(y_i,s)\right|_{s=s_i}.
\end{aligned}
~~~

Let fₘ be the new tree and l the row loss. XGBoost uses a second-order Taylor expansion for the loss change from adding fₘ(xᵢ). The constant ∑ᵢ l(yᵢ, sᵢ) and the penalties on earlier trees can be dropped since neither varies in this round. A tree with T leaves and weights wⱼ incurs the penalty Ω(fₘ) below. The nonnegative coefficient γ prices each leaf, and λ ≥ 0 is the coefficient on squared leaf weights. The learning rate can scale the fitted tree after this calculation.

~~~math
\Omega(f_m)=\gamma T+\tfrac12\lambda\sum_{j=1}^T w_j^2
~~~

~~~math
\begin{aligned}
\widetilde{\mathcal L}^{(m)}
&=\sum_{i=1}^n\left[g_i f_m(x_i)
  +\tfrac12 h_i f_m(x_i)^2\right]\\
&\quad +\gamma T+\tfrac12\lambda\sum_{j=1}^T w_j^2 .
\end{aligned}
~~~

All rows in the index set Iⱼ receive the same update wⱼ. Collect their derivative sums into Gⱼ = ∑ᵢ∈Iⱼ gᵢ and Hⱼ = ∑ᵢ∈Iⱼ hᵢ. The regrouped objective is a sum of independent quadratics. Differentiating the leaf cost Qⱼ and setting the result to zero gives the optimum when Hⱼ + λ > 0. A zero denominator leaves a linear or constant cost, so the update requires a separate constraint or rule. For half squared error the Taylor approximation is exact, with hᵢ = 1. For binary log-loss with raw log-odds sᵢ, the derivatives are gᵢ = pᵢ − yᵢ and hᵢ = pᵢ(1 − pᵢ), where pᵢ is the sigmoid of sᵢ.

~~~math
\begin{aligned}
\widetilde{\mathcal L}^{(m)}
 &= \gamma T + \sum_{j=1}^T Q_j(w_j),\\
Q_j(w_j) &= G_jw_j+\tfrac12(H_j+\lambda)w_j^2,\\
0 &= G_j+(H_j+\lambda)w_j^*,\\
w_j^* &= -\frac{G_j}{H_j+\lambda}.
\end{aligned}
~~~

Substituting wⱼ* into the linear term contributes −Gⱼ²/(Hⱼ + λ), and the quadratic term returns half that amount with the opposite sign.
~~~math
\widetilde{\mathcal L}^*
  = -\tfrac12\sum_{j=1}^T\frac{G_j^2}{H_j+\lambda}+\gamma T
~~~

For a candidate split, the parent sums are Gₚ = Gʟ + Gʀ and Hₚ = Hʟ + Hʀ. Subtract the minimized child costs from the minimized parent cost. Terms from other leaves cancel, and replacing one leaf with two costs one additional γ.

~~~math
\begin{aligned}
\mathrm{Gain}
&= \tfrac12\Biggl[
   \frac{G_L^2}{H_L+\lambda}
   +\frac{G_R^2}{H_R+\lambda}\\
&\qquad -\frac{(G_L+G_R)^2}{H_L+H_R+\lambda}
   \Biggr]-\gamma .
\end{aligned}
~~~

A rowwise twice-differentiable loss supplies the same two inputs to the split calculation wherever the local quadratic has suitable curvature. For fixed Gⱼ and positive Hⱼ, the fraction of the unpenalized weight retained is Hⱼ/(Hⱼ + λ). A leaf with low total curvature, often a small leaf, therefore has stronger relative shrinkage. The γ charge makes positive gain an explicit hurdle for adding a leaf. A pruning pass can also remove branches that fail the applicable gain requirement.

For **sparsity-aware split finding**, scan the observed feature values. At each candidate threshold, score the missing rows as a block on the left and then on the right using their derivative sums. Store the better direction with the split and reuse it on new rows with that feature missing. The original XGBoost approximation proposes fewer thresholds with a **weighted quantile sketch**, a compact summary of feature ranks in which row i contributes weight hᵢ. It proposes cuts spaced by accumulated curvature. With constant positive curvature this reduces to ordinary quantile ranks.

## Aggregate rows into bins before scoring

LightGBM illustrates **histogram-based splitting**. Map a continuous feature into B integer bins, for example 255, and accumulate each bin's derivative totals (Gᵦ, Hᵦ) at a node. A prefix sum gives the left totals at each bin boundary. Subtract from the node totals to obtain the right totals and evaluate the same gain expression. For a node with N rows, scanning sorted rows costs O(N) per feature. Once the histogram is built, scanning cut candidates costs O(B). Building a histogram still touches the relevant rows. Storing small bin IDs saves space compared with storing floating-point values, and the compact working arrays reduce cache misses.

After a split, the children partition the parent's rows. For every feature and bin, the parent histogram equals the sum of its two child histograms. Build the histogram for the smaller child and subtract it from the parent's to recover the larger child's. With balanced children the number of rows visited for aggregation is about half that of building both separately. The savings grow with imbalance, with an additional subtraction pass over the bins.

<figure>
  <img src="/images/ai/gradient-boosting-frameworks/histogram-subtraction-en.svg" alt="Six feature values enter three bins. Prefix totals at the first boundary give left and right derivatives for gain. Each large-child bin is the corresponding parent bin minus the small-child bin." width="460" height="425">
  <figcaption>Bin boundaries define candidate thresholds. Prefix sums score the thresholds, and parent–child subtraction reuses work when growing the tree.</figcaption>
</figure>

LightGBM's **gradient-based one-side sampling (GOSS)** retains the fraction a of rows with the largest absolute gradients and samples a fraction b of the original row count uniformly from the remaining rows, with 0 < b ≤ 1 − a. Each sampled small-gradient row is weighted by (1 − a)/b, the inverse of its inclusion probability. For a fixed split this restores the omitted group's gradient sum in expectation. Gain depends nonlinearly on the sums, so its estimate can still be biased. **Exclusive feature bundling (EFB)** packs sparse columns that rarely have simultaneous nonzero entries into one column using disjoint ranges of bin IDs. For example, distinct columns of a one-hot carrier code can share a bundle. Fewer effective features mean fewer histogram scans. Any collisions allowed during bundling trade fidelity for compression.

## Decide which leaves to split

A depth-wise tree processes nodes at shallower depths first, with each node choosing its own split. A leaf-wise tree uses a queue of candidate leaves and splits the one with the highest current gain, wherever it sits. Under the same leaf budget, this choice often spends more of the budget where it can lower training loss, although it only optimizes the next step. A small dataset can produce a long branch fitted to a few unusual rows. Limit the number of leaves and the depth, and set a minimum sample count per leaf.

CatBoost's **symmetric tree**, also called an oblivious tree, shares the split feature and condition across every node at a depth. At depth d, the tree has a table of 2ᵈ leaf weights. Each of the d comparisons supplies a bit, with left coded as zero and right as one. The resulting bit pattern is the index into the leaf table. Sharing tests restricts the shapes the model can fit and gives a fixed amount of work per tree for a single input. Wide ensembles and deep leaf tables still carry inference and memory costs.

<figure>
  <img src="/images/ai/gradient-boosting-frameworks/tree-growth-en.svg" alt="Three four-leaf trees show shallower nodes processed first, a highest-gain path growing deeper on one side, and a symmetric tree using a shared test at each depth to produce a two-bit leaf index." width="460" height="342">
  <figcaption>With four leaves in each example, the growth rule determines where splits go and which tests inference can share.</figcaption>
</figure>

## Encode a category using earlier labels

Replacing each carrier ID with its mean delivery outcome lets the learner share evidence among rows with the same carrier. A mean computed across the entire training set includes the current row's label. For a category that occurs just once, the unsmoothed feature equals the label. At inference the new row's label is unavailable, so the relationship between this feature and the outcome shifts.

CatBoost's **ordered target statistic** assigns a random position σ(k) to each training row k. In this formula xₖ denotes the category value of one feature. The indicator 𝕀(xⱼ = xₖ) is one for a matching category and zero otherwise. For row k, count and sum the labels of matching rows that precede it. The prior P supplies a baseline and strength a > 0 acts as a pseudo-count. Use a prior independent of the row's label to keep that label out of its own feature. With no previous matches the encoding is P, and with many matches the observed mean dominates. For test rows use the full training statistics with the same smoothing and fall back to P for unseen categories.

~~~math
\hat x_k =
\frac{\sum_{\sigma(j)<\sigma(k)} \mathbb I(x_j=x_k)y_j + aP}
     {\sum_{\sigma(j)<\sigma(k)} \mathbb I(x_j=x_k) + a}
~~~

A related prediction shift can occur even with numeric features. In standard boosting, the model scoring a training row for its next gradient has already fitted that row. **Ordered boosting** obtains that score from a model trained on the row's earlier prefix, then uses the row's label to compute its gradient. Several permutations reduce dependence on one ordering and its noisy short prefixes. Keeping a separate complete model for every prefix would be expensive. CatBoost shares tree structures across supporting models while tracking prefix-specific statistics, which still adds work and state compared with a plain boosting loop.

## Work through six rows

Use a synthetic squared-error round with hᵢ = 1 and γ = 0.5. The scalar input xᵢ is already sorted and the gradients are the current scores minus the labels. A cut at 2.5 sends two rows left and four right.

<div class="table-scroll" role="region" aria-label="Six synthetic rows and their derivative totals" tabindex="0">

| Row i | xᵢ | gᵢ | hᵢ | Bin |
| --- | --- | --- | --- | --- |
| 1 | 1 | −4 | 1 | 1 |
| 2 | 2 | −2 | 1 | 1 |
| 3 | 3 | 1 | 1 | 2 |
| 4 | 4 | 1 | 1 | 2 |
| 5 | 5 | 2 | 1 | 3 |
| 6 | 6 | 2 | 1 | 3 |

</div>

The left totals are (Gʟ, Hʟ) = (−4 − 2, 1 + 1) = (−6, 2). The right totals are (Gʀ, Hʀ) = (1 + 1 + 2 + 2, 1 + 1 + 1 + 1) = (6, 4). The parent has (0, 6), so its weight and its squared-gradient contribution to the gain are both zero. The candidate improves the objective under either penalty shown below. Adding λ = 2 halves the smaller leaf's weight magnitude and retains two thirds of the larger leaf's.

~~~math
\begin{gathered}
\lambda=0:\quad (w_L^*,w_R^*)=(3,-1.5),\\
\mathrm{Gain}=\tfrac12(36/2+36/4)-0.5=13;\\[2pt]
\lambda=2:\quad (w_L^*,w_R^*)=(1.5,-1),\\
\mathrm{Gain}=\tfrac12(36/4+36/6)-0.5=7.
\end{gathered}
~~~

The three bins contain (−6, 2), (2, 2), and (4, 2). After the first bin the prefix is (−6, 2) and the remainder is (0, 6) − (−6, 2) = (6, 4), so the cut has gain 7 at λ = 2. After the second bin the totals are (−4, 4) and (4, 2), giving ½(16/6 + 16/4) − 0.5 = 17/6. The first boundary wins. To grow the larger child, build the small child's histogram [(−6, 2), (0, 0), (0, 0)] and subtract it bin by bin from the parent. This yields [(0, 0), (2, 2), (4, 2)].

## Measure the tradeoffs in NumPy

This illustrative experiment uses only Python and NumPy and generates both datasets locally. The first dataset has 2,000 training rows and 1,000 holdout rows. The signal is a sine curve with a jump at 0.22 and additive Gaussian noise with standard deviation 0.2. Fit 60 rounds of regularized squared-error boosting with one-feature stumps, comparing an exact search to equal-width histograms at three resolutions. The regularization, leaf size, learning rate, split, and round count are fixed across methods. Arrays of scores and gradients have shape (2000,) and histogram arrays have shape (B,). Candidate counts include boundaries with enough rows on both sides. They measure gain evaluations and exclude sorting, binning, and aggregation.

The second dataset has 1,800 training rows and 1,600 holdout rows drawn from 1,400 possible category IDs. Standard normal targets are independent of the IDs. Fit the same intercept-plus-slope regression to each one-column encoding. Both fits encode the holdout with training-only statistics. The full-training encoding also uses those statistics for each training row and therefore includes that row's label. A constant fitted to the training mean provides a signal-free baseline.

~~~python
import numpy as np


def fit_stumps(x, y, x_test, bins=None):
    lam, gamma, rate, min_leaf = 2, 0.05, 0.15, 12
    order = np.argsort(x)
    xs, ys = x[order], y[order]
    n = len(xs)

    # Build candidate cuts from the training inputs only.
    if bins is None:
        cuts = (xs[:-1] + xs[1:]) / 2
        left_count = np.arange(1, n)
    else:
        cuts = np.linspace(xs[0], xs[-1], bins + 1)[1:-1]
        bin_id = np.searchsorted(cuts, xs, side="left")
        left_count = np.bincount(bin_id, minlength=bins).cumsum()[:-1]

    valid = (left_count >= min_leaf) & (n - left_count >= min_leaf)
    h_left = left_count[valid]  # Squared loss gives h_i = 1.
    h_right = n - h_left
    pred = np.full(n, ys.mean())
    test_pred = np.full(len(x_test), ys.mean())
    evaluations = 0
    for _ in range(60):
        g = pred - ys
        if bins is None:
            prefix = g.cumsum()[:-1]
        else:
            prefix = np.bincount(bin_id, weights=g, minlength=bins).cumsum()[:-1]

        g_left = prefix[valid]
        g_right = g.sum() - g_left
        gain = 0.5 * (
            g_left**2 / (h_left + lam)
            + g_right**2 / (h_right + lam)
            - g.sum()**2 / (n + lam)
        ) - gamma
        evaluations += gain.size
        best = gain.argmax()
        if gain[best] <= 0:
            pred -= rate * g.sum() / (n + lam)
            test_pred -= rate * g.sum() / (n + lam)
            continue
        cut = cuts[valid][best]
        w_left = -g_left[best] / (h_left[best] + lam)
        w_right = -g_right[best] / (h_right[best] + lam)
        pred += rate * np.where(xs <= cut, w_left, w_right)
        test_pred += rate * np.where(x_test <= cut, w_left, w_right)
    return test_pred, evaluations


def rmse(y, prediction):
    return np.sqrt(np.mean((y - prediction)**2))


def target_statistics(ids, y, test_ids, permutation, categories):
    sums = np.zeros(categories)
    counts = np.zeros(categories, dtype=int)
    ordered = np.empty(len(y))
    # Add the current label after encoding the row. Prior = 0, weight = 1.
    for i in permutation:
        c = ids[i]
        ordered[i] = sums[c] / (counts[c] + 1)
        sums[c] += y[i]
        counts[c] += 1
    full = sums / (counts + 1)
    return full[ids], ordered, full[test_ids]


rng = np.random.default_rng(42)
x = rng.uniform(-1, 1, 3000)
y = np.sin(5 * x) + 1.3 * (x > 0.22) + rng.normal(0, 0.2, x.size)
for bins in (None, 8, 32, 128):
    pred, count = fit_stumps(x[:2000], y[:2000], x[2000:], bins)
    name = "Exact" if bins is None else f"B={bins}"
    print(f"{name:>5} {rmse(y[2000:], pred):.4f} {count:>7,d}")

rng = np.random.default_rng(91)
ids = rng.integers(1400, size=3400)
y = rng.normal(size=3400)
full, ordered, test_enc = target_statistics(
    ids[:1800], y[:1800], ids[1800:], rng.permutation(1800), 1400
)
for name, enc in (("Full", full), ("Ordered", ordered)):
    design = np.column_stack((np.ones(enc.size), enc))
    intercept, slope = np.linalg.lstsq(design, y[:1800], rcond=None)[0]
    train_error = rmse(y[:1800], intercept + slope * enc)
    test_error = rmse(y[1800:], intercept + slope * test_enc)
    print(f"{name:>7} {train_error:.4f} {test_error:.4f}")
print(f"   Mean {rmse(y[:1800], y[:1800].mean()):.4f} "
      f"{rmse(y[1800:], y[:1800].mean()):.4f}")
~~~

The tables show output from Python 3.11.4 and NumPy 2.0.2. RMSE is the square root of mean squared error, in the target’s units.

<div class="table-scroll" role="region" aria-label="Measured split-search results" tabindex="0">

| Split search | Test RMSE | Gain evaluations |
| --- | ---: | ---: |
| Exact | 0.3831 | 118,620 |
| 8 bins | 0.4920 | 420 |
| 32 bins | 0.4028 | 1,860 |
| 128 bins | 0.3830 | 7,620 |

</div>

<div class="table-scroll" role="region" aria-label="Measured target-encoding results" tabindex="0">

| Encoding or baseline | Train RMSE | Test RMSE |
| --- | ---: | ---: |
| Full-training target encoding | 0.6902 | 1.1876 |
| Ordered target statistics | 1.0143 | 1.0000 |
| Training mean | 1.0143 | 0.9996 |

</div>

<figure>
  <img src="/images/ai/gradient-boosting-frameworks/numpy-results-en.svg" alt="On the synthetic regression data, 128 bins yield a test RMSE near the exact search using 7,620 versus 118,620 gain evaluations. On the noise-only category data, full-training encoding increases RMSE from 0.6902 on training to 1.1876 on test. Ordered encoding stays close to the training-mean baseline." width="460" height="596">
  <figcaption>Local NumPy measurements. Finer bins recovered accuracy on this draw, and ordering removed the apparent training advantage of full-training encoding on the noise-only data.</figcaption>
</figure>

At 128 bins the test error is close to exact search with roughly one sixteenth as many gain evaluations. Eight bins merge more distinct thresholds, which limits where the stumps can represent the jump. Candidate counts alone give no timing measurement. In the second experiment the full-training feature fits noise well enough to lower training error, but the apparent signal disappears on the holdout. The ordered version tracks the constant baseline. This experiment isolates the encoding. Comparing the libraries would require fitting their full models on representative datasets.

## Match the framework to the constraints

These configurations share several ideas. Mode, data representation, and hardware affect training and inference.

<div class="table-scroll" role="region" aria-label="Framework selection by data and operating constraints" tabindex="0">

| Consideration | XGBoost | LightGBM | CatBoost |
| --- | --- | --- | --- |
| Split search | Exact and approximate numeric search, including histogram mode | Histogram scans with parent–child subtraction | Quantized features with shared split tests in symmetric mode |
| Tree growth | Depth-wise or gain-prioritized in compatible modes | Leaf-wise, optionally constrained by depth | Symmetric by default, with other growth modes available |
| Categories | Native category partitioning or one-hot splits in supported modes | Partition splits on category codes, with smoothing controls | Ordered target statistics and one-hot handling for some features |
| Missing values | Learned default direction in tree splits | Missing-aware splitting, with configurable zero treatment | Numeric missing values can sort below or above all observed values, or be disallowed |
| Training and memory | Histogram mode reduces scan cost and suits sparse data | Compact bin storage and bundling help wide sparse tables | Ordered modes and category statistics can add training state |
| Inference | Cost depends on traversed depths and tree count | Deep branches can increase tail latency | Symmetric trees use a fixed test sequence and a leaf lookup |
| Overfitting risk | Small leaves with weak regularization | Deep branches in small or noisy samples | Deep leaf tables or noisy statistics for rare combinations |
| Common starting point | Sparse numeric inputs and a need to tune split regularization | Many rows or sparse columns under a training budget | Many high-cardinality categories or a tight per-row inference budget |

</div>

Use the same data splits and a comparable tuning budget. If a coarse histogram loses a threshold within a dense cluster or at the tail of a skewed feature, inspect the learned cuts and try more or differently spaced bins. If leaf-wise training improves rapidly while validation stalls, reduce the leaf and depth budgets, raise the minimum leaf count, and inspect the gap across folds. Fit any supervised encoder inside each fold, using ordered or out-of-fold statistics for its training rows. Computing a full-data encoding before cross-validation sends validation labels into the features.

Audit feature availability at prediction time and monitor for concept drift, a change in how inputs relate to the target. Once an input moves beyond all learned thresholds along a feature, the tree sum is constant along that direction. It extrapolates a flat value there, even if the predicted level lies outside the observed label range. For high-stakes credit, fraud, or clinical models, hold out a later time window, check calibration of predicted probabilities on later data, monitor subgroup errors, and set thresholds for qualified human review of uncertain or consequential cases.

## Takeaways

- Regularized second-order gain compares the minimized parent and child costs using only their derivative totals.
- Histograms reduce candidate-scanning work, and subtraction reuses a parent's aggregation across its children.
- Leaf-wise growth allocates splits by current gain. Symmetric growth shares tests by depth and yields a bit-indexed leaf table.
- Ordered statistics exclude a training row's own label from its category estimate. Ordered boosting applies the prefix principle to the scores used for training gradients.

## Exercises

1. The left child contains one row with (g, h) = (−3, 1). The right child has three rows, each with (g, h) = (1, 1). With λ = 1 and γ = 4, compute both optimal leaf weights and the gain. Decide whether to split.
2. A category has two earlier labels, 1 and 0. With P = 0.25 and a = 2, compute the ordered encoding of its next row. Compute the encoding for a category with no earlier matches.
3. A leaf-wise model creates a deep branch for a small training group. Validation error rises even as training error falls. Name two growth constraints you would test and one observation that would support your diagnosis.

## Answer guidance

1. The child totals are (−3, 1) and (3, 3). The weights are 1.5 and −0.75. The parent gradient is zero, so the gain is ½(9/2 + 9/4) − 4 = −0.625. Keep the parent.
2. The matched case is (1 + 0 + 2 × 0.25)/(2 + 2) = 0.375. With no matches, only the prior contributes and the encoding is 0.25.
3. Lower the leaf budget or cap depth, and try raising the minimum leaf count. A narrower train–validation gap together with lower validation error across comparable splits supports the diagnosis.

## References

Papers and documentation used in this section.

- Chen and Guestrin (2016), [XGBoost: A Scalable Tree Boosting System](https://www.kdd.org/kdd2016/papers/files/rfp0697-chenAemb.pdf). See also the XGBoost documentation on [tree methods](https://xgboost.readthedocs.io/en/stable/treemethod.html), [tree parameters](https://xgboost.readthedocs.io/en/stable/parameter.html), and [categorical data](https://xgboost.readthedocs.io/en/stable/tutorials/categorical.html).
- Ke et al. (2017), [LightGBM: A Highly Efficient Gradient Boosting Decision Tree](https://proceedings.neurips.cc/paper_files/paper/2017/file/6449f44a102fde848669bdd9eb6b76fa-Paper.pdf). See also the LightGBM documentation on [features](https://lightgbm.readthedocs.io/en/stable/Features.html) and [missing and categorical data](https://lightgbm.readthedocs.io/en/stable/Advanced-Topics.html).
- Prokhorenkova et al. (2018), [CatBoost: unbiased boosting with categorical features](https://proceedings.neurips.cc/paper_files/paper/2018/file/14491b756b3a51daac41c24863285549-Paper.pdf). See also the CatBoost documentation on [tree growth](https://catboost.ai/docs/en/concepts/parameter-tuning#tree-growing-policy), [categorical features](https://catboost.ai/docs/en/concepts/algorithm-main-stages_cat-to-numberic), and [missing values](https://catboost.ai/docs/en/concepts/algorithm-missing-values-processing).
- NIST, [AI Risk Management Framework](https://airc.nist.gov/airmf-resources/airmf/3-sec-characteristics/), and Collins et al. (2024), [TRIPOD+AI statement](https://www.bmj.com/content/385/bmj-2023-078378), for risk evaluation, oversight, and calibration.

Further reading.

- Friedman (2001), [Greedy Function Approximation: A Gradient Boosting Machine](https://doi.org/10.1214/aos/1013203451).

The splits chosen during training also supply feature importance scores, whose interpretation has its own limits.
