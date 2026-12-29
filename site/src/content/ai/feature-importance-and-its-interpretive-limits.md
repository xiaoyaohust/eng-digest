---
title: "Feature Importance and Its Interpretive Limits"
description: "Calculate tree feature importance, test correlated inputs on held-out data, and distinguish model attribution from evidence for intervention."
date: 2026-12-29T23:35:00Z
topic: "Decision Trees and Ensemble Learning"
order: 37
lang: en
socialTitle: "Feature Importance and Its Interpretive Limits"
socialDescription: "Compare training split credit, held-out prediction loss, and local attribution in tree ensembles."
socialImage:
  src: /images/ai/feature-importance-limits/social-en.png
  alt: "Feature Importance and Its Interpretive Limits, with a diagram showing what different kinds of evidence support."
  width: 1200
  height: 630
tags: [artificial-intelligence, machine-learning, decision-trees, feature-importance]
draft: false
---

A lender's tree ensemble ranks branch code above verified income. One analyst suggests reassigning borderline applicants to another branch. Another suggests dropping verified income because shuffling it barely changes validation error. The code has hundreds of values, branches may serve different populations, and the model also sees a second estimate of income. Each proposal needs evidence beyond the ranking.

By the end of this section, you should be able to do four things.

- Calculate impurity importance from tree splits and explain why split count, gain, and cover can disagree.
- Measure held-out permutation importance and diagnose the effects of redundant inputs.
- Compare grouped permutation, conditional permutation, and retraining after column removal.
- Interpret a local Shapley value and specify the evidence a real intervention would require.

## Credit for training splits

A split earns credit for reducing impurity on training rows. Let `I(t)` denote impurity at node `t`, such as Gini impurity or target variance for squared-error regression. Let `nₜ` count the rows at the node, and `tₗ` and `tᵣ` be its children. Their weighted average impurity is what remains after the split.

~~~math
\begin{aligned}
\Delta I(t)&=I(t)
-\frac{n_{t_L}}{n_t}I(t_L)
-\frac{n_{t_R}}{n_t}I(t_R),\\
p(t)&=\frac{n_t}{n}.
\end{aligned}
~~~

Here `n` counts the rows used to fit the tree, including bootstrap repeats. Weighting by `p(t)` puts each local decrease on the whole tree's scale. For tree `m`, 𝒯ₘ contains its internal nodes and `v(t)` indexes the splitting feature. Average the credit for feature `j` across the `M` trees to obtain its mean decrease in impurity (MDI).

~~~math
\begin{aligned}
\operatorname{MDI}(j)
&=\frac{1}{M}\sum_{m=1}^M
\sum_{\substack{t\in\mathcal T_m\\ v(t)=j}}
p(t)\,\Delta I(t).
\end{aligned}
~~~

With `M = 1` this gives the single-tree score. An unused feature gets zero. Some implementations divide by total credit when it is positive.

The [previous section](/ai/core-ideas-behind-modern-gradient-boosting-frameworks/) derived regularized split gain for gradient boosting. Split count can favor many small splits and total gain can favor a few large gains in the training objective. Cover measures the weight reaching a split, such as sample counts or sums of second derivatives. It can favor splits near the root. Check whether the reported gain and cover are totals or averages before comparing ranks.

A continuous noise column offers many chances to separate training outcomes by accident. A binary column offers one threshold. This preference for columns with more candidates is **cardinality bias**. Reusing the training rows to choose and score splits is a separate source of bias. Deep trees collect credit for accidental patterns, especially in small nodes. Performance on fresh rows requires a separate measurement.

## Prediction loss after shuffling

Freeze the predictor `f̂`. Score it on validation rows, then shuffle one column and score against the same labels. Shuffling preserves the column's values and breaks their pairing with labels and other columns. Repetition averages over rearrangements. Breiman's mean decrease in accuracy (MDA) uses out-of-bag rows and an accuracy drop. Here we measure a loss increase.

