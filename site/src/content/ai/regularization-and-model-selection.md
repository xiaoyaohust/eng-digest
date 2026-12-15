---
title: "Regularization and Model Selection"
description: "Derive ridge regression, tune its penalty on held out builds, and use a test set to measure the selected model."
date: 2026-12-15T19:46:14Z
topic: "A Unified Framework for Machine Learning"
order: 23
lang: en
socialTitle: "Regularization and Model Selection"
socialDescription: "See how the same build duration model behaves at seven penalty strengths and choose one using validation data."
socialCover:
  src: /images/ai/regularization-model-selection/validation-curve-en.webp
  fit: contain
tags: [artificial-intelligence, machine-learning, ridge-regression, model-selection]
draft: false
---

A build duration model passes through all nine training points. Between those points, its curve bends enough to miss the duration of a new build. The team could switch to a lower degree polynomial. It can also keep its current features and change how it fits their coefficients. Ridge regression takes this second approach. It charges the model for large coefficients, so a slightly worse fit on previous builds can give a better estimate for the next one.

[Bias, Variance, and Model Complexity](/ai/bias-variance-and-model-complexity/) showed how changing the polynomial degree changes the predictions across repeated fits. Here the degree stays fixed while the strength of the penalty varies. You need mean squared error (MSE), a matrix-vector product, and the derivative of a square. After reading, you should be able to do three things.

- Derive the ridge regression equations and explain why the intercept is left alone.
- Select a penalty strength using validation error and evaluate the selected model on fresh data.
- Fit preprocessing within each training split, including during cross-validation.

## Add a cost for large coefficients

Suppose the input matrix has one row per build and one column per feature. Center each column by subtracting its training mean, then divide it by its training standard deviation if that deviation is positive. The resulting training matrix is `Z` with shape `n × p`, where `n` is the number of builds and `p` is the number of features. The target vector `y` has `n` entries, the slope vector `β` has `p`, and the intercept `a` is a scalar. The prediction vector is `a·1 + Zβ`, where `1` is a vector of `n` ones.

```math
J(a,\beta)=\frac{1}{n}\left\|y-a\mathbf{1}-Z\beta\right\|_2^2+\lambda\|\beta\|_2^2,
\qquad \lambda\ge0.
```

The first term is the average squared prediction error on the training data. The second is the sum of squared slopes multiplied by `λ`, the penalty strength. With `λ = 0` we recover ordinary least squares. Adding a parameter penalty to the fitting objective is one form of regularization. Ridge is the version with a squared slope penalty. For positive `λ`, a fit has to earn its large slopes by reducing the first term enough to cover the penalty. The intercept can still match the average build duration without paying a penalty. Increasing `λ` far enough brings the predictions toward that average.

