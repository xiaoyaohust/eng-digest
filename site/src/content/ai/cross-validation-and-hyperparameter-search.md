---
title: "Cross-Validation and Hyperparameter Search"
description: "Choose a validation split, tune ridge regression within folds, and measure the selected procedure on held-out data."
date: 2026-12-19T22:07:48Z
topic: "A Unified Framework for Machine Learning"
order: 24
lang: en
socialTitle: "Cross-Validation and Hyperparameter Search"
socialDescription: "Tune a ridge model with fold-local preprocessing, grid and random search, and a final held-out test."
tags: [artificial-intelligence, machine-learning, cross-validation, hyperparameter-search, ridge-regression]
draft: false
---

A team has 120 build records and wants to predict how long the next build will take. Its polynomial regression can bend to fit the observed durations. A ridge penalty controls how much it bends, but the preferred penalty changes when the team redraws a single validation split. Testing every candidate on the data reserved for the final report would make that report depend on the tuning decisions. The team needs to compare candidates on several partitions of its development data and keep a separate set for final evaluation.

The example uses squared error and the ridge penalty introduced in [Regularization and Model Selection](/ai/regularization-and-model-selection/?lang=en). After working through the section, you should be able to do four things.

- Choose a split that matches the unit and timing of future predictions.
- Compute a cross-validation score with preprocessing fitted independently in each fold.
- Allocate a fixed tuning budget across candidate settings.
- Use nested cross-validation to compare search procedures and evaluate the final refit on a reserved test set.

## What a fold measures

A **parameter** is learned when a model is fitted. In ridge regression the intercept and the feature coefficients are parameters. A **hyperparameter** controls the fitting procedure. The penalty strength is a hyperparameter because each strength defines a different fitting objective. We write `λ` for a setting throughout. Here it is a scalar. In a search over penalty strength and polynomial degree, it would denote a pair.

Reserve the test set first. On the `N` remaining development rows, K-fold cross-validation partitions row indices into `K` disjoint, nonempty validation folds `V₁,…,V_K`, with `k` indexing individual folds. For fold `k`, fit the entire pipeline on the complement `Tₖ` and score its predictions on `Vₖ`. The process produces one out-of-fold prediction per development row for each candidate.

<figure>
  <img src="/images/ai/cross-validation/k-fold-en.svg" alt="Three folds rotate through validation. Round 2 learns scaling and fits the model on folds 1 and 3, then scores fold 2." width="480" height="260">
  <figcaption>Figure 1. Round 2 uses folds 1 and 3 to learn the transformation and fit the model. It applies the saved transformation before scoring fold 2.</figcaption>
</figure>

For squared error, the input matrix `X` has shape `N × p`, where `p` counts features, and the target vector `y` has `N` entries. Index `i` identifies a row with feature vector `xᵢ` of length `p` and scalar target `yᵢ`. The predictor `f̂ₖ,λ` returns a scalar and includes the transformation learned on `Tₖ`. The loss `ℓ` is the squared difference between prediction and target. Write `rₖ(λ)` for the mean validation loss in fold `k` and `|Vₖ|` for that fold's row count.

~~~math
\begin{aligned}
r_k(\lambda)
  &= \frac{1}{|V_k|}\sum_{i\in V_k}
      \ell\bigl(y_i,\hat f_{k,\lambda}(x_i)\bigr),\\
\hat R_{\mathrm{CV}}(\lambda)
  &= \sum_{k=1}^{K}\frac{|V_k|}{N}\,r_k(\lambda).
\end{aligned}
~~~

Multiplying a fold mean by its size recovers the sum of losses in that fold. Summing and dividing by `N` gives the mean loss per row, even when fold sizes differ. With fold sizes 3, 3, and 4 and fold losses 1, 2, and 3, the pooled score is `(3·1 + 3·2 + 4·3)/10 = 2.1`. The unweighted fold mean is `2.0`. Use row weighting when rows carry equal weight in the target evaluation. If each customer should count equally regardless of their record count, aggregate at the customer level.

Let `Λ` be the finite, nonempty set of evaluated settings. Use the same partitions across candidates so they face the same examples. The search picks the lowest estimated risk, with a tie rule fixed in advance.

~~~math
\hat\lambda=\arg\min_{\lambda\in\Lambda}\hat R_{\mathrm{CV}}(\lambda).
~~~