~~~math
\begin{aligned}
\operatorname{PI}(j)&=\frac{1}{K}\sum_{k=1}^K [L_k(j)-L_0],\\
L_k(j)&=L\bigl(y,\hat f(X^{\pi_k(j)})\bigr),\\
L_0&=L\bigl(y,\hat f(X)\bigr).
\end{aligned}
~~~

The held-out matrix `X` has shape `nᵥₐₗ × d`, and the label vector `y` has length `nᵥₐₗ`. Superscript `πₖ(j)` denotes shuffle `k` of column `j` only. The loss `L` returns a scalar, such as mean squared error (MSE), and `K` counts shuffles. A positive score means performance worsened. Training noise can score near or below zero. Use rows excluded from the fit and reserve the final test set for final evaluation.

Shuffling one of two closely related income estimates can pair high verified income with low estimated income. Predictions in these sparsely observed regions can inflate or suppress the loss change. Redundancy has a separate effect. If the ensemble uses both estimates, the untouched column can retain enough shared signal for either single shuffle to score low. If the model relies mainly on one column, credit may concentrate there.

<figure>
  <img src="/images/ai/feature-importance-limits/importance-mechanisms-en.svg" alt="Training split credit accumulates weighted impurity decreases. Held-out shuffling measures loss change and can create unusual feature pairs." width="460" height="355" loading="lazy" decoding="async">
  <figcaption>Training split search rewards the best observed decrease. Held-out shuffling scores the fixed model and can move correlated pairs away from the combinations seen in training.</figcaption>
</figure>

### A hand calculation with two identical features

In this illustrative training set, eight rows have identical binary features `x₁ = x₂`. For the four rows with value 0, the targets are 0, 0, 2, 2. For the four with value 1, the targets are 4, 4, 6, 6. The root mean is 3, so its variance is (9 + 1 + 1 + 9)/4 = 5, using the four distinct target values of equal frequency. The child means are 1 and 5, and each child has variance 1. A stump that splits at 0.5 gives its chosen column the whole decrease.

~~~math
p(t)\,\Delta I(t)=\frac{8}{8}
\left(5-\tfrac48\cdot1-\tfrac48\cdot1\right)=4.
~~~

Fit two stumps on the same training rows, with the first choosing `x₁` and the second choosing `x₂`. They predict identically on those rows, yet the ensemble assigns MDI 2 to each column. Now average the two predictions on four separate validation rows. The table uses one shuffle (`K = 1`) that exchanges the two pairs of rows.

<div class="table-scroll" role="region" aria-label="Predictions before and after shuffling" tabindex="0">

| Row | Original (x₁, x₂) | Target | Original prediction | Shuffle x₁ | Shuffle both together |
| --- | --- | --- | --- | --- | --- |
| 1 | (0, 0) | 0 | 1 | 3 | 5 |
| 2 | (0, 0) | 2 | 1 | 3 | 5 |
| 3 | (1, 1) | 4 | 5 | 3 | 1 |
| 4 | (1, 1) | 6 | 5 | 3 | 1 |

</div>

~~~math
\begin{aligned}
L_0&=(1+1+1+1)/4=1,\\
L_{\rm single}&=(9+1+1+9)/4=5,\\
L_{\rm group}&=(25+9+9+25)/4=17.
\end{aligned}
~~~

The single shuffle adds 4 to MSE. Shuffling `x₂` instead adds the same amount for this exchange. Shuffling the pair together adds 16. The single shuffle averages predictions from disagreeing stumps on inputs like (1, 0), a combination absent from the training set. The group shuffle preserves equality between the two columns and removes the shared signal from both at once. Loss differences for separate perturbations need not add up.

### A NumPy experiment on synthetic data

This experiment tests whether split credit favors high-cardinality noise and whether shuffling related columns together reveals shared signal. The four columns are a binary signal, two noisy measurements of a latent variable, and independent continuous noise. The target combines the binary signal and latent variable with independent error. We generate independent rows and split them into 480 training rows and 5,000 validation rows.

