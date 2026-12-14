---
title: "Bias, Variance, and Model Complexity"
description: "Derive the three components of squared test error and use repeated fits to see why a more flexible model can make less accurate predictions."
date: 2026-12-14T02:10:26Z
topic: "A Unified Framework for Machine Learning"
order: 22
lang: en
socialTitle: "Bias, Variance, and Model Complexity"
socialDescription: "Repeat the same build experiment to separate systematic error, fit variability, and noise."
socialCover:
  src: /images/ai/bias-variance-complexity/repeated-fits-en.webp
  fit: contain
tags: [artificial-intelligence, machine-learning, bias-variance, generalization]
draft: false
---

A team trains a build duration predictor each week. At the same workload, a straight line keeps predicting a duration that is too high. A flexible curve comes closer on average, yet its prediction moves by minutes from one retraining to the next. The two models fail in different ways. Collecting more builds could stabilize the flexible fit. The straight line can keep missing the same bend even with precise measurements.

[Generalization, Overfitting, and Underfitting](/ai/generalization-overfitting-and-underfitting/) compared training and validation errors from a single fit of each model. This section repeats the training experiment to show how systematic error and variation between fits contribute to test error. You need the mean, variance, and squared error of a scalar quantity. After reading, you should be able to do three things.

- Derive the bias and variance decomposition for squared prediction error at a fixed input.
- Use repeated fits to measure systematic error and fit variability in a simulation.
- Choose what to change when a more flexible model improves training error and worsens validation error.

## The error of a prediction across repeated fits

Hold the target workload at a particular value `x`. Imagine fitting the same learning procedure to many independent training samples collected under the same conditions. Let `S` denote one training sample and `ĥ_S(x)` the prediction from that sample. Even though the test input stays fixed, the prediction is random because the fitted coefficients depend on `S`. The experiment below holds the training input locations fixed too, so the only source of variation in the fits is the training labels.

Let `m(x) = E[Y | X = x]` be the mean duration of a fresh build at load `x`, and let `μ(x)` be the average model prediction across training samples. Bias measures how far that average sits from the mean duration. Its sign tells you whether the procedure predicts too high or too low on average. Variance measures how far individual predictions spread around the average prediction. These are properties of the fitting procedure at an input, so one inaccurate prediction gives limited information about either one.

```math
\begin{aligned}
\mu(x) &= \mathbb E_S[\widehat h_S(x)],\\
b(x) &= \mu(x)-m(x),\\
v(x) &= \mathbb E_S[(\widehat h_S(x)-\mu(x))^2].
\end{aligned}
```

The input, duration, prediction, and each quantity in the equations are scalars. Both means and the signed bias have units of minutes. The variance and squared bias have units of minutes squared. Squaring the bias gives the same error penalty to an equally large overestimate or underestimate.

## Derive the three terms

Write a fresh response at `x` as `Y = m(x) + ε`. The conditional mean of `ε` is zero, and its conditional variance is `σ²(x)`. Assume finite second moments and draw each fresh test build independently of the training sample. We evaluate it at a specified load `x`. The noise may have a different variance at different loads. A normal distribution is unnecessary for the decomposition.

Subtract the prediction from the response and add and subtract the average prediction. Write `δ = ĥ_S(x) − μ(x)` for the centered prediction, and use `b = b(x)` for the signed bias. In the following expectations, the load is held at `x` and the average is over both the training sample and the fresh response.

```math
\begin{aligned}
Y-\widehat h_S(x) &= \varepsilon-b-\delta,\\
\mathbb E[(Y-\widehat h_S(x))^2]
&= \mathbb E[\varepsilon^2]+b^2+\mathbb E[\delta^2]\\
&\quad -2b\mathbb E[\varepsilon]-2\mathbb E[\varepsilon\delta]
       +2b\mathbb E[\delta].
\end{aligned}
```

The first and last cross terms vanish because the noise and centered prediction each have mean zero. The middle term vanishes because the fresh noise is independent of the fit at this input. In particular, conditioning on the training sample still gives zero mean for the fresh noise. This leaves the pointwise mean squared error, or MSE.

```math
\mathbb E[(Y-\widehat h_S(x))^2\mid X=x]
= \sigma^2(x) + b(x)^2 + v(x).
```

