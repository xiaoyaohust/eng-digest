---
title: "Generalization, Overfitting, and Underfitting"
description: "Fit three models to the same synthetic build data, compare their training and validation errors, and learn what a small or large gap can tell you."
date: 2026-12-13T02:08:15Z
topic: "A Unified Framework for Machine Learning"
order: 21
lang: en
socialTitle: "Generalization and Overfitting"
socialDescription: "Three fits to the same builds show why low training error can give a misleading picture of future predictions."
socialCover:
  src: /images/ai/generalization/training-validation-error-en.webp
  fit: contain
tags: [artificial-intelligence, machine-learning, generalization, overfitting]
featured: true
draft: false
---

A CI service wants to estimate how long a build will take when it is submitted. The team fits a predictor from nine historical builds. One model passes through every recorded duration. Another leaves small errors on those builds, yet is more accurate on new jobs drawn from the same conditions. The difference shows up between the recorded inputs, where the first model follows fluctuations that need not repeat.

[Hypothesis Spaces, Loss Functions, and Empirical Risk](/ai/hypothesis-spaces-loss-functions-and-empirical-risk/) compared alert rules using their average training cost. This section keeps the build example and changes the output to a duration in minutes. You need averages, squared errors, and basic matrix multiplication. By the end, you should be able to do three things.

- Distinguish a model's population risk from its error on a finite training or validation sample.
- Explain why adding flexibility can lower training error while making new predictions worse.
- Use a controlled comparison to decide whether a poor fit calls for more flexibility, less flexibility, or a check of the evaluation setup.

## Define the jobs the model must generalize to

**Generalization** describes how well a fitted predictor performs on new examples from a specified target population. Let `D` be the joint distribution of the information available at submission and the eventual build duration. `X` is the scalar input, `Y` is the scalar duration, and `ĥ` is the predictor fitted on a particular training sample. Under squared loss, the model's **population risk** is

```math
R_D(\widehat h)=\mathbb E_{(X,Y)\sim D}\big[(Y-\widehat h(X))^2\big].
```

The expectation averages over future input and duration pairs, with each situation weighted by its frequency in `D`. Here its units are minutes squared. A model that will serve next month's builds needs evidence from conditions resembling next month. If builds are correlated within repositories, a random row split can let versions of the same job appear on both sides. A time split addresses prediction on a later period, and a split by repository addresses transfer to unseen repositories. The intended use determines which split is informative.

On a sample `A` of `n_A>0` rows, the estimate is the **mean squared error**, or MSE.

```math
\widehat R_A(\widehat h)=\frac{1}{n_A}\sum_{i=1}^{n_A}
\big(y_i-\widehat h(x_i)\big)^2,\qquad
\widehat G=\widehat R_V(\widehat h)-\widehat R_S(\widehat h).
```

Here `S` is the training sample, `V` is a separate validation sample, and `Ĝ` is their observed error gap for the same fitted model. Labels and predictions on sample `A` are each vectors of length `n_A`. Subtract element by element to get residuals, square them, then average. A residual of two minutes contributes four minutes squared, so occasional large misses can dominate the result. The population risk is an expectation. Training and validation errors are each one realized average.