Each of 120 trees uses bootstrap rows, depth at most 8, and leaves of size at least 3. The signal and noise compete at every split. We alternate the available proxy across trees so the ensemble uses both. The split search ranks thresholds by the reduction in squared error. Subtracting within-child error from parent error leaves the sum of the squared shifts from the parent mean, weighted by each child's size. With child counts `nₗ` and `nᵣ` and means `ȳₗ` and `ȳᵣ`, substitute the parent mean `ȳₜ = (nₗȳₗ + nᵣȳᵣ)/nₜ`.

~~~math
\begin{aligned}
n_t\Delta I(t)
&=n_L(\bar y_L-\bar y_t)^2
+n_R(\bar y_R-\bar y_t)^2\\
&=\frac{n_L n_R}{n_t}(\bar y_L-\bar y_R)^2.
\end{aligned}
~~~

Divide by the bootstrap sample size for the node's MDI contribution. The code needs only Python and NumPy. The untouched validation MSE is the baseline, and the same trees score all 16 shuffles.

~~~python
import numpy as np


def grow(X, y, depth, importance, root_size, features):
    # Store a mean in a leaf, or a split and two children in a branch.
    leaf = float(y.mean())
    if depth == 0 or len(y) < 6:
        return leaf

    best_gain, best_split = 0.0, None
    for j in features:
        order = np.argsort(X[:, j], kind="stable")
        x, target = X[order, j], y[order]
        cuts = np.flatnonzero(x[:-1] < x[1:]) + 1
        cuts = cuts[(cuts >= 3) & (cuts <= len(y) - 3)]
        if cuts.size == 0:
            continue
        # Prefix sums give both child means for every valid threshold.
        sums = np.cumsum(target)
        left_mean = sums[cuts - 1] / cuts
        right_mean = (sums[-1] - sums[cuts - 1]) / (len(y) - cuts)
        gains = cuts * (len(y) - cuts) / len(y) * (left_mean - right_mean)**2
        k = np.argmax(gains)
        if gains[k] > best_gain:
            cut = cuts[k]
            best_gain = gains[k]
            best_split = j, (x[cut - 1] + x[cut]) / 2

    if best_split is None:
        return leaf
    j, threshold = best_split
    left = X[:, j] < threshold
    importance[j] += best_gain / root_size
    return (j, threshold,
            grow(X[left], y[left], depth - 1, importance, root_size, features),
            grow(X[~left], y[~left], depth - 1, importance, root_size, features))


def predict(tree, X):
    if isinstance(tree, float):
        return np.full(len(X), tree)
    j, threshold, low, high = tree
    left = X[:, j] < threshold
    result = np.empty(len(X))
    result[left] = predict(low, X[left])
    result[~left] = predict(high, X[~left])
    return result


# Synthetic data. X has four columns and y is a one-dimensional target.
data_rng = np.random.default_rng(52)
n_train, n_val = 480, 5000
n = n_train + n_val
signal = data_rng.integers(0, 2, n)
latent, err_a, err_b, noise, error = data_rng.normal(size=(5, n))
a = np.sqrt(0.95) * latent + np.sqrt(0.05) * err_a
b = np.sqrt(0.95) * latent + np.sqrt(0.05) * err_b
X = np.column_stack((signal, a, b, noise))
y = 2.3 * (signal - 0.5) + 1.5 * latent + 3.6 * error
X_train, X_val = X[:n_train], X[n_train:]
y_train, y_val = y[:n_train], y[n_train:]

# Bootstrap training rows and alternate the available proxy.
fit_rng = np.random.default_rng(73)
importance = np.zeros(X.shape[1])
trees = []
for m in range(120):
    rows = fit_rng.integers(0, n_train, n_train)
    features = (0, 1 + m % 2, 3)
    trees.append(grow(X_train[rows], y_train[rows], 8,
                      importance, n_train, features))
mdi = importance / len(trees)


def mse(data):
    predictions = np.mean([predict(tree, data) for tree in trees], axis=0)
    return np.mean((y_val - predictions)**2)


