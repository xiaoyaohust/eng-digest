---
title: "Evaluation Metrics, Decision Thresholds, and Probability Calibration"
description: "Compare regression and classification metrics, derive a cost-based decision threshold, and measure what probability calibration changes in NumPy."
date: 2026-12-27T23:57:00Z
topic: "Regression and Classification Models"
order: 31
lang: en
socialTitle: "Evaluation Metrics, Decision Thresholds, and Probability Calibration"
socialDescription: "Compare regression and classification metrics, derive a cost-based decision threshold, and measure what probability calibration changes in NumPy."
socialImage:
  src: /images/ai/metrics-thresholds-calibration/social-en.png
  alt: "Evaluation Metrics, Decision Thresholds, and Probability Calibration with a reliability diagram."
  width: 1200
  height: 630
tags: [artificial-intelligence, machine-learning, evaluation, classification, probability]
draft: false
---

In a hypothetical payment system, missing a fraudulent transaction costs 900 units and sending a legitimate transaction for review costs 100. If fraud accounts for 2% of transactions, approving everything gives 98% accuracy. Two models might even sort transactions in exactly the same order while assigning different probabilities. A transaction given a 15% chance of fraud merits review under these costs, while one given a 5% chance merits approval. The meaning of the numerical forecast matters as soon as it determines an action.

By the end of this section, you should be able to do four things.

- Choose regression and classification metrics that reflect the prediction task and the consequences of errors.
- Explain how class prevalence changes the interpretation of ROC and precision–recall curves.
- Derive a decision threshold from error costs and evaluate it on held-out data.
- Diagnose probability calibration and compare sigmoid, temperature, and isotonic calibration.

## Match the metric to the prediction

For a regression target `yᵢ` and scalar prediction `ŷᵢ`, let `eᵢ = ŷᵢ − yᵢ` for each of `n` observations. Let `ȳ` be the mean of the evaluation targets. Four familiar scores describe different aspects of those residuals.

~~~math
\begin{gathered}
\mathrm{MSE}=\frac{1}{n}\sum_i e_i^2,\quad
\mathrm{RMSE}=\sqrt{\mathrm{MSE}},\\
\mathrm{MAE}=\frac{1}{n}\sum_i|e_i|,\\
R^2=1-\frac{\sum_i e_i^2}{\sum_i(y_i-\bar y)^2}.
\end{gathered}
~~~

Squaring gives large residuals disproportionate weight. MSE has squared target units, while RMSE restores the original units and ranks models identically to MSE on the same data. MAE is also in target units and a residual twice as large contributes exactly twice as much. Minimizing conditional expected squared error gives the conditional mean, since expanding about that mean adds a squared displacement. Under absolute error, moving a prediction slightly increases loss for cases on one side and decreases it for cases on the other. A conditional median balances the two sides, including ties. Both losses treat overprediction and underprediction of equal size alike. When their costs differ, consider an asymmetric loss such as quantile loss. The unitless `R²` compares squared error to predicting `ȳ` everywhere. It can be negative, and the formula is undefined for constant targets.

For binary classification, mark an example positive when its score is at least the threshold `τ`. The confusion matrix counts cases at that operating point. A true positive (TP) is a correct alert and a false positive (FP) is a false alert. A false negative (FN) is a missed positive and a true negative (TN) is a correctly cleared case.

<div class="table-scroll" role="region" aria-label="Binary classification metrics from the confusion matrix" tabindex="0">

| Quantity | Calculation | Interpretation |
| --- | --- | --- |
| Accuracy | `(TP + TN) / n` | Fraction of all labels predicted correctly |
| Precision | `TP / (TP + FP)` | Fraction of alerts that are positive |
| Recall or true-positive rate (TPR) | `TP / (TP + FN)` | Fraction of positives caught |
| False-positive rate (FPR) | `FP / (FP + TN)` | Fraction of negatives flagged |
| Specificity | `1 − FPR` | Fraction of negatives cleared |