For squared error the units are squared minutes, and lower values are preferable. If two penalties give CV scores of 2.1 and 1.9 squared minutes, the second wins. Each score estimates performance for a procedure trained on fold-sized samples. The final fit uses more rows, so its risk can differ.

Fitting a scaler on all `N` rows would let validation values influence every training transformation. Feature selection using all targets can leak even more directly. Learn means, imputation values, selected columns, or any other fitted preprocessing from `Tₖ`, and apply that fitted state to both `Tₖ` and `Vₖ`. A fixed transformation such as raising an input to the eighth power can be calculated beforehand because each result depends solely on its own row.

## Match the split to the prediction task

Shuffled K-fold suits rows sampled independently from the population of future predictions. **Stratified K-fold** keeps class proportions approximately constant across folds in classification. With 10 positive rows and five folds, each validation fold can contain two positives. With three positives, five validation folds cannot each contain one. Reduce `K` or revise the evaluation plan if the metric needs positives in every fold. Stratification addresses class counts and leaves dependencies between rows intact.

**Grouped splitting** keeps all rows from one group together. For predictions on unseen repositories, hold back whole repositories. A random row split can put nearly identical builds from the same repository on both sides and give an optimistic score for unseen repositories. **Time-series splitting** trains on earlier data and scores on later data. For tomorrow's builds in existing repositories, use a forward split and match the forecast horizon. Leave a time gap if a training label would only become available after validation begins.

With `K = N`, **leave-one-out cross-validation** (LOOCV) trains on `N − 1` rows per fit. If prediction improves with more training data, this can reduce the bias caused by training on fewer rows. Each validation score comes from a single row, and the almost identical training sets can yield correlated errors. Variability of the average depends on those covariances, so LOOCV has no general variance advantage. It also requires `N` fits per candidate in a direct implementation. Five or ten folds can save substantial compute when training is costly. Check how scores change across plausible partitions, and avoid treating fold scores as independent observations for a confidence interval.

## Spend the search budget