# The same row permutation keeps the two group columns paired.
baseline = mse(X_val)
perm_rng = np.random.default_rng(91)
permutations = [perm_rng.permutation(n_val) for _ in range(16)]
print(f"correlation {np.corrcoef(a[n_train:], b[n_train:])[0, 1]:.4f}")
print(f"baseline {baseline:.4f}")
for name, columns in [("signal", [0]), ("proxy_a", [1]), ("proxy_b", [2]),
                      ("noise", [3]), ("pair", [1, 2])]:
    changes = []
    for rows in permutations:
        shuffled = X_val.copy()
        shuffled[:, columns] = X_val[rows][:, columns]
        changes.append(mse(shuffled) - baseline)
    score = f"{mdi[columns[0]]:.4f}" if len(columns) == 1 else "-"
    print(f"{name} {score} {np.mean(changes):.4f} {np.std(changes, ddof=1):.4f}")
~~~

A local run with Python 3.11.4 and NumPy 2.0.2 measured proxy correlation 0.9515 and baseline MSE 14.1324. The table reports raw MDI and the mean and sample standard deviation of validation MSE changes across shuffles. These standard deviations describe variation on the same held-out rows.

<div class="table-scroll" role="region" aria-label="Measured importance and shuffle variation" tabindex="0">

| Input shuffled | Raw MDI | Mean ΔMSE | SD of ΔMSE |
| --- | --- | --- | --- |
| Binary signal | 1.1745 | 2.6799 | 0.1225 |
| Proxy A | 2.9582 | 0.8747 | 0.1006 |
| Proxy B | 3.2451 | 0.9567 | 0.0956 |
| Continuous noise | 3.3570 | 0.0263 | 0.0733 |
| Proxy pair | — | 4.2284 | 0.1733 |

</div>

<figure>
  <img src="/images/ai/feature-importance-limits/numpy-results-en.svg" alt="Continuous noise leads in raw MDI and has a validation score near zero. The jointly shuffled proxy pair leads in validation loss increase." width="460" height="545" loading="lazy" decoding="async">
  <figcaption>Local measurements on synthetic data. The panels use separate scales for training impurity credit and validation loss change. The joint shuffle uses the same row order for both proxies.</figcaption>
</figure>

The noise receives the most split credit, yet shuffling it changes validation MSE by 0.0263 on average, close to zero relative to the baseline. The pair scores 4.2284 when shuffled together, above either individual proxy. That score measures the ensemble's reliance on their joint information under this perturbation. A different feature assignment or a different sample can change the ranks.

## Alternative perturbations and local credit

**Grouped permutation** shuffles a set of columns using the same row permutation. It preserves relations inside the set while potentially breaking relations with columns outside it. **Conditional permutation** draws replacement values given the remaining inputs, for example by shuffling within narrow bands of the other income estimate. It targets the signal left in a column after accounting for its substitutes. Results depend on how well the replacement scheme preserves the relevant dependencies. For exact duplicates a faithful conditional draw leaves the column unchanged, so its conditional score is zero even if the pair is useful.

**Drop-column importance** refits the pipeline after removing a column and compares its held-out loss with the full pipeline's loss on the same rows. Both fits must follow the same training and tuning protocol. Both are evaluated on real feature combinations, avoiding the synthetic pairings caused by shuffling. Refitting costs more, and a substitute can compensate for the removed column. Dropping the entire correlated group answers a different removal question.

Global loss scores summarize a set of rows. A local attribution distributes the difference between a particular model output and a reference output across that row's features. For an input `x` in `ℝᵈ`, let `vₓ(S)` be the expected model output when features in subset `S` are fixed to the row's values and the remaining features are averaged according to a specified rule. Write `D` for the set of all `d` feature indices. The Shapley value for feature `j` is

~~~math
\begin{aligned}
\phi_j(x)
&=\sum_{S\subseteq D\setminus\{j\}}
\frac{|S|!\,(d-|S|-1)!}{d!}\\[-2pt]
&\qquad\cdot[v_x(S\cup\{j\})-v_x(S)].
\end{aligned}
~~~