If `V` represents `D` and is independent of the fitting data, its MSE estimates the risk of a fixed candidate. Choosing the candidate with the lowest validation MSE uses `V` for selection. An untouched test set then provides a separate estimate for the selected model. An observed gap can even be negative when validation happens to contain easier examples. Read the two error levels and the split together. [An Introduction to Statistical Learning, Chapter 2](https://www.statlearning.com/s/ISLRSeventhPrinting.pdf#page=42), [scikit-learn's evaluation guide](https://scikit-learn.org/stable/modules/cross_validation.html)

## Separate predictable structure from noise

Consider a **synthetic** workload in which normalized load `x` lies between `-1` and `1`. A value of zero represents the middle of that range. The average duration bends upward as load increases. Independent job variation adds a random error `ε` with conditional mean zero and standard deviation `0.4` minutes. The simulated mean function `m` and response are

```math
m(x)=10+8x+3x^2,\qquad Y=m(X)+\varepsilon.
```

At `x = 0` the average duration is ten minutes, with some variation across repeated builds. If the fitted model is held fixed, substitute `Y = m(x) + ε` into its squared error at that input.

```math
\begin{aligned}
\mathbb E[(Y-\widehat h(x))^2\mid X=x]
&=(m(x)-\widehat h(x))^2
 +2(m(x)-\widehat h(x))\mathbb E[\varepsilon\mid X=x]
 +\mathbb E[\varepsilon^2\mid X=x]\\
&=(m(x)-\widehat h(x))^2+0.16 .
\end{aligned}
```

All terms are scalar, and the additive `0.16` is the noise variance in minutes squared. The middle term vanishes by the zero-mean assumption. At `x = 0`, a fixed prediction of 11 minutes has expected squared error `(10 − 11)² + 0.16 = 1.16`. Predicting ten minutes removes the mean error and still leaves `0.16` from job-to-job variation. In a deployed build service, the mean and noise variance are unknown, and another input available at submission could explain some of what currently appears as noise.

## Change only the flexibility of the model

Fit a straight line as the baseline, a quadratic as the middle candidate, and a degree-eight polynomial as the most flexible candidate. All three use the same feature, training rows, and squared loss. A polynomial of degree at most `d` has the form

```math
h_d(x;\boldsymbol\beta)=\sum_{j=0}^{d}\beta_jx^j,\qquad
\Phi_{ij}=x_i^j,\quad j=0,\ldots,d.
```

The coefficient vector `β` has length `d + 1`. The design matrix `Φ` has shape `n × (d + 1)` for `n` inputs, with each row starting at the constant term `x⁰ = 1`. Multiplying `Φ` by `β` gives one predicted duration per row. Least squares minimizes the sum of squared residuals. Dividing by the fixed training size leaves the same minimizer.

A higher-degree model can reproduce every lower-degree model by setting its additional coefficients to zero. Under exact minimization on the same rows, its minimum training MSE can therefore stay flat or decrease. The validation rows were absent from that minimization, so the same argument gives no ordering of their scores. At degree eight there are nine coefficients for nine distinct inputs. The training system has a unique interpolating solution in exact arithmetic. Between observations, the fit can swing away from the population mean because matching those nine noisy durations determines all nine coefficients.

<figure>
  <div class="figure-scroll" role="region" aria-label="Polynomial fit comparison plot" tabindex="0" style="overflow-x: auto;">
    <a href="/images/ai/generalization/polynomial-fits-en.webp" title="Open full-size figure"><img src="/images/ai/generalization/polynomial-fits-en.webp" width="1760" height="864" style="min-width: 640px;" alt="Three fitted curves on identical axes. The line misses curvature, the degree-two fit follows the population mean closely, and the degree-eight fit swings between training observations." loading="lazy" decoding="async" /></a>
  </div>
  <figcaption>Figure 1. The straight line misses the curvature in the simulated mean. The quadratic follows it closely. The degree-eight polynomial passes through the observed labels and deviates between them. The dashed curve is known because this dataset was simulated.</figcaption>
</figure>

## Run the comparison on new builds

The program uses Python and NumPy. Training load is a grid of nine distinct values. Validation and test loads are separate draws from a uniform distribution over the same interval, with independent noise from the same response model. Using that interval keeps this a study of predictions between observed loads. Every candidate sees the same training and validation labels. The feature powers are built from the raw input; there is no fitted preprocessing step. [NumPy documentation for polynomial feature columns](https://numpy.org/doc/stable/reference/generated/numpy.vander.html), [NumPy documentation for least squares](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)

The code scores the fixed candidate models on validation, picks the lowest validation MSE, and then evaluates that fitted model once on the separate test sample. The degree-eight training matrix is `9 × 9`, its coefficient vector has nine elements, and the corresponding validation matrix is `120 × 9`. In the MSE calculation the coefficient vector is broadcast across rows. Summing each row computes the same prediction as the matrix-vector product.

```python
import numpy as np


def mean_duration(x):
    return 10.0 + 8.0 * x + 3.0 * x**2


def design(x, degree):
    return np.vander(x, N=degree + 1, increasing=True)


def mse(matrix, coefficients, labels):
    predictions = np.sum(matrix * coefficients, axis=1)
    return np.mean((predictions - labels)**2)


def run():
    rng = np.random.default_rng(18)
    x_train = np.linspace(-1.0, 1.0, 9)
    y_train = mean_duration(x_train) + rng.normal(0.0, 0.4, x_train.size)
    x_val = rng.uniform(-1.0, 1.0, 120)
    y_val = mean_duration(x_val) + rng.normal(0.0, 0.4, x_val.size)

    # Fix the candidates and use the same two samples for every comparison.
    degrees = (1, 2, 8)
    coefficients, validation = {}, {}
    print("degree  train_MSE  validation_MSE")
    for degree in degrees:
        train_matrix = design(x_train, degree)
        beta, _, rank, _ = np.linalg.lstsq(train_matrix, y_train, rcond=None)
        assert rank == degree + 1
        coefficients[degree] = beta
        train_error = mse(train_matrix, beta, y_train)
        validation[degree] = mse(design(x_val, degree), beta, y_val)
        print(f"{degree:>6}  {train_error:>9.3f}  {validation[degree]:>14.3f}")

    # The independent test sample scores only the chosen fitted model.
    chosen = min(degrees, key=validation.get)
    x_test = rng.uniform(-1.0, 1.0, 400)
    y_test = mean_duration(x_test) + rng.normal(0.0, 0.4, x_test.size)
    test_error = mse(design(x_test, chosen), coefficients[chosen], y_test)
    print(f"selected_degree={chosen}, test_MSE={test_error:.3f}")


if __name__ == "__main__":
    run()
```

Running the example produced the following output. The displayed zero is rounded; the interpolating fit has residuals at numerical precision.

```text
degree  train_MSE  validation_MSE
     1      1.275           1.293
     2      0.130           0.244
     8      0.000           1.553
selected_degree=2, test_MSE=0.215
```

<figure>
  <a href="/images/ai/generalization/training-validation-error-en.webp" title="Open full-size figure"><img src="/images/ai/generalization/training-validation-error-en.webp" width="1600" height="848" alt="Training and validation MSE by degree. Degree two has the lowest validation error at 0.244. Degree eight has near-zero training error and validation error of 1.553." loading="lazy" decoding="async" /></a>
  <figcaption>Figure 2. The quadratic has the lowest validation MSE in this run. The test MSE of 0.215 was computed for that choice after selection.</figcaption>
</figure>

The straight line **underfits**. Its shape cannot represent the known curvature, and both reported errors are higher than the quadratic's. Degree eight **overfits** on this sample. It lowers training error by matching noise in the observed builds, and its predictions are worse on validation. Its observed generalization gap is about `1.553` minutes squared. The quadratic still estimates its coefficients from nine noisy numbers, so it can differ from the population mean. Changing the noise draw, input coverage, or target population could change the ranking.

## Diagnose the gap before changing the model

High training and validation errors can mean a restrictive hypothesis space, poorly measured targets, missing inputs, or incomplete optimization. Compare with a simple baseline under the same split and look at residuals by load. If the simple model makes systematic errors across load ranges, try features or a function family that can express the missing shape. If two builds with identical inputs regularly have different durations, inspect information omitted at submission, such as queue depth or cache state, before adding polynomial terms.

Very low training error paired with much higher validation error is evidence to investigate. Check that the split matches serving, the labels were measured the same way, and related jobs have stayed together where required. If the pattern persists on several representative splits, compare simpler models, add a penalty that discourages unnecessarily large coefficients, or collect more training cases where the fit varies most. In this example, more observations near the edges could test whether the large wiggles replicate. Better coverage helps within the evaluated range. At loads beyond that range the model is extrapolating, so those cases need their own evidence.

Use validation to compare these changes. Keep the test sample reserved until the procedure and the candidate have been chosen. Record the split, the candidate degrees, and the selection rule, so a later run can distinguish a model change from a change in the experiment.

## Takeaways

- Population risk refers to a target workload. Training, validation, and test MSE answer different questions about it.
- For nested model families fitted to the same sample by exact minimization, adding flexibility cannot raise the minimum training error. New-data error can rise.
- A useful diagnosis compares the absolute error levels, the gap, and the behavior of residuals. A tiny gap can accompany a poor model.
- Hold the evaluation setup fixed while comparing candidates, and reserve a separate test for the selected procedure.

## Exercises

1. Training residuals are `1,-1,0` minutes and validation residuals are `2,-2,1` minutes. Compute both MSEs and the observed gap. Explain how much this result alone tells you about overfitting.
2. A colleague fits degree two and degree three to the same data with the same unregularized squared loss. Their degree-three training MSE comes out higher. Give two concrete checks before drawing a conclusion about generalization.
3. A queue estimator underpredicts long builds in a release week, even though a random row split looked good. Propose a validation split and one residual comparison that would help decide whether to change the model.

## Answer guidance

1. Training MSE is `2/3`, validation MSE is `3`, and the gap is `7/3` minutes squared. With three rows on each side, sampling variation and differences in conditions are plausible. Check the split and repeat on suitable held-out data.
2. Confirm both scores use the identical rows, labels, and loss. Then check that the degree-three fit contains the degree-two terms and actually minimized the objective to numerical tolerance. A zero coefficient on `x^3` recovers the fitted quadratic.
3. Train on earlier builds and validate on later release windows, keeping correlated retries within the same split. Compare signed residuals at comparable queue loads during ordinary and release periods. A release-specific pattern warrants checking input changes or omitted workload features before granting the model more flexibility.

## References

- Training and test error as model flexibility changes. [James, Witten, Hastie, and Tibshirani, *An Introduction to Statistical Learning*, Chapter 2](https://www.statlearning.com/s/ISLRSeventhPrinting.pdf#page=42)
- The roles of validation and final testing, with grouped and time-based splits. [scikit-learn, *Cross-validation: evaluating estimator performance*](https://scikit-learn.org/stable/modules/cross_validation.html)
- The two numerical operations in the worked example. [NumPy polynomial feature construction](https://numpy.org/doc/stable/reference/generated/numpy.vander.html), [NumPy least squares](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)
