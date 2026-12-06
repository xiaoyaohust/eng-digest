---
title: "Hypothesis Spaces, Loss Functions, and Empirical Risk"
description: "Fit a build alert with two candidate thresholds, see how error costs change the winner, and distinguish training loss from performance on future builds."
date: 2026-12-06T17:51:53Z
topic: "A Unified Framework for Machine Learning"
order: 20
lang: en
socialTitle: "Hypothesis Spaces, Loss, and Empirical Risk"
socialDescription: "Use a build alert to see how the candidate rules, the cost of errors, and the training sample determine what a model learns."
tags: [artificial-intelligence, machine-learning, empirical-risk-minimization, loss-functions]
featured: true
draft: false
---

A build system can warn developers when a submitted job is likely to take longer than ten minutes. The warning appears at submission, so the system has to decide using information already available, which in this example is the number of changed modules. A missed warning may leave a developer waiting. Too many unnecessary warnings make the message easy to ignore. On the same history of builds, a rule that makes the fewest mistakes can differ from the rule that causes the least total cost.

This section starts **A Unified Framework for Machine Learning** after [Reading Learning Curves and Analyzing Failure Cases](/ai/reading-learning-curves-and-analyzing-failure-cases/). It assumes basic arithmetic, binary labels, and familiarity with the roles of training and evaluation data. After working through the example, you should be able to:

- Describe which prediction rules a hypothesis space permits.
- Write a loss that accounts for different kinds of mistakes.
- Compute empirical risk and identify a minimizer over a finite set of rules.
- Explain when a training average can inform a claim about future predictions.

## Describe the rules the learner can choose

A **hypothesis** is one prediction rule. Here the input is a nonnegative integer module count and the output is a binary action: 1 sends an alert and 0 stays silent. The observed label is 1 if the build took more than ten minutes and 0 otherwise. A threshold hypothesis sends an alert whenever the module count reaches or exceeds a chosen value.

```math
h_t(x)=\mathbf{1}\{x\ge t\},\qquad
\mathcal H=\{h_2,h_6\}.
```

The scalar input is `x`, the scalar parameter `t` is the threshold, and `1{condition}` is an indicator that equals 1 when the condition holds and 0 otherwise. At exactly six modules, both rules send an alert. The **hypothesis space** `H` is the set of functions available to the learner. In this exercise the candidate thresholds are fixed before looking at the labels. Fitting selects one threshold. Each rule gives an answer for any valid count, including counts absent from training.

This restriction assumes that once the rule starts alerting, higher counts cannot turn the alert off. It also limits the lowest loss training can achieve. If two builds with the same count have different outcomes, every deterministic rule using only that count must give them the same answer. Adding cache status would change the available inputs and allow rules that distinguish the builds. Training longer within the original pair of thresholds cannot recover information absent from the input.

```mermaid
flowchart LR
    H["Candidate rules<br/>Hypothesis space"] --> P["Predict for each<br/>training input"]
    P --> L["Score each prediction<br/>with the observed label"]
    L --> R["Average losses<br/>for each rule"]
    R --> M["Select a rule with<br/>minimum average"]
```

*Figure 1. The hypothesis space determines which rules can enter the comparison. The loss and the training examples determine how those rules are scored.*

## Give each prediction a cost

A **loss function** assigns a numerical cost to a prediction and its observed outcome. For hard binary predictions, **zero-one loss** gives every mistake a cost of 1. The risk under this loss is a fraction of incorrect predictions. To give missed warnings a larger cost, assign a false negative a cost of 4 and a false positive a cost of 1. These are illustrative costs chosen before the comparison.

```math
\ell_{01}(\widehat y,y)=\mathbf{1}\{\widehat y\ne y\},
\qquad
\ell_{w}(\widehat y,y)=
4\mathbf{1}\{\widehat y=0,\ y=1\}
+\mathbf{1}\{\widehat y=1,\ y=0\}.
```

The scalars `y` and `ŷ` denote the label and prediction. In the weighted loss, a correct decision makes both indicators zero. A missed slow build activates the first term and an unnecessary alert activates the second. Averaging these costs gives cost units per build. A model that minimizes this average may make more mistakes overall while missing fewer slow builds. The loss captures that tradeoff. Notification fatigue and time saved would each need their own measurements.