The factorial weight is the fraction of feature orders in which exactly `S` precedes `j`. The bracket is the extra prediction credit from adding `j` after that set. Along any full order these increments telescope. Averaging preserves their sum, giving **efficiency** relative to the expected output under the chosen background.

~~~math
\begin{aligned}
\sum_{j=1}^d\phi_j(x)
&=v_x(D)-v_x(\varnothing)\\
&=\hat f(x)-\mathbb E[\hat f(X)].
\end{aligned}
~~~

In this expectation `X` denotes a random background row under the chosen reference. Symmetry gives features equal credit if their marginal contributions match in every relevant coalition. The dummy property gives zero to a feature that adds nothing to any coalition value. These properties apply to the specified `vₓ`. An observational conditional expectation can credit a feature absent from the tree because its value helps predict other features.

For trees, **TreeSHAP** uses the split paths to combine coalition weights and can compute exact attributions in polynomial time for supported definitions. Interventional TreeSHAP fixes the known coordinates and averages the others over background rows, breaking dependence across the two sets. Observational conditioning instead averages over missing coordinates given the known ones. Tree-path-dependent TreeSHAP uses the training weights recorded along branches and can differ from the full observational conditional expectation. Report the output scale and background rule. Changing either can change the signed credits. These credits decompose a model prediction and do not identify the effect of intervening on the outcome in the world.

## Evidence for interpretation and decisions

The four levels in the figure answer different questions. A reliable held-out loss change needs a relevant validation population and an interpretable perturbation. Local attribution needs a reference and an output scale. A proposed action needs a study design that identifies how changing the input or policy would affect the outcome.

<figure>
  <img src="/images/ai/feature-importance-limits/interpretive-boundaries-en.svg" alt="Four rows connect training fit, held-out contribution, single-row attribution, and real-world intervention to their assumptions and possible misreadings." width="460" height="510" loading="lazy" decoding="async">
  <figcaption>Each question calls for its own evidence. Shuffling or attributing an input leaves the data-generating process untouched.</figcaption>
</figure>

**Prediction and causation.** A branch code may predict default because it marks a population served by that branch. Changing the recorded code need not affect a borrower's ability to repay. A high score can support an audit or motivate a hypothesis about branch policy. Evaluating such a policy requires a defined intervention and a credible experiment or causal identification strategy.

**Dependence on the fitted model.** Two tree ensembles can achieve nearly the same validation loss while relying on different income proxies. Breiman's **Rashomon effect** describes the coexistence of multiple equally good or nearly equally good models. Compare plausible fits before treating a ranking as a stable property of the prediction problem.

**Direction, thresholds, and interactions.** A single score does not show whether a larger input pushes predictions up, whether the effect changes past a threshold, or whether it depends on another input. With two independent balanced bits, an exclusive-or target has no association with either bit alone. A model that learns the interaction can assign both high permutation scores, while a greedy tree that stops at zero root gain can miss both. Inspect signed local distributions, supported regions of partial dependence, or a two-feature view when a joint pattern is plausible.

**Population and sampling.** Ranks and performance can change by month or subgroup. Report a mean and spread across shuffles, and assess sampling and refit variation separately. In lending, hiring, and medicine, use rankings for audits, error analysis, and hypotheses. Consequential decisions require human review and domain-specific validation. A ranking cannot establish compliance.

<div class="table-scroll" role="region" aria-label="Feature importance methods compared" tabindex="0">