</div>

An empty denominator leaves the corresponding rate undefined. With precision `P` and recall `R`, the weighted harmonic mean `Fᵦ` combines them when the expression is defined.

~~~math
F_\beta=\frac{(1+\beta^2)PR}{\beta^2 P+R},\qquad \beta>0 .
~~~

At `β = 1`, the resulting `F₁` is a harmonic mean that penalizes a gap between precision and recall. Values above 1 give recall more weight, and values below 1 favor precision. `Fᵦ` omits true negatives and has no term for an actual error cost.

### Across thresholds

The receiver operating characteristic (ROC) curve traces TPR against FPR across thresholds. Its area, ROC-AUC, is the probability that a randomly chosen positive outranks a randomly chosen negative, plus half the probability of a tie. The precision–recall (PR) curve plots precision against recall across the same thresholds. Several conventions summarize the area under a PR curve. Here we report **average precision** (AP), which weights each precision by the increase in recall at that threshold. Trapezoidal PR-AUC can give a different value.

Let `π = P(Y = 1)` be the positive prevalence. Among all cases, the fraction of true alerts is `π × TPR` and the fraction of false alerts is `(1 − π) × FPR`. Dividing by their sum gives precision at the operating point.

~~~math
\mathrm{Precision}=
\frac{\pi\,\mathrm{TPR}}
     {\pi\,\mathrm{TPR}+(1-\pi)\,\mathrm{FPR}} .
~~~

At TPR 0.80 and FPR 0.05, prevalence of 1% gives about 14% precision. A small FPR applied to many negatives can dominate the review queue. Under a change in prevalence alone with fixed class-conditional score distributions, the ROC curve stays the same and precision falls as positives become rarer. The PR curve therefore needs the prevalence of the population it describes. A random ranking has a population PR baseline of `π`.

<figure>
  <img src="/images/ai/metrics-thresholds-calibration/roc-pr-en.svg" alt="ROC and precision–recall curves for the same scores, with random ranking baselines. ROC-AUC is 0.9185 and average precision is 0.3678 at 1.855% test prevalence." width="460" height="548">
  <figcaption>Figure 1. The same synthetic test scores give ROC-AUC 0.9185 and AP 0.3678 at 1.855% prevalence. The dashed lines show the random ranking references for each plot. The PR curve shows how precision drops as more positives are caught.</figcaption>
</figure>

### Across probability forecasts

If `yᵢ ∈ {0, 1}` and `p̂ᵢ` is the forecast probability of class 1, the **Brier score** is a mean squared error. **Log loss** is the mean negative log-likelihood of the observed labels. Let `qᵢ` denote the forecast probability assigned to the observed label, and take natural logs.

~~~math
\begin{aligned}
\mathrm{Brier}&=\frac{1}{n}\sum_i(\hat p_i-y_i)^2,\\
q_i&=\hat p_i^{y_i}(1-\hat p_i)^{1-y_i},\\
\mathrm{LogLoss}&=-\frac{1}{n}\sum_i\log q_i .
\end{aligned}
~~~

Expanding `log qᵢ` gives `yᵢ log p̂ᵢ + (1 − yᵢ) log(1 − p̂ᵢ)`. Use the limiting convention for a zero-weighted log term. Assigning probability zero to an event that occurs gives infinite log loss. Both losses are strictly proper. If an event has true probability `r`, the expected Brier loss of reporting `q` is `r(1 − r) + (q − r)²`. Expected log loss equals the entropy of the true Bernoulli distribution plus its KL divergence to the reported distribution. Both expectations are minimized at `q = r`.

Calibration rewards forecasts that agree with observed frequencies. Resolution rewards forecasts that separate groups with different event rates. A forecast that always reports `π` can be calibrated and has zero resolution. In the Brier decomposition, uncertainty comes from the overall event variance, the reliability penalty increases when forecasts miss their group frequencies, and greater resolution lowers the score when group frequencies differ from the overall rate. Both probability losses can improve when forecasts assign more accurate risks to distinct groups. Compare them with a prevalence baseline and use a reliability diagram to diagnose where errors arise.