Keep the training objective distinct from the metrics used to judge a release. An operational review might also count alerts per day or report the missed warning rate separately. If alert volume is capped, a per-build average can leave that constraint unrepresented. In a real alerting system, the cost ratio and release criteria would need evidence about developer workflow.

## Average the loss on the training sample

Let the training sample `S` consist of `n > 0` pairs `(xᵢ, yᵢ)`. Here the input vector and label vector each have length `n`. One hypothesis produces a prediction vector of the same length. The **empirical risk** of that hypothesis is the sample mean of its losses. The **population risk** is the expected loss on a pair `(X, Y)` drawn from the target distribution `D`.

```math
\widehat R_S(h)=\frac{1}{n}\sum_{i=1}^{n}\ell(h(x_i),y_i),
\qquad
R_D(h)=\mathbb E_{(X,Y)\sim D}[\ell(h(X),Y)].
```

Both quantities are scalars in the units of the loss. The training average weights the observed rows equally. The expectation weights outcomes by how often they occur under `D`, which should describe the builds on which the alert will operate. A sample of ordinary daytime builds may poorly describe a release window. If there are no training rows, the sample average is undefined.

**Empirical risk minimization**, or ERM, selects a rule from the hypothesis space with the smallest training average. The notation `arg min` returns the minimizing rule or rules. The minimum value is the corresponding scalar loss. A finite, nonempty set with finite losses has at least one minimizer. Here an exact search checks both rules and takes the first in the declared order if they tie. In a larger space, a numerical optimizer may return a rule whose training loss is above the minimum.

```math
\widehat h\in\operatorname*{arg\,min}_{h\in\mathcal H}\widehat R_S(h).
```

## Fit two alert thresholds by hand

The six training builds below are synthetic. The labels were chosen to make every error visible. In particular, the build with two changed modules was slow, while the next three builds finished within ten minutes. No threshold that alerts at or above its cutoff can match all six labels.

<div class="table-scroll" role="region" aria-label="Synthetic build labels and predictions from two alert thresholds" tabindex="0">

| Changed modules | Slow build | Alert at 2 or more | Alert at 6 or more |
| ---: | ---: | ---: | ---: |
| 1 | 0 | 0 | 0 |
| 2 | 1 | 1 | 0 |
| 3 | 0 | 1 | 0 |
| 4 | 0 | 1 | 0 |
| 5 | 0 | 1 | 0 |
| 6 | 1 | 1 | 1 |

</div>

The threshold at 2 alerts unnecessarily on counts 3, 4, and 5. It catches both slow builds. Its average is `3/6 = 0.5` under either loss. The threshold at 6 misses the slow build with count 2 and makes no other mistake. Its zero-one risk is `1/6`. Its weighted risk is `4/6`. With equal error costs, ERM chooses threshold 6. With the specified weighted costs, it chooses threshold 2. The training rows and candidate rules stayed the same throughout the comparison.

To see what more flexibility can buy, add a lookup family. For each count observed in training, permit a separate binary answer and define silence for unseen counts. Because these six counts are distinct, a rule can memorize their labels and reach zero training risk under either loss. Consider four separate synthetic builds with counts 7 through 10 and labels `[1, 0, 1, 1]`. The lookup rule misses three warnings, with weighted average `12/4 = 3`. Both thresholds alert on all four builds and incur `1/4 = 0.25`. This small example exposes the effect of the lookup rule's default. The constructed test rows establish no general performance ranking.

## Reproduce the comparison

The program requires Python and NumPy. The prediction matrix has shape `(2, 6)`, with one row per threshold and one column per training build. Broadcasting compares each row with the same label vector. The mean across columns yields one empirical risk per threshold. Both losses are declared before fitting. The held out labels enter only the final calculation. The printed results were verified by running the example.