| Method | Cost and data | High-cardinality noise | Correlated columns | Direction and single rows | Use |
| --- | --- | --- | --- | --- | --- |
| MDI, split count, gain, cover | Read fitted trees and training statistics | Extra split choices can win training credit | Credit follows selected splits | No signed or per-row explanation | Inspect where the model split |
| Held-out permutation | Repeated inference per column on validation or out-of-bag rows | No credit for training split search itself | Substitutes can mask reliance and shuffles can break dependencies | Signed loss change, no local prediction direction | Check fixed-model reliance |
| Grouped permutation / drop-column | Repeated inference per group / refit per removal, then evaluate on held-out rows | Compare held-out loss, with sampling variation | Share a shuffle within a group / measure what the refit can replace | Global loss change only | Test shared reliance or the cost of removal |
| TreeSHAP | Tree computations per explained row with path weights or a background sample | Can attribute reliance on fitted noise | Credit depends on the value function and background | Signed local change from a baseline | Inspect individual predictions |

</div>

Start an audit with a representative held-out baseline. Cluster related features and check the groups against domain knowledge. Compare single and grouped shuffles and refit when deciding what to remove. Inspect local contributions or partial dependence over supported values for direction and thresholds. Record the model version, loss, population, and perturbation.

## Takeaways

- MDI assigns training credit to splits. A feature with more candidate thresholds can collect credit for accidental patterns.
- Held-out permutation measures a fixed model's loss change. Grouping and conditioning answer different questions when columns share information.
- Shapley values decompose a prediction relative to a specified reference and output scale.
- Agreement across samples and credible fits supports a claim about model behavior. A causal decision needs separate evidence about the intervention.

## Exercises

1. A node receives 10 of 20 training rows. Its impurity is 0.50. The left child receives 4 rows and has impurity 0.25, and the right child receives 6 rows and has impurity 0.10. Find the node's contribution to the splitting feature's MDI for this tree.
2. An identifier leads in MDI and has validation PI near zero. Two correlated income columns rank low individually, but their joint shuffle increases validation loss. Explain both results and design one additional check before removing any of the columns.
3. A loan model gives a branch code a contribution of +0.08 for one applicant on the probability scale. Interpret this number and state what evidence would be needed to decide whether reassigning the branch changes default risk.

## Answer guidance

1. The child-weighted impurity is (4/10) × 0.25 + (6/10) × 0.10 = 0.16. The decrease is 0.34, and weighting by 10/20 gives a contribution of 0.17.
2. Searching many thresholds can fit incidental patterns in the identifier, while the paired shuffle removes shared income information from both columns. Refit the same pipeline without the identifier or without the income pair in separate trials and compare their losses on the same held-out rows.
3. The code adds eight percentage points to the model's decomposition relative to its chosen background, alongside the other feature contributions. Define what branch reassignment changes in practice and estimate the outcome under that intervention using a credible design, such as a properly designed randomized assignment where feasible.

## References

Sources consulted for this section include the original forest and MDI definitions, analyses of split bias and permutation, and the work on tree attribution and the Rashomon effect.

- Breiman (2001), [Random Forests](https://link.springer.com/article/10.1023/A:1010933404324).
- Louppe et al. (2013), [Understanding Variable Importances in Forests of Randomized Trees](https://proceedings.neurips.cc/paper/2013/hash/e3796ae838835da0b6f6ea37bcf8bcb7-Abstract.html).
- Strobl et al. (2007), [Bias in Random Forest Variable Importance Measures](https://doi.org/10.1186/1471-2105-8-25).
- Strobl et al. (2008), [Conditional Variable Importance for Random Forests](https://doi.org/10.1186/1471-2105-9-307).
- Hooker, Mentch, and Zhou (2021), [Unrestricted Permutation Forces Extrapolation](https://doi.org/10.1007/s11222-021-10057-z).
- Lundberg et al. (2020), [From Local Explanations to Global Understanding with Explainable AI for Trees](https://doi.org/10.1038/s42256-019-0138-9).
- Breiman (2001), [Statistical Modeling: The Two Cultures](https://doi.org/10.1214/ss/1009213726).

For implementation details, see the [TreeExplainer documentation](https://shap.readthedocs.io/en/stable/generated/shap.TreeExplainer.html).

The next section, Missing Values, Outliers, and Data Cleaning, examines how the quality of the input records affects what a model can learn from them.