Scaling matters because the penalty acts on the coefficient sizes. A raw duration feature expressed in seconds can have a coefficient one sixtieth the size it would have in minutes for the same predictions. Its contribution to a squared penalty would then be one thirty-six-hundredth as large. Standardizing each feature column makes each slope correspond to a one standard deviation change in that feature. It also means the scale factors must travel with the fitted model. [Stanford STATS 202, shrinkage methods](https://web.stanford.edu/class/stats202/notes/Model-selection/Shrinkage.html)

Polynomial features often move together. A large positive weight on one column and a large negative weight on another can cancel on the training rows. A slight change in the sample can shift the fitted weights and change what happens between the training points. Ridge discourages those large offsetting weights and can reduce sensitivity to sampling noise. This introduces bias when the shrunken fit moves away from the true relationship. The benefit depends on how much prediction variability it removes. The lasso uses an absolute value penalty `λΣⱼ|βⱼ|` and can set some slopes to exactly zero. This section uses the squared penalty, which we can fit with least squares. [Stanford STATS 202, ridge and lasso](https://web.stanford.edu/class/stats202/notes/Model-selection/Shrinkage.html)

## Derive the ridge equations

Each column of `Z` has mean zero, so the mean fitted value is `a`. Differentiating the objective with respect to `a` gives `2(a − ȳ)`, where `ȳ` is the training target mean. Setting this derivative to zero gives `â = ȳ`. Define the centered target `y_c = y − ȳ·1`. The remaining gradient and normal equations are

```math
\nabla_\beta J=\frac{2}{n}Z^\top(Z\beta-y_c)+2\lambda\beta,
\qquad
(Z^\top Z+n\lambda I_p)\hat\beta=Z^\top y_c.
```

Here `I_p` is the `p × p` identity matrix. Both sides of the equation for `β̂` have `p` entries. If two feature columns are identical, ordinary least squares can redistribute weight between them while leaving the predictions unchanged. With `λ > 0`, the quadratic coefficient along every nonzero direction `v` is `‖Zv‖₂²/n + λ‖v‖₂² > 0`. That makes the ridge solution unique even when the columns are linearly dependent.

Take a two row example with one standardized feature. Its values are `−1` and `1`, and the observed durations are `2` and `6` minutes. The intercept is `4` and the centered targets are `−2` and `2`. Then `ZᵀZ = 2` and `Zᵀy_c = 4`, so

```math
\hat\beta=\frac{4}{2+2\lambda}=\frac{2}{1+\lambda}.
```

With no penalty, the predicted durations are `2` and `6`. With `λ = 1`, the slope falls from `2` to `1`, so the predictions move toward the mean and become `3` and `5`. The training MSE rises from zero to one squared minute. The penalty prefers these smaller slopes at `λ = 1` because keeping the original slope would add four squared minutes to the objective.

## Fit and compare seven strengths

The build simulator uses a normalized workload `x` in the interval `[−1, 1]`. Its mean duration is `10 + 8x + 3x²` minutes, and each observation adds independent Gaussian noise with mean zero and standard deviation `0.4` minutes. We use nine equally spaced training workloads and draw 120 validation workloads uniformly from the same interval. The regression sees the simulated durations and the powers `x` through `x⁸`. The simulator's coefficients serve only to generate the data. The same feature columns, training rows, and validation rows are used for all seven candidates.

The implementation converts the ridge objective to a least squares problem by adding `p` rows. Multiplying the original objective by `n` leaves its minimum in the same place. The added rows produce the resulting `nλ‖β‖₂²` penalty.

```math
\left\|\begin{bmatrix}Z\\\sqrt{n\lambda}I_p\end{bmatrix}\beta-
\begin{bmatrix}y_c\\0_p\end{bmatrix}\right\|_2^2
=\|Z\beta-y_c\|_2^2+n\lambda\|\beta\|_2^2.
```

The augmented matrix has shape `(n + p) × p`, and the augmented target has `n + p` entries. Passing this system to `np.linalg.lstsq` avoids explicitly forming or inverting `ZᵀZ`. NumPy's `einsum` then takes a dot product between each feature row and the fitted slopes. [NumPy least squares documentation](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html)

```python
import numpy as np


def simulate(rng, workloads):
    mean_duration = 10.0 + 8.0 * workloads + 3.0 * workloads**2
    return mean_duration + rng.normal(0.0, 0.4, size=workloads.size)


def features(workloads, degree):
    return np.vander(workloads, N=degree + 1, increasing=True)[:, 1:]


def fit_ridge(Z_train, y_centered, strength):
    n, p = Z_train.shape
    matrix = np.vstack((Z_train, np.sqrt(n * strength) * np.eye(p)))
    labels = np.concatenate((y_centered, np.zeros(p)))
    coefficients, *_ = np.linalg.lstsq(matrix, labels, rcond=None)
    return coefficients


def run():
    rng = np.random.default_rng(18)
    degree = 8
    strengths = np.array([0.0, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1, 1.0])
    x_train = np.linspace(-1.0, 1.0, 9)
    y_train = simulate(rng, x_train)
    x_val = rng.uniform(-1.0, 1.0, size=120)
    y_val = simulate(rng, x_val)

    # Fit preprocessing on training rows and reuse it on validation rows.
    X_train = features(x_train, degree)
    means = X_train.mean(axis=0)
    scales = X_train.std(axis=0)
    scales[scales == 0.0] = 1.0
    Z_train = (X_train - means) / scales
    Z_val = (features(x_val, degree) - means) / scales
    intercept = y_train.mean()
    y_centered = y_train - intercept

    # Score each candidate with ordinary MSE on the same validation rows.
    fits = []
    errors = []
    print("lambda    train_MSE  validation_MSE")
    for strength in strengths:
        coefficients = fit_ridge(Z_train, y_centered, strength)
        train_pred = intercept + np.einsum("ij,j->i", Z_train, coefficients)
        val_pred = intercept + np.einsum("ij,j->i", Z_val, coefficients)
        train_mse = np.mean((y_train - train_pred)**2)
        val_mse = np.mean((y_val - val_pred)**2)
        fits.append(coefficients)
        errors.append((train_mse, val_mse))
        print(f"{strength:>8g}  {train_mse:>9.3f}  {val_mse:>14.3f}")

    # Select once, then score only that fitted model on fresh test rows.
    chosen = int(np.argmin(np.array(errors)[:, 1]))
    x_test = rng.uniform(-1.0, 1.0, size=400)
    y_test = simulate(rng, x_test)
    Z_test = (features(x_test, degree) - means) / scales
    test_pred = intercept + np.einsum("ij,j->i", Z_test, fits[chosen])
    test_mse = np.mean((y_test - test_pred)**2)
    print(f"selected_lambda={strengths[chosen]:g}, test_MSE={test_mse:.3f}")
    return strengths, np.array(errors), chosen


if __name__ == "__main__":
    run()
```

The example requires Python and NumPy and uses synthetic data throughout. The program prints these values with NumPy 2.0.2.

```text
lambda    train_MSE  validation_MSE
       0      0.000           1.553
   1e-05      0.022           0.604
  0.0001      0.062           0.332
   0.001      0.090           0.270
    0.01      0.111           0.268
     0.1      0.519           0.541
       1      4.084           4.034
selected_lambda=0.01, test_MSE=0.238
```

<figure>
  <div class="figure-scroll" role="region" aria-label="Ridge validation curve, scroll horizontally if needed" tabindex="0" style="overflow-x: auto;">
    <a href="/images/ai/regularization-model-selection/validation-curve-en.webp">
      <img src="/images/ai/regularization-model-selection/validation-curve-en.webp" width="1500" height="900" style="min-width: 640px;" alt="At zero penalty, training MSE is near zero and validation MSE is 1.553. Validation MSE falls to 0.268 at 0.01, then both errors rise at higher strengths." loading="lazy" decoding="async" />
    </a>
  </div>
  <figcaption>Training and validation MSE across the same seven penalty candidates. The highlighted point is the validation minimum on this split.</figcaption>
</figure>

With no penalty, the fitted curve goes through all the training observations, yet validation MSE is 1.553. A penalty of 0.01 raises training MSE to 0.111 and lowers validation MSE to 0.268. At 1, both errors rise above 4 because the slopes are too restricted to recover the workload relationship. The small difference between 0.001 and 0.01 is a result from one split. A different set of builds could reverse their order.

## Keep selection and evaluation separate

The training split fits the feature means, scales, intercept, and slopes. The validation split chooses the hyperparameter `λ`, using ordinary MSE in squared minutes. Including the penalty in the validation metric would change what the score means across candidates. We care about the error of the duration prediction. The test split supplies 400 fresh builds for the selected fitted model, which retains its training preprocessing. The resulting test MSE of 0.238 describes this fit and this simulated test sample.

A single split can be noisy when data is scarce. In k-fold cross-validation, each of the k splits takes a turn as the validation set. Use the same folds for each candidate and compare their average validation MSE. In each fold, recompute means, scales, and any other learned preprocessing on that fold's training rows. Apply those values to that fold's validation rows. If builds from the same repository are related and the goal is to predict for a new repository, keep each repository together in one fold. If the goal is to predict future builds for known repositories, train on earlier data and validate on later data. Choose the split to represent the prediction you intend to make. [scikit-learn, data leakage](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage) · [scikit-learn, cross-validation](https://scikit-learn.org/stable/modules/cross_validation.html)

The experiment tests the selected fit as it is. Another valid workflow chooses the recipe on the validation set and then refits it once on the combined training and validation data, recomputing the preprocessing there before testing. In both workflows, the test set stays out of model and preprocessing choices. If the team inspects the test scores to decide whether to change the polynomial degree or the penalty, it needs a fresh held out set to evaluate that changed recipe.

## Takeaways

- Ridge adds a squared slope penalty to training MSE and leaves the intercept unpenalized.
- A positive penalty makes the coefficient solution unique even if feature columns are dependent.
- A penalty that improves validation error can raise training error. Excessive shrinkage can raise both.
- Estimate preprocessing on the allowed training rows, choose the recipe on validation data, and score the selected model on the test set.

## Exercises

1. In the two row example, use `λ = 3`. Compute the slope, both predictions, and the training MSE.
2. A colleague standardizes all feature rows and then creates five folds. Explain how to change the pipeline.
3. You want to compare degree two with degree eight, and you have yet to look at the test data. How would you extend the selection procedure?

## Answers

1. The slope is `2/(1 + 3) = 0.5`. The intercept remains `4`, so the predictions are `3.5` and `4.5`. The training MSE is `(1.5² + 1.5²)/2 = 2.25` squared minutes.
2. Make the folds first. In each fold, compute the means and scales on its training rows, transform the training and validation rows with those statistics, then fit and score the model. This keeps validation data out of preprocessing.
3. Treat each pair of polynomial degree and penalty strength as a candidate. Fit and score each pair on the same splits using preprocessing fitted for its own features. Select a pair using the validation scores and reserve the test set for the selected model.