```python
import numpy as np


def weighted_losses(predictions, labels, miss_cost):
    missed = (predictions == 0) & (labels == 1)
    unnecessary = (predictions == 1) & (labels == 0)
    return miss_cost * missed + unnecessary


def main():
    train_x = np.array([1, 2, 3, 4, 5, 6])
    train_y = np.array([0, 1, 0, 0, 0, 1])
    thresholds = np.array([2, 6])
    predictions = thresholds[:, None] <= train_x

    for miss_cost in (1, 4):
        risks = weighted_losses(predictions, train_y, miss_cost).mean(axis=1)
        chosen = thresholds[risks.argmin()]
        scores = ", ".join(f"{risk:.3f}" for risk in risks)
        print(f"Miss cost {miss_cost}: risks [{scores}], threshold {chosen}")

    # Evaluate the fixed rules on separate synthetic builds.
    test_x = np.array([7, 8, 9, 10])
    test_y = np.array([1, 0, 1, 1])
    threshold_predictions = thresholds[:, None] <= test_x
    lookup_predictions = np.isin(test_x, train_x[train_y == 1])
    threshold_risks = weighted_losses(threshold_predictions, test_y, 4).mean(axis=1)
    lookup_risk = weighted_losses(lookup_predictions, test_y, 4).mean()
    print(f"Held out weighted risk: thresholds {threshold_risks.tolist()}, lookup {lookup_risk:.2f}")


if __name__ == "__main__":
    main()
```

```text
Miss cost 1: risks [0.500, 0.167], threshold 6
Miss cost 4: risks [0.500, 0.667], threshold 2
Held out weighted risk: thresholds [0.25, 0.25], lookup 3.00
```

## Explain the gap between fitting and prediction

For a fixed rule chosen independently of a sample drawn from the target population, the expected sample average equals its population risk, provided the expected loss exists. Each term has the same expectation, so the sum has `n` times that expectation and dividing by `n` cancels the factor. The ERM winner depends on the sample itself. The argument for a fixed rule does not carry over to the winning training score. A rule can win partly because its mistakes happened to be scarce in these particular rows.

A useful conditional result separates this sampling issue from fitting. Suppose every candidate's empirical risk differs from its population risk by at most `ε`, and a population minimizer `h*` exists in the space. First bound the chosen rule's population risk by its empirical risk plus `ε`. Then use the fact that ERM had access to `h*` and achieved a training risk no larger than that rule's. Finally apply the same deviation limit to `h*`:

```math
R_D(\widehat h)
\le \widehat R_S(\widehat h)+\varepsilon
\le \widehat R_S(h^*)+\varepsilon
\le R_D(h^*)+2\varepsilon.
```

The bound concerns the best rule **inside the same space**. It says nothing about whether that space contains a satisfactory predictor. It also requires the deviation bound to hold for the whole space at once. For a fixed finite candidate set, independent samples from the target distribution and bounded losses allow learning theory to quantify this condition. Six synthetic examples provide no basis for asserting a small deviation in production. [Stanford CS229 notes on learning theory, sections 2 and 3](https://cs229.stanford.edu/notes2020spring/cs229-notes4.pdf).

In practice, inspect which part of the setup is limiting performance. A poor rule on the training set may reflect missing features or a restricted hypothesis space. A low training average followed by a much higher evaluation average calls for checking memorization, repeated examples, and changing workloads. If several models or cost ratios are tried using validation data, reserve separate test data to evaluate the final choice. Make sure evaluation uses only features available when the alert would fire, and report errors by groups where the cost of missing a warning differs.

## Takeaways

- The hypothesis space defines the rules a learner can express and compare.
- The loss defines the cost of a single prediction. Changing it can change the fitted rule on identical data.
- Empirical risk is the average loss on the observed sample. ERM selects a rule by that average.
- Evidence about future predictions depends on the target population and the evaluation procedure.

## Exercises

1. Replace the missed warning cost of 4 with a positive value `c`, keeping the false positive cost at 1. Find the values for which each threshold wins and state the result at the tie under the declared order.
2. Add another training build with count 2 and label 0. Can a deterministic lookup rule based only on count still achieve zero training risk? Under the original weighted loss, choose the lookup answer for count 2 and compute its smallest possible training risk.
3. A team picks a threshold on the training rows, then tries ten cost ratios and uses the held out rows to choose one. What role have those rows taken, and what data should estimate the selected procedure's final performance?

## Answer guidance

1. The risks are `3/6` at threshold 2 and `c/6` at threshold 6. Threshold 6 wins for `0 < c < 3`. Threshold 2 wins for `c > 3`. At `c = 3` both minimize the risk. The declared order selects threshold 2.
2. The two builds with count 2 require different answers, so zero loss is impossible. Alerting costs 1 on the fast build. Silence costs 4 on the slow one. Predict 1 for count 2, match the other training labels, and obtain `1/7`.
3. Those rows now form a validation set because they influenced selection. Evaluate the frozen procedure on separate test builds whose labels played no role in selecting it, using a split that reflects the intended operating period.