A predictor that always returns `m(x)` has zero bias and variance at `x`. Its expected error is still `σ²(x)`, the part unexplained by the supplied inputs. If the team adds machine type as an input and it explains some of the build variation, the conditional noise for that larger input set can be lower on average. The noise term is relative to what the model gets to observe. This decomposition is for squared loss. It gives the test error at one input, and averaging over the target workload distribution gives the corresponding overall risk. [An Introduction to Statistical Learning, section 2.2.2](https://www.karlin.mff.cuni.cz/~pesta/NMFM334/StatLearning/Book2nd/ISLRv2_website.pdf#page=47)

For example, suppose the mean at `x = 0` is ten minutes and the fresh noise variance is `0.16`. A procedure returns 9.5 and 10.5 minutes with equal probability. Its average prediction is ten minutes, so the squared bias is zero. Its variance is the average of two squared deviations of `0.25`, giving a test MSE of `0.41`. If the procedure instead always returns 10.5, the variance falls to zero and squared bias rises to `0.25`. The expected test MSE alone cannot tell these cases apart.

## Three models, 2,000 training samples

Use the same **synthetic** build model as in the previous section. The workload is scaled to `[−1, 1]`, the mean is `m(x) = 10 + 8x + 3x²` minutes, and training and test responses have independent noise with standard deviation `0.4` minutes. Every training sample has the same nine evenly spaced workloads and a fresh set of noisy duration labels. The straight line is the baseline, and the other candidates are polynomials of degree two and eight. Compare all three using the same training samples and an equally weighted grid of 401 evaluation loads. The known mean on that grid serves only to score the fits.

A degree-`d` polynomial has `d + 1` coefficients, including the intercept. The training matrix has shape `9 × (d + 1)` and the label matrix has shape `9 × 2,000`. Each label column describes one training sample. The least-squares solver fits each column separately and returns a `(d + 1) × 2,000` coefficient matrix. Multiplying the evaluation matrix by those coefficients gives `401 × 2,000` predictions. Each row now contains repeated predictions at one load. Computing the variance down the load axis would instead mix variation in the workloads with variation between fits. [NumPy least-squares documentation](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)

<figure>
  <div class="figure-scroll" role="region" aria-label="Comparison of errors across repeated polynomial fits" tabindex="0" style="overflow-x: auto;">
    <a href="/images/ai/bias-variance-complexity/repeated-fits-en.webp" title="Open full-size figure"><img src="/images/ai/bias-variance-complexity/repeated-fits-en.webp" width="1792" height="844" style="min-width: 640px;" alt="Three panels show prediction error relative to the true mean across normalized loads. The line has a curved average error, the quadratic stays near zero, and degree eight varies more between training loads." loading="lazy" decoding="async" /></a>
  </div>
  <figcaption>Figure 1. Thin traces show the first 20 fits, and the solid line averages all 2,000. The dashed line marks zero error relative to the true mean. Vertical separation between the solid and dashed lines shows signed bias. The spread of thin traces at each load shows fit variability.</figcaption>
</figure>

The example uses Python and NumPy with a fixed random seed and no external data. Variance divides by the number of fits so the finite collection satisfies the same algebra as the decomposition. The `einsum` expression sums over the shared coefficient index to compute the matrix product. The program checks the identity at every load, then adds the known fresh noise variance analytically. Using the known mean eliminates the need for a second noisy evaluation sample. A small estimated squared bias can remain even when the theoretical bias is zero, because the average of 2,000 fits is itself an estimate.

```python
import numpy as np


def mean_duration(x):
    return 10.0 + 8.0 * x + 3.0 * x**2


rng = np.random.default_rng(42)
n_train, n_runs, n_grid = 9, 2_000, 401
sigma = 0.4
x_train = np.linspace(-1.0, 1.0, n_train)
x_grid = np.linspace(-1.0, 1.0, n_grid)
truth = mean_duration(x_grid)

# Each column is an independent training sample on the same loads.
y_train = mean_duration(x_train)[:, None] + rng.normal(
    0.0, sigma, size=(n_train, n_runs)
)

print("degree   bias^2   variance   noise   expected_test_MSE")
for degree in (1, 2, 8):
    train = np.vander(x_train, N=degree + 1, increasing=True)
    grid = np.vander(x_grid, N=degree + 1, increasing=True)
    beta, _, rank, _ = np.linalg.lstsq(train, y_train, rcond=None)
    assert rank == degree + 1
    predictions = np.einsum("ij,jr->ir", grid, beta)

    # Compute each quantity at a fixed load before averaging over loads.
    bias_sq = (predictions.mean(axis=1) - truth)**2
    variance = predictions.var(axis=1, ddof=0)
    mse_to_mean = ((predictions - truth[:, None])**2).mean(axis=1)
    np.testing.assert_allclose(bias_sq + variance, mse_to_mean)

    test_mse = (bias_sq + variance).mean() + sigma**2
    print(f"{degree:>6}  {bias_sq.mean():>7.3f}  {variance.mean():>9.3f}"
          f"  {sigma**2:>6.3f}  {test_mse:>18.3f}")
```

Running the simulation produced these estimates in minutes squared. Each column is averaged over the evaluation grid. Values are rounded.

```text
degree   bias^2   variance   noise   expected_test_MSE
     1    0.868      0.032   0.160               1.060
     2    0.000      0.045   0.160               0.205
     8    0.000      0.573   0.160               0.733
```

The straight line has the smallest variance and the largest expected test error. On this symmetric training grid, the quadratic term averages 1.25 minutes and contributes zero to the fitted slope in expectation. The average line is therefore `11.25 + 8x`. Its error at zero load is about 1.25 minutes, even though its individual fits cluster closely around that average. More stable estimates of the same straight line leave the curvature missing.

Both higher degrees can represent the true mean. With this fixed design with linearly independent columns and mean-zero label noise, least-squares coefficients for each degree average to the coefficients of the true curve, with zeros for the extra powers. Degree eight uses nine coefficients and interpolates the nine noisy training labels. Between the training loads, small changes in those labels can cause substantially larger changes in predictions. Here the quadratic achieves essentially the same bias with less variance at the specified sample size and noise level. The comparison depends on the chosen model families, training design, and evaluation weights.

## Choose the next experiment

In real build data, the mean duration function is unknown, so one training and validation split rarely identifies how much error comes from each term. A large gap can justify trying a simpler or regularized fit, where regularization penalizes large coefficients during training. It can also reflect a changed workload, such as a validation period where larger repositories run more often. An evaluation split should reproduce the intended use. A split by time serves prediction on future jobs, and a split by repository serves transfer to repositories absent during training. Fit any preprocessing on each training partition before applying it to its validation partition, and keep a final test set independent of model selection.

Change one factor at a time to see which intervention improves predictions. Keep the model fixed and add representative training builds to test whether more observations improve validation performance. Keep the data fixed and vary the polynomial degree or regularization strength to test sensitivity to flexibility. When both training and validation errors stay high, inspect residuals across the load range. A curved residual pattern can motivate one more feature or a more flexible function. Large unexplained scatter under the same conditions can motivate checking measurement quality or recording a missing input. The decomposition explains possible sources of error. The shape of the error curve still has to be measured for the data and fitting procedure in use.

## References

- Gareth James, Daniela Witten, Trevor Hastie, and Robert Tibshirani. *An Introduction to Statistical Learning with Applications in R*, second edition, section 2.2.2. [Book and resources](https://www.statlearning.com/)
- NumPy reference for the polynomial design matrix and fitting multiple response columns. [Vandermonde matrix](https://numpy.org/doc/stable/reference/generated/numpy.vander.html), [Linear least squares](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)

## Takeaways

- Bias is the signed gap between the average prediction and the conditional mean. Squared loss uses the square of that gap.
- Variance measures how much predictions change across training samples at a fixed input.
- Squared test error averages to squared bias plus fit variance plus fresh response noise under the stated assumptions.
- Extra flexibility can lower training error while increasing variance enough to make test predictions worse.

## Exercises

1. At one load, the true mean is ten minutes and the noise variance is `0.16`. Two equally probable fits predict 9 and 10 minutes. Find the signed bias, squared bias, variance, and expected test MSE.
2. Change `n_train` to 33 and leave the workload range, noise level, degrees, and evaluation grid fixed. Predict which term will change most for degree eight. Run the program and compare it with the nine-load result.
3. A model gets low training MSE and high validation MSE. The validation jobs are from a newer build system. Describe a comparison that could help distinguish sensitivity to training samples from a change in the response distribution.

## Answer guidance

1. The mean prediction is `9.5` and the bias is `−0.5`. Squared bias is `0.25`, variance is `0.25`, and expected test MSE is `0.66`.
2. The denser training grid gives more independent observations to estimate the same nine coefficients. Expect the degree-eight prediction variance to drop. The theoretical bias of that model remains zero and the fresh noise stays at `0.16`. The estimated terms will still vary with the simulated samples.
3. First repeat training and evaluation within the earlier system with independent splits. Compare two degrees on identical splits and check variation at fixed workloads. Then evaluate those same fits on comparable workloads from the new system. A gap specific to the new system warrants checking whether mean duration or noise changed at those loads.