<div class="table-scroll" role="region" aria-label="Metrics by evaluation target" tabindex="0">

| Evaluation target | Suitable measures | What to check |
| --- | --- | --- |
| Continuous prediction | MAE, RMSE, `R²` | Units, large errors, and baseline variance |
| A fixed alert policy | Precision, recall, FPR, expected cost | Error counts at the chosen threshold |
| Ranking a review queue | ROC-AUC and AP | Target prevalence and recall at usable precision |
| Forecasting individual risk | Brier score and log loss | Calibration by risk band and resolution |

</div>

## Price the decision

First estimate the posterior `p(x) = P(Y = 1 | X = x)` for input `x`. Then choose an action using its consequences. Assume correct decisions cost zero and the costs `c_FP > 0` and `c_FN > 0` are constant across cases. Reviewing costs `c_FP` only if the transaction is legitimate. Approving costs `c_FN` only if it is fraudulent. Review when its conditional expected cost is no greater.

~~~math
\begin{aligned}
(1-p)c_{\mathrm{FP}}&\le p c_{\mathrm{FN}},\\
c_{\mathrm{FP}}&\le p(c_{\mathrm{FP}}+c_{\mathrm{FN}}),\\
p&\ge\tau^*=\frac{c_{\mathrm{FP}}}{c_{\mathrm{FP}}+c_{\mathrm{FN}}}.
\end{aligned}
~~~

The costs are equal at `τ*`, the Bayes-optimal threshold under these assumptions. In particular, 0.50 is optimal for equal error costs. The payment example gives `100 / (100 + 900) = 0.10`. Using the same four hypothetical transactions and treating their probabilities as given, each row contributes the expected loss of the selected action.

<div class="table-scroll" role="region" aria-label="Conditional costs for four transactions" tabindex="0">

| Fraud probability | Loss if reviewed | Loss if approved | Loss at 0.50 | Loss at 0.10 |
| --- | ---: | ---: | ---: | ---: |
| 0.04 | 96 | 36 | 36 | 36 |
| 0.12 | 88 | 108 | 108 | 88 |
| 0.30 | 70 | 270 | 270 | 70 |
| 0.60 | 40 | 540 | 40 | 40 |
| **Total** | | | **454** | **234** |

</div>

<figure>
  <img src="/images/ai/metrics-thresholds-calibration/threshold-cost-en.svg" alt="Expected test-set cost across thresholds for the raw, Platt, and isotonic forecasts. At 0.10, costs are 233,118, 222,370, and 226,282 respectively. The raw forecast at 0.50 costs 235,703." width="460" height="513">
  <figcaption>Figure 2. The simulator supplies the true posterior to evaluate each policy on fixed test inputs. The lower panel shows the cost differences near the two prespecified thresholds, 0.10 and 0.50. Learning a threshold from the test curves would bias its evaluation.</figcaption>
</figure>

If costs change and the fitted probabilities still describe the deployment population, recompute `τ*` without retraining. If costs vary by transaction, apply the same comparison with case-specific costs. Capacity limits can also constrain how many transactions can be reviewed. When choosing a threshold from labeled data, use validation examples held out from model training. Freeze the selected threshold, then evaluate on test data. Searching the test set and reporting the winning cost rewards chance fluctuations in that sample.

## Make scores interpretable as probabilities

A forecast `p̂(X)` is perfectly calibrated when its conditional event rate matches its reported value `q`, for values of `q` that occur in the forecast distribution.

~~~math
P(Y=1\mid\hat p(X)=q)=q.
~~~