**Grid search** evaluates every combination of predefined levels. It is easy to inspect and works well for a few settings with meaningful levels. The cost multiplies across axes. Four values on each of five axes require `4⁵ = 1,024` candidates before multiplying by the folds. **Random search** draws configurations from specified distributions. If only one axis strongly affects loss, a four-by-four grid spends 16 evaluations on four values of that coordinate. Sixteen independent continuous draws can try 16 distinct values of that coordinate. The advantage depends on which dimensions affect loss and how much sampling probability goes to useful values. [Bergstra and Bengio, 2012](https://jmlr.org/papers/v13/bergstra12a.html)

<figure>
  <img src="/images/ai/cross-validation/search-coverage-en.svg" alt="Two panels show 16 candidates each. A four-by-four grid misses the shaded interval on the sensitive coordinate and an illustrative random draw places points inside it." width="480" height="280">
  <figcaption>Figure 2. In this schematic, loss is low in the shaded interval regardless of the vertical coordinate. The panels show equal budgets and one possible random draw.</figcaption>
</figure>

Let `α` be the probability mass of the useful region under the sampling distribution. Under uniform sampling, it is the region's fraction of the search volume in the sampled coordinates. Each draw misses with probability `1 − α`. For `n` independent draws, the probability that all miss is the product of `n` such probabilities. Taking the complement gives the chance of sampling at least one useful configuration.

~~~math
P(\text{at least one hit})=1-(1-\alpha)^n,
\qquad 0\le\alpha\le1,\quad n\ge1.
~~~

For `α = 0.1` and `n = 20`, the chance is about `0.878`. If `α = 0`, adding trials cannot help. The calculation concerns where candidates land. Validation noise can still prevent the search from recognizing a useful candidate.

A penalty can plausibly vary by orders of magnitude. Drawing `u` uniformly from `[−6, 0]` and setting `λ = 10ᵘ` gives each decade equal probability, so `[0.001, 0.01]` receives one sixth of the draws on average. Zero requires a separate candidate. With a cheap fit and one parameter to tune, a coarse log grid followed by a denser grid near the lowest scores may suffice. A coarse pass can miss a narrow minimum. Keep some budget for broader coverage and treat each refinement as a tuning decision.

**Bayesian optimization** fits a probabilistic approximation to observed candidate scores. A rule for choosing the next candidate weighs predicted improvement and uncertainty. This can save evaluations when each fit is expensive and nearby settings have related scores. With cheap fits or many workers ready at once, independent trials can be simpler to schedule. **Successive halving** starts many candidates with a small resource budget, keeps the better scorers at each stage, then gives those candidates more iterations or training data. This is a multi-fidelity method because it compares fits at several resource levels. It saves work when early rankings predict later ones. If good candidates learn slowly, early elimination can remove them. Check early rankings against a few full-budget fits before trusting the cutoff. [Snoek et al., 2012](https://papers.neurips.cc/paper_files/paper/2012/hash/05311655a15b75fab86956663e1819cd-Abstract.html) · [Jamieson and Talwalkar, 2016](https://proceedings.mlr.press/v51/jamieson16.html)

## Separate tuning from evaluation

A candidate's validation score contains sampling noise. Taking the minimum across many candidates favors settings whose scores benefited from this noise. Repeatedly redesigning a model after inspecting the same validation results can produce the same optimism. More search can improve the fitted model while making the winning inner score less reliable as a performance claim.

**Nested cross-validation** assigns different data to the two decisions. Within each outer training partition, run inner CV from scratch, including any adaptive search and preprocessing. Refit the selected pipeline on that whole outer training partition and then score its untouched outer validation rows. Pool the outer losses to estimate the performance of the tuning procedure at the outer training size. Individual outer rounds may select different settings. If you compare several procedures using outer results and then select a winner, its winning outer score is also subject to selection bias. A reserved test set can evaluate the final choice. [Varma and Simon, 2006](https://pmc.ncbi.nlm.nih.gov/articles/PMC1397873/)

<figure>
  <img src="/images/ai/cross-validation/nested-cv-en.svg" alt="Each outer split sends only outer training rows to inner search and refitting. Outer validation joins the flow only at scoring. The final test is reserved separately." width="480" height="286">
  <figcaption>Figure 3. The inner search selects a setting inside each outer training partition. The outer validation data enters only at scoring, and the reserved test stays outside both loops.</figcaption>
</figure>

After the search protocol is chosen, rerun it on all development data, including rows previously used for validation. Refit preprocessing and model parameters on that entire set at the chosen setting. Score the reserved test once. If that result triggers more changes, collect fresh test data before making another final performance claim.

## Worked example of build-duration prediction

This synthetic experiment asks which of two seven-candidate searches yields a lower estimated prediction loss. The baseline is a grid at decade intervals, and the comparison samples seven strengths uniformly on the log scale. The simulator draws 120 independent workloads `x` uniformly from `[−1, 1]`, then adds independent Gaussian noise with mean zero and standard deviation one minute to `10 + 8x + 3x²`. The model sees eight columns, from `x` to `x⁸`. It fits on 96 development rows and reserves 24 test rows. Both searches use the same four outer splits and, within each outer round, the same three inner splits. The randomly generated candidate list is fixed before cross-validation and reused throughout.

Within each fit, let `Z` be the standardized training matrix of shape `m × p`, where `m` is the number of training rows and `p = 8`. The slope vector `β` has `p` entries. The intercept is the training target mean because the columns are centered. Subtract that mean to obtain `y_c` of length `m`. The training MSE is the empirical risk under squared loss. Ridge minimizes that risk plus `λ` times the squared length of `β`. Multiplying by `m` preserves the minimizer. Appending `√(mλ) Iₚ` to `Z` adds exactly the penalty term below, with `Iₚ` the `p × p` identity and `0ₚ` a vector of `p` zeros.

~~~math
\left\|
\begin{bmatrix}Z\\ \sqrt{m\lambda}\,I_p\end{bmatrix}\beta-
\begin{bmatrix}y_c\\ 0_p\end{bmatrix}
\right\|_2^2
=\|Z\beta-y_c\|_2^2+m\lambda\|\beta\|_2^2.
~~~

The augmented system has `m + p` rows. For one feature, `m = 2` and `λ = 0.5` append a single row with value `1`, adding `β²` to the sum of squares. A constant feature in a training fold uses scale one, avoiding division by zero. All candidates here are positive, so the slope solution is unique even if feature columns are linearly dependent. Run the script with Python and NumPy. It needs no data files.

~~~python
import numpy as np


def folds(n, k, seed):
    indices = np.random.default_rng(seed).permutation(n)
    blocks = np.array_split(indices, k)
    for i, valid in enumerate(blocks):
        train = np.concatenate(blocks[:i] + blocks[i + 1:])
        yield train, valid


def squared_errors(x_train, y_train, x_valid, y_valid, strength):
    # Learn the transformation from the training rows.
    mean = x_train.mean(axis=0)
    scale = x_train.std(axis=0)
    scale = np.where(scale == 0, 1.0, scale)
    z_train = (x_train - mean) / scale
    z_valid = (x_valid - mean) / scale

    # Center the target so the intercept stays outside the penalty.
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

Verified output for the fixed seeds.

~~~text
grid outer MSE: 1.1962
random outer MSE: 1.2438
selected: grid, lambda=0.001
test MSE: 1.1295
~~~

Each outer training partition contains 72 rows, and each inner fit uses 48 of them. In the first outer round the code evaluates 21 inner fits per search, refits once per search on 72 rows, and scores the 24 outer validation rows. Across four outer rounds that is 88 fits per search. The final grid search uses 21 fits on partitions of the 96 development rows and one refit on all 96. The test MSE comes from the 24 test predictions of that refit. The grid won this fixed run. A single simulated sample and a single random candidate list give no general ranking of the two strategies.

## Use the score in an engineering decision

When candidate fits are expensive, count fits and budget for refits before expanding the search. Record split indices, candidate distributions, seeds, metrics, and the stopping rule. If two candidates differ by less than the changes you see across plausible partitions, check whether their prediction latency or memory footprint gives a clearer basis for the choice. For a build-duration predictor, inspect errors by repository and workload size. Average squared error can hide consistent underprediction on the longest builds.

In a high-stakes application, define acceptance thresholds and error costs before evaluating. Validate on data from the intended population and operating period, check errors in consequential subgroups, and provide a process for human review when a prediction falls outside the validated conditions. Performance on a split of historical data alone cannot verify performance after a change in how inputs are collected.

## Learning checks

- A split should reproduce the independence, grouping, and timing of the intended prediction.
- Fit data-dependent transformations inside each training partition.
- Search budget, sampling distribution, and validation noise all affect the selected setting.
- Use inner folds to tune, outer folds to assess the tuning procedure, and the reserved test to assess the final refit.

### Exercises

1. Three validation folds contain 8, 8, and 4 rows, with MSE values 2, 3, and 5. Compute the pooled row-weighted CV score and the simple mean of the three fold scores.
2. A team wants to predict duration for unseen repositories. It standardizes all rows, selects features using all labels, and randomly splits individual builds. Identify three changes needed to align the experiment with its goal.
3. A useful region has mass 0.05 under the chosen search distribution. How many independent draws are needed for at least a 90% chance of one hit? Explain why the selected model can still fall outside that region.

### Answer guidance

1. Sum the fold errors as `8·2 + 8·3 + 4·5 = 60` and divide by 20 to obtain `3.0`. The simple mean is `10/3`, about `3.33`.
2. Split by repository, including the inner and outer folds if using nested CV. Fit scaling using training rows only in each fit. Recompute feature selection using training labels only in each fit. Reserve entire repositories for the final test if one is available.
3. The miss probability must satisfy `0.95ⁿ ≤ 0.10`. Divide the logarithms to get `n ≥ log(0.10)/log(0.95) ≈ 44.89`, so 45 draws suffice. A candidate in the region can still lose on a noisy validation score.

### References consulted

- James Bergstra and Yoshua Bengio (2012). [Random Search for Hyper-Parameter Optimization](https://jmlr.org/papers/v13/bergstra12a.html). *Journal of Machine Learning Research*, 13, 281–305.
- Sudhir Varma and Richard Simon (2006). [Bias in error estimation when using cross-validation for model selection](https://pmc.ncbi.nlm.nih.gov/articles/PMC1397873/). *BMC Bioinformatics*, 7, 91.
- Jasper Snoek, Hugo Larochelle, and Ryan P. Adams (2012). [Practical Bayesian Optimization of Machine Learning Algorithms](https://papers.neurips.cc/paper_files/paper/2012/hash/05311655a15b75fab86956663e1819cd-Abstract.html). *Advances in Neural Information Processing Systems*, 25.
- Kevin Jamieson and Ameet Talwalkar (2016). [Non-stochastic Best Arm Identification and Hyperparameter Optimization](https://proceedings.mlr.press/v51/jamieson16.html). *Proceedings of the 19th International Conference on Artificial Intelligence and Statistics*, 51, 240–248.

Section 11.6, *Implementing a Complete Learning Pipeline from Scratch*, puts splitting, fitting, and evaluation behind one reproducible interface.