A strictly increasing transformation preserves score order and ties, so ROC-AUC and AP are unchanged. Probability values and the cases crossing a fixed numerical threshold can change. An [SVM](/ai/support-vector-machines-and-kernel-methods/) outputs a signed margin score whose scale depends on the fit. Naive Bayes can count correlated evidence repeatedly when its independence assumption fails, pushing probabilities toward 0 and 1. Large neural models can also assign excessive confidence under some training conditions.

A **reliability diagram** groups predicted probabilities into bins. Each nonempty bin `Bₘ` contributes the mean prediction `conf(Bₘ)` on the horizontal axis and the observed positive fraction `acc(Bₘ)` on the vertical axis. Here `acc` is an event rate. The diagonal represents agreement. **Expected calibration error** (ECE) estimates the average absolute gap using bin counts as weights for `n` examples and `M` bins.

~~~math
\begin{aligned}
d_m&=\left|\mathrm{acc}(B_m)-\mathrm{conf}(B_m)\right|,\\
\mathrm{ECE}&=\sum_{m=1}^M\frac{|B_m|}{n}d_m.
\end{aligned}
~~~

Empty bins contribute zero. Broad bins can hide offsetting errors, and narrow bins can give noisy estimates. Compare ECE under the same binning rule and inspect counts, especially around the decision threshold.

### Eight forecasts by hand

In this illustrative sample, sharpen the probabilities with `g(p) = p² / [p² + (1 − p)²]`. This doubles the log-odds and retains the ordering. Bin the forecasts into `[0, 0.5)` and `[0.5, 1]`.

<div class="table-scroll" role="region" aria-label="Observed labels and the effects of sharpening probabilities" tabindex="0">

| Case | Label | Original | Sharpened |
| --- | ---: | ---: | ---: |
| A | 0 | 0.25 | 0.10 |
| B | 0 | 0.25 | 0.10 |
| C | 0 | 0.25 | 0.10 |
| D | 1 | 0.25 | 0.10 |
| E | 0 | 0.75 | 0.90 |
| F | 1 | 0.75 | 0.90 |
| G | 1 | 0.75 | 0.90 |
| H | 1 | 0.75 | 0.90 |

</div>

Both binnings have observed frequencies 0.25 and 0.75. The original means match those frequencies, so ECE is 0. Sharpening moves each mean 0.15 away, giving ECE `(4/8) × 0.15 + (4/8) × 0.15 = 0.15`. In each bin, three forecasts have a small error and one has a large error. The Brier score increases from `[3 × 0.25² + 0.75²] / 4 = 0.1875` to `[3 × 0.10² + 0.90²] / 4 = 0.2100`. Of the 16 positive–negative pairs, nine are correctly ordered and six are tied in both versions. ROC-AUC stays at `(9 + 6/2) / 16 = 0.75`.

### Fit a calibration map on held-out predictions

Freeze the base model first and fit the map on an independent calibration split. A map fitted on training predictions can learn the model's in-sample confidence patterns, which can differ from those on new examples.

Platt scaling fits `p̂_cal = σ(as + b)` to a binary score `s` by minimizing log loss. The sigmoid `σ(u) = 1 / (1 + e⁻ᵘ)` adjusts location and slope, and `a > 0` preserves the ranking. Temperature scaling divides each of `K` logits `z ∈ ℝᴷ` by the same positive scalar `T` before applying `softmax(z / T)`. Fit `T` by validation log loss. If `T > 1`, the probabilities move toward uniform. The within-example logit order and argmax stay fixed. In multiclass problems, a given class's probability ordering across different examples can change.

Isotonic regression fits a nondecreasing step function by minimizing squared error on the calibration labels. The **pool adjacent violators algorithm** (PAVA) starts with ordered score groups. Whenever two adjacent group means decrease, merge the groups and recompute their weighted mean, checking again against the previous group. Flat stretches can create tied forecasts, changing ROC-AUC or AP. Small calibration sets can produce large steps or extreme estimates based on few examples.

<div class="table-scroll" role="region" aria-label="Comparison of calibration methods" tabindex="0">

| Method | Shape and parameter count | Data and fitting trade-off | Multiclass support |
| --- | --- | --- | --- |
| Platt scaling | Sigmoid, two parameters | Can fit a sigmoid-shaped distortion with relatively few examples | Binary by default, with one-vs-rest extensions |
| Temperature scaling | Shared logit multiplier, one parameter | Low fitting variance, limited to changing logit scale | Direct |
| Isotonic regression | Monotone steps, count learned from data | Flexible shape, greater overfitting risk with sparse data | Binary by default, with one-vs-rest extensions |

</div>

## Test the forecasts on synthetic data

This illustrative experiment needs Python and NumPy and uses no external data. One scalar feature is drawn per case. Its class-conditional distributions are normal with unit variance and means 0 and 2, with positive prior 0.02. The feature and label arrays each have shape `(60000,)`. Each split contains 20,000 examples. The logistic Newton update solves a two-parameter system for slope and intercept. After fitting on training data, an affine transformation deliberately distorts the logits to produce an uncalibrated baseline.

The calibration split fits both maps and supplies an optional threshold for the Platt policy, chosen by minimizing realized cost over a prespecified grid. Method or policy selection with many candidates calls for a separate validation split or cross-validation. Test labels are used for metrics only. The script also computes the true posterior on test inputs via Bayes' rule, using the known simulator. Its log-odds are the prior log-odds plus the difference between the two Gaussian log densities. Summing conditional losses under that posterior gives expected cost for the fixed test inputs. Realized cost uses the sampled labels and can differ.

~~~python
import numpy as np


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -500, 500)))


def fit_logistic(x, y):
    slope, intercept = 0.0, 0.0
    for _ in range(15):
        p = sigmoid(slope * x + intercept)
        residual, curvature = p - y, p * (1 - p)
        cross = np.sum(curvature * x)
        gradient = [np.sum(residual * x), residual.sum()]
        hessian = [[np.sum(curvature * x**2), cross], [cross, curvature.sum()]]
        step = np.linalg.solve(hessian, gradient)
        slope -= step[0]
        intercept -= step[1]
    return slope, intercept


def fit_isotonic(scores, y):
    # Give repeated scores a single block with their combined weight.
    values, groups, counts = np.unique(scores, return_inverse=True, return_counts=True)
    totals = np.bincount(groups, weights=y)
    blocks = []
    for score, count, total in zip(values, counts, totals):
        blocks.append((score, count, total))
        while len(blocks) >= 2:
            left, right = blocks[-2:]
            if left[2] / left[1] <= right[2] / right[1]:
                break
            blocks[-2:] = [(left[0], left[1] + right[1], left[2] + right[2])]
    starts, counts, totals = np.asarray(blocks).T

    def predict(scores):
        index = np.searchsorted(starts, scores, side="right") - 1
        return (totals / counts)[np.maximum(index, 0)]

    return predict


def ranking(p, y):
    # Evaluate thresholds after complete groups of tied scores.
    order = np.argsort(-p)
    sorted_p = p[order]
    ends = np.r_[np.flatnonzero(sorted_p[1:] != sorted_p[:-1]), len(p) - 1]
    tp = np.cumsum(y[order])[ends]
    recall = np.r_[0, tp / y.sum()]
    fpr = np.r_[0, (ends + 1 - tp) / (len(y) - y.sum())]
    precision = tp / (ends + 1)
    auc = np.sum(np.diff(fpr) * (recall[:-1] + recall[1:]) / 2)
    ap = np.sum(np.diff(recall) * precision)
    return auc, ap, fpr, recall, precision


def reliability(p, y):
    bins = np.minimum((10 * p).astype(int), 9)
    counts = np.bincount(bins, minlength=10)
    used = counts > 0
    conf = np.bincount(bins, weights=p, minlength=10)[used] / counts[used]
    freq = np.bincount(bins, weights=y, minlength=10)[used] / counts[used]
    ece = np.sum(counts[used] * np.abs(conf - freq)) / len(y)
    return ece, conf, freq


def metrics(p, y):
    auc, ap, *_ = ranking(p, y)
    safe = np.clip(p, 1e-6, 1 - 1e-6)
    log_loss = -np.mean(y * np.log(safe) + (1 - y) * np.log1p(-safe))
    return auc, ap, np.mean((p - y) ** 2), log_loss, reliability(p, y)[0]


def total_cost(p, truth, threshold):
    # Labels give realized cost. True probabilities give conditional expected cost.
    return np.where(p >= threshold, 100 * (1 - truth), 900 * truth).sum()


rng = np.random.default_rng(42)
prior, separation = 0.02, 2.0
y = (rng.random(60_000) < prior).astype(int)
x = rng.normal(size=y.size) + separation * y
train, calibration, test = np.split(rng.permutation(y.size), 3)

slope, intercept = fit_logistic(x[train], y[train])
# Deliberately sharpen and shift the learned logits to simulate a distorted score.
score = 1.8 * (slope * x + intercept) + 2.7
a, b = fit_logistic(score[calibration], y[calibration])
isotonic = fit_isotonic(score[calibration], y[calibration])
test_p = {
    "Raw": sigmoid(score[test]),
    "Platt": sigmoid(a * score[test] + b),
    "Isotonic": isotonic(score[test]),
}

# Freeze the validation choice before computing any test metrics.
grid = np.arange(1, 51) / 100
cal_p = sigmoid(a * score[calibration] + b)
tuned = grid[np.argmin([total_cost(cal_p, y[calibration], t) for t in grid])]
bayes = 100 / (100 + 900)
# Under the simulator, X | Y has unit variance and mean 0 or separation.
truth = sigmoid(np.log(prior / (1 - prior)) + separation * x[test] - separation**2 / 2)
policies = [("Raw", 0.50), ("Raw", bayes), ("Platt", bayes), ("Isotonic", bayes), ("Platt", tuned)]

print(f"Test prevalence: {y[test].mean():.5f}")
print("Model      ROC-AUC      AP    Brier  Log loss     ECE")
for name, p in test_p.items():
    print(f"{name:8s}", " ".join(f"{value:8.4f}" for value in metrics(p, y[test])))
print("Policy    Threshold   Realized   Expected")
for name, threshold in policies:
    p = test_p[name]
    realized = total_cost(p, y[test], threshold)
    expected = total_cost(p, truth, threshold)
    print(f"{name:8s} {threshold:9.2f} {realized:10.0f} {expected:10.0f}")
~~~

The local run produced the following output. Log loss uses probabilities clipped to the interval from `10⁻⁶` to `1 − 10⁻⁶` to keep the reported estimate finite. ECE uses ten equal-width bins.

~~~text
Test prevalence: 0.01855
Model      ROC-AUC      AP    Brier  Log loss     ECE
Raw        0.9185   0.3678   0.0209   0.0818   0.0201
Platt      0.9185   0.3678   0.0143   0.0597   0.0033
Isotonic   0.9179   0.3349   0.0144   0.0600   0.0031
Policy    Threshold   Realized   Expected
Raw           0.50     213500     235703
Raw           0.10     234900     233118
Platt         0.10     212600     222370
Isotonic      0.10     224200     226282
Platt         0.08     223500     225649
~~~

<figure>
  <img src="/images/ai/metrics-thresholds-calibration/reliability-en.svg" alt="The reliability diagram shows the raw curve below the diagonal and both recalibrated curves closer to it. Brier scores are 0.0209, 0.0143, and 0.0144. ECE values are 0.0201, 0.0033, and 0.0031." width="460" height="385">
  <figcaption>Figure 3. Each point represents a nonempty test bin. The dashed diagonal shows perfect agreement. Both fitted maps reduce Brier score and ECE, though some high-probability bins still have large gaps.</figcaption>
</figure>

Platt preserves both ranking metrics and improves the probability scores in this run. Isotonic gives almost the same ROC-AUC, while ties in its steps lower AP from 0.3678 to 0.3349. Platt at 0.10 lowers expected loss compared with either raw policy shown. The validation-selected 0.08 fares worse than 0.10 on this test. A different calibration sample could select a different empirical threshold, and a different test sample could change the realized costs.

## Validate the policy after deployment

Evaluation should match deployment prevalence and labeling conditions. Track alert volumes, error rates, and reliability around the operating threshold. When fraud prevalence or the relationship between features and outcomes changes, historical calibration may fail. Compare recent labeled cohorts with earlier ones and check how delayed or selectively observed labels affect the comparison. In medical screening, credit, and safety review, audit calibration, error rates, and costs by relevant group, report uncertainty for small groups, and have people review threshold changes and consequential cases.

## References

**Consulted**

- Saito and Rehmsmeier (2015), [The Precision-Recall Plot Is More Informative than the ROC Plot When Evaluating Binary Classifiers on Imbalanced Datasets](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0118432).
- Murphy (1973), [A New Vector Partition of the Probability Score](https://journals.ametsoc.org/doi/abs/10.1175/1520-0450%281973%29012%3C0595%3AANVPOT%3E2.0.CO%3B2).
- Niculescu-Mizil and Caruana (2005), [Predicting Good Probabilities With Supervised Learning](https://icml.cc/Conferences/2005/proceedings/papers/079_GoodProbabilities_NiculescuMizilCaruana.pdf).
- Guo, Pleiss, Sun, and Weinberger (2017), [On Calibration of Modern Neural Networks](https://proceedings.mlr.press/v70/guo17a.html).

**Further reading**

- Brier (1950), [Verification of Forecasts Expressed in Terms of Probability](https://journals.ametsoc.org/view/journals/mwre/78/1/1520-0493_1950_078_0001_vofeit_2_0_co_2.xml).
- Platt (1999), [Probabilistic Outputs for Support Vector Machines and Comparisons to Regularized Likelihood Methods](https://home.cs.colorado.edu/~mozer/Teaching/syllabi/6622/papers/Platt1999.pdf).

## Takeaways

- MAE and RMSE penalize residuals differently. Select them according to the errors that matter for the prediction.
- ROC-AUC summarizes ranking, while AP describes precision across gains in recall at a given prevalence.
- With calibrated posteriors and fixed error costs, a cost ratio determines the decision threshold.
- Fit calibration maps on held-out predictions and check both probability scores and the reliability curve.

## Exercises

1. A false alert costs 30, a missed case costs 270, and correct decisions cost zero. Derive the threshold. Compute the total expected loss for risks 0.05 and 0.20 at that threshold and at 0.50.
2. A colleague fits isotonic regression on the base model's training predictions and selects a cutoff on the test labels. Identify the two sources of bias and specify the data flow for a valid final evaluation.
3. A strictly increasing map takes the eight original forecasts to 0.40 and 0.60. Compute ECE under the same two bins and state what happens to ROC-AUC and Brier score.

### Answer guidance

1. The threshold is `30 / (30 + 270) = 0.10`. Approve the first case and review the second for `13.5 + 24 = 37.5`. At 0.50, approve both for `13.5 + 54 = 67.5`.
2. Fitting the map on training predictions uses confidence patterns from examples the model has already seen. Picking the cutoff on test labels makes the resulting test cost a selected minimum. Fit the model on training data, fit the map and select the cutoff on held-out calibration or validation data, then report the frozen policy on untouched test data.
3. The two bins each differ from the observed rate by 0.15, so ECE is 0.15. Pair order and ties are unchanged, so ROC-AUC stays at 0.75. Brier rises to `[3 × 0.40² + 0.60²] / 4 = 0.21`.

The next section, **How Decision Trees Partition Data**, moves from scoring with linear and kernel models to learning predictions by dividing the input space along feature axes.
