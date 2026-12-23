---
title: "Implementing a Complete Learning Pipeline from Scratch"
description: "Assemble a locked test split, fold-local preprocessing, a checked ridge objective, cross-validation, refitting, and one test evaluation into a reproducible NumPy pipeline."
date: 2026-12-21T07:28:35Z
topic: "A Unified Framework for Machine Learning"
order: 25
lang: en
socialTitle: "Implementing a Complete Learning Pipeline from Scratch"
socialDescription: "Build a NumPy pipeline with fold-local preprocessing, checked gradients, cross-validation, and a single test evaluation."
tags: [artificial-intelligence, machine-learning, learning-pipeline, data-leakage, ridge-regression]
draft: false
---

An operations team wants to predict the daily energy use of a server rack, in kilowatt-hours (kWh), from 60 telemetry columns. An analyst fills missing readings with column means, standardizes every column, keeps the eight columns most correlated with energy use, and then runs five-fold cross-validation on a ridge model. Each preprocessing step uses all 120 development rows at once. In the synthetic experiment built later in this section, that notebook reports a cross-validation mean squared error (MSE) of 4.605 kWh². When the same steps run inside every fold, the estimate rises to 5.408, and the final model's error on 100,000 newly generated rows is 5.666. Every function in the notebook is correct. The optimistic number comes from the order of the calls and from the rows each call received.

This section assembles earlier material into one program whose stages have explicit inputs, fitted state, and outputs. It assumes the split and leakage discussions in [Training, Validation, and Test Sets](/ai/training-validation-and-test-sets/) and [Why Data Leakage Distorts Evaluation](/ai/why-data-leakage-distorts-evaluation/), gradient descent from Chapter 10, the ridge objective from [Regularization and Model Selection](/ai/regularization-and-model-selection/?lang=en), and K-fold cross-validation from [Cross-Validation and Hyperparameter Search](/ai/cross-validation-and-hyperparameter-search/?lang=en). After working through it, you should be able to do four things.

- Divide a learning pipeline into stages and state which rows each stage may use to learn.
- Implement imputation, standardization, and feature screening so that every statistic is learned in `fit` and reused in `transform`.
- Derive the gradient of an L2-regularized squared-error objective with an unpenalized intercept, then verify it with finite differences and a closed-form solution.
- Run fold-local cross-validation, refit on all development rows, evaluate the test set once, and record the run so that another person can reproduce it.

## Stages, fitted state, and data boundaries

A **learning pipeline** is an ordered program that turns raw rows into predictions and evaluation results. Several of its stages learn quantities from data. We call these quantities **fitted state**: imputation values, column means and standard deviations, the indices of selected columns, and the model's weights. A stage with fitted state exposes two operations. `fit` computes the state from a set of rows. `transform`, or `predict` for the model, applies stored state to any rows and learns nothing.

One rule decides whether a reported score can be trusted. For every score, the fitted state behind the predictions must come from rows outside the scored set, and the scored rows may only pass through `transform` and `predict`. Figure 1 shows where the boundaries fall in this section's example.

<figure>
  <img src="/images/ai/learning-pipeline/pipeline-boundaries-en.svg" alt="150 rows split into 120 development rows and 30 locked test rows. Inside 5-fold cross-validation, preprocessing and the ridge model are fitted on 96 rows and the other 24 rows are scored. After choosing lambda, the pipeline is refitted on 120 rows, the test set is scored once, and the run is recorded." width="480" height="384">
  <figcaption>Figure 1. Data boundaries in the example pipeline. The test rows stay locked until the final model exists, and every fitted step inside cross-validation sees only the 96 training rows of its fold.</figcaption>
</figure>

The program has five stages.

1. **Define the problem and lock the test rows.** A row is one rack on one day, the label is energy in kWh, and the input is 60 numeric columns in a fixed order, with `NaN` for a missing reading. Fix the seed and split off the test rows before computing any statistic.
2. **Preprocess** with imputation values, scaling statistics, and selected columns learned from training rows.
3. **Train** by minimizing a regularized empirical risk.
4. **Select the penalty** with K-fold cross-validation on the development rows.
5. **Refit, evaluate once, and record** the run.

## Preprocessing learned from training rows

Let a training matrix `X` have `m` rows and `p` columns, with entry `xᵢⱼ` for row `i` and column `j`. Let `Oⱼ` be the set of training rows where column `j` is observed. The imputation value `cⱼ` is the mean of those observed entries, and `x̄ᵢⱼ` is the entry after a missing value is replaced by `cⱼ`. Standardization then subtracts the training mean `μⱼ` and divides by the training standard deviation `σⱼ`, both computed from the imputed column.

~~~math
c_j=\frac{1}{|O_j|}\sum_{i\in O_j}x_{ij},\qquad
\tilde x_{ij}=\frac{\bar x_{ij}-\mu_j^{\text{train}}}{\sigma_j^{\text{train}}}.
~~~

The superscript records where the statistics came from. Validation and test rows are transformed with the same `cⱼ`, `μⱼ`, and `σⱼ`. A constant column, such as a stuck sensor, has `σⱼ = 0`. The code replaces any standard deviation below `10⁻¹²` by 1, which turns the column into zeros that carry no information. The code also assumes that every column has at least one observed value in each training fold, a condition a production version should check.

The third fitted step is **correlation screening**, which keeps the `q` columns whose values move most closely with the target. Let `ȳ` and `s_y` be the training mean and standard deviation of the target. Because each standardized column has mean 0 and standard deviation 1 on the training rows, the score below equals the absolute Pearson correlation between column `j` and the target, for `j = 1, …, p`. A constant column scores 0.

~~~math
\rho_j=\frac{1}{s_y}\left|\frac{1}{m}\sum_{i=1}^{m}\tilde x_{ij}\,(y_i-\bar y)\right|.
~~~

After screening, the training matrix `Z` has shape `m × q`. Imputation values, means, and standard deviations use inputs alone, so fitting them on all development rows lets validation inputs shift the transformation without revealing validation labels. Screening reads the labels. With 59 candidate columns and 120 rows, some pure-noise columns correlate with energy use by chance. If the correlation is computed on rows that include a validation fold, those columns are chosen partly because they match the labels of the rows that will score them. Ambroise and McLachlan (2002) documented this selection bias for gene-expression classifiers. Figure 2 contrasts the two orders.

<figure>
  <img src="/images/ai/learning-pipeline/preprocessing-leakage-en.svg" alt="Top panel: in the leaky order, fill values, means, standard deviations, and the 8 kept columns are fitted on all 120 development rows and then applied to both the 96 training rows and the 24 validation rows. Bottom panel: in the fold-local order, the same state is fitted on the 96 training rows only, and the 24 validation rows only pass through transform." width="480" height="340">
  <figcaption>Figure 2. The leaky order fits preprocessing once on all development rows, so validation rows help choose the columns. The fold-local order refits preprocessing inside every fold.</figcaption>
</figure>

## The training objective and its checks

The model predicts `ŷ = Zw + b1`, where `w` holds `q` weights, `b` is a scalar intercept, and `1` is a vector of `m` ones. Write the residual vector as `r = Zw + b1 − y`, with `m` entries. The objective is half of the ridge objective from Section 11.4. Halving does not move the minimizer, and it removes factors of 2 from the gradient.

~~~math
\begin{aligned}
J(w,b;\lambda)
  &=\frac{1}{2m}\lVert Zw+b\mathbf 1-y\rVert_2^2\\
  &\quad+\frac{\lambda}{2}\lVert w\rVert_2^2.
\end{aligned}
~~~

Perturbing `w` by a small vector `δ` changes the residual to `r + Zδ` and the squared norm to `‖r‖² + 2δᵀZᵀr + ‖Zδ‖²`. The term linear in `δ` gives the data term's gradient, `Zᵀr/m`, and the penalty contributes `λw`. Shifting `b` by `ε` adds `ε` to every residual, so the derivative with respect to `b` is the mean residual.

~~~math
\begin{gathered}
\nabla_w J=\frac{1}{m}Z^\top r+\lambda w\in\mathbb R^{q},\\
\frac{\partial J}{\partial b}=\frac{1}{m}\mathbf 1^\top r=\frac{1}{m}\sum_{i=1}^{m}r_i.
\end{gathered}
~~~

The intercept stays outside the penalty. Penalizing `b` would pull every prediction toward 0 kWh as `λ` grows, a value with no meaning for a target whose mean is near 50. Because standardized training columns have mean 0, setting `∂J/∂b = 0` gives `b = ȳ` at the optimum.

Gradient descent repeats `θ ← θ − η∇J`, where `θ = (w, b)` stacks the `q + 1` parameters. Let `A = [Z 1]` be the `m × (q + 1)` matrix with a column of ones appended. Because `J` is quadratic, its curvature is the constant matrix `H` below. With step size `η = 1/L`, where `L` is the largest eigenvalue of `H`, each step decreases this convex objective. Setting the gradient to zero gives a linear system for the exact minimizer `θ*`.

~~~math
\begin{gathered}
H=\frac{1}{m}A^\top A+\begin{bmatrix}\lambda I_q&0\\0&0\end{bmatrix},\\
H\theta^\star=\frac{1}{m}A^\top y.
\end{gathered}
~~~

Standardization matters for both routes. The raw informative columns have standard deviations from 0.5 to 400, so their variances differ by a factor of `(400/0.5)² = 640,000`, and a step size small enough for the widest column would barely move the weight of the narrowest one. With centered training columns, the off-diagonal blocks of `H` vanish, the intercept block equals 1, and any `λ > 0` makes `H` invertible. With `λ = 0` and two identical columns, such as a duplicated sensor, `H` is singular and the closed-form solve fails.

A hand-written gradient can contain a sign or scaling error while the training loss still decreases. The **central finite difference** estimates each partial derivative from two objective evaluations, using a step `h` along the unit vector `eⱼ`.

~~~math
\begin{gathered}
\hat g_j=\frac{J(\theta+h e_j)-J(\theta-h e_j)}{2h},\\
\text{relative error}=\frac{\lVert g-\hat g\rVert_2}{\lVert g\rVert_2+\lVert\hat g\rVert_2}.
\end{gathered}
~~~

In a Taylor expansion of `J(θ ± heⱼ)`, the even-order terms cancel in the difference, which leaves an error proportional to `h²` times a third derivative. A quadratic has no third derivative, so the remaining discrepancy is floating-point round-off, roughly machine precision (about `2.2 × 10⁻¹⁶`) times the size of `J` divided by `h`. Run the check at a random parameter vector, where the gradient is far from zero, and include the intercept.

## Cross-validation, refitting, and the single test evaluation

The development set has `N` rows, split into validation folds `V₁, …, V_K`. For fold `k`, `f̂₋ₖ,λ` denotes the whole pipeline, preprocessing and ridge model together, fitted on the development rows outside `Vₖ` with penalty `λ`. Write `k(i)` for the fold that contains row `i`. The cross-validation estimate pools squared errors over all development rows, each predicted by the pipeline that did not see it, and the selected penalty minimizes the estimate over the candidate set `Λ`.

~~~math
\begin{gathered}
\hat R_{\mathrm{CV}}(\lambda)=\frac{1}{N}\sum_{i=1}^{N}\bigl(y_i-\hat f_{-k(i),\lambda}(x_i)\bigr)^2,\\
\hat\lambda=\arg\min_{\lambda\in\Lambda}\hat R_{\mathrm{CV}}(\lambda).
\end{gathered}
~~~

After selection, refit the whole pipeline on all `N` development rows with `λ̂` and score the `n_test` test rows once. Let `eᵢ` be the squared error on test row `i` and `s_e` the sample standard deviation of those errors. If test rows are independent draws from the deployment population, the standard error describes how much the test MSE would vary across test samples of this size for this fixed model.

~~~math
\hat R_{\text{test}}=\frac{1}{n_{\text{test}}}\sum_{i\in T}e_i,\qquad
\widehat{\mathrm{SE}}=\frac{s_e}{\sqrt{n_{\text{test}}}}.
~~~

A test score that leads to another modeling change becomes one more validation score. Record each test evaluation, along with the seed, a fingerprint of the split, the candidate grid, the selected penalty, the fitted state, and the metrics.

## Worked example with synthetic rack data

The experiment asks how far each cross-validation estimate sits from the error of the deployed model. The dataset is synthetic: 150 rows of 60 columns generated by the script below. Column numbers follow the code's zero-based indexing. Columns 0 to 3 carry the signal in raw units with means 2000, 10, 60, and 3 and standard deviations 400, 2, 15, and 0.5. If `zⱼ` denotes column `j` measured in its own standard deviations, the target is `50 + 2.0z₀ − 1.5z₁ + 1.0z₂ + 0.8z₃` plus Gaussian noise with standard deviation 2 kWh. Columns 4 to 58 are independent noise, column 59 is a stuck sensor fixed at 1, and each entry is missing with probability 0.05. A model that knew the true coefficients and saw every reading would still have an expected MSE of 4 kWh². Noise columns far outnumber informative ones, which gives correlation screening many chances to pick a column by accident. The baseline predicts the development mean for every row. Because the data are synthetic, the script can also measure the final model's error on 100,000 new rows from the same generator. Real projects lack this reference.

The script needs Python 3 and NumPy. It reads no files and needs no network access.

~~~python
import hashlib
import json

import numpy as np

SEED = 7
N_TEST = 30                           # rows isolated before any other step
K_FOLDS = 5
N_KEEP = 8                            # columns kept by correlation screening
LAMBDAS = np.logspace(-3, 1, 9)       # candidate L2 strengths, 0.001 ... 10


def make_data(n=150, p=60, seed=SEED):
    """Synthetic rack power data: 4 informative columns, 55 noise columns, 1 stuck sensor."""
    rng = np.random.default_rng(seed)
    center = np.array([2000.0, 10.0, 60.0, 3.0])      # raw units differ by orders of magnitude
    spread = np.array([400.0, 2.0, 15.0, 0.5])
    X = rng.normal(size=(n, p))                       # (n, p)
    signal = X[:, :4] @ np.array([2.0, -1.5, 1.0, 0.8])
    X[:, :4] = center + spread * X[:, :4]
    X[:, -1] = 1.0                                    # a stuck sensor has zero variance
    y = 50.0 + signal + rng.normal(0.0, 2.0, n)       # target in kWh, shape (n,)
    X[rng.random((n, p)) < 0.05] = np.nan             # 5% of readings missing at random
    return X, y


class Preprocessor:
    """Imputation, standardization, and screening. fit() is the only place statistics are learned."""

    def __init__(self, n_keep):
        self.n_keep = n_keep

    def fit(self, X, y):
        self.fill_ = np.nanmean(X, axis=0)                      # (p,) imputation values
        X = np.where(np.isnan(X), self.fill_, X)
        self.mu_ = X.mean(axis=0)                               # (p,)
        sd = X.std(axis=0)
        self.sd_ = np.where(sd < 1e-12, 1.0, sd)                # zero-variance guard
        Z = (X - self.mu_) / self.sd_
        yc = y - y.mean()
        corr = np.abs((Z * yc[:, None]).mean(axis=0)) / yc.std()  # |Pearson r|; 0 for a constant column
        self.keep_ = np.sort(np.argsort(-corr, kind="stable")[: self.n_keep])
        return self

    def transform(self, X):
        X = np.where(np.isnan(X), self.fill_, X)
        return ((X - self.mu_) / self.sd_)[:, self.keep_]      # (rows, n_keep)


def objective(w, b, Z, y, lam):
    r = Z @ w + b - y                                           # residuals, (m,)
    return 0.5 * np.mean(r**2) + 0.5 * lam * (w @ w)            # b is not penalized


def gradient(w, b, Z, y, lam):
    r = Z @ w + b - y
    return Z.T @ r / len(y) + lam * w, r.mean()                 # (q,), scalar


def curvature(Z, lam):
    """Hessian of the objective in (w, b); the last row and column belong to b."""
    A = np.column_stack([Z, np.ones(len(Z))])                   # (m, q+1)
    H = A.T @ A / len(Z)
    H[:-1, :-1] += lam * np.eye(Z.shape[1])
    return A, H


def fit_ridge(Z, y, lam, tol=1e-10, max_steps=20_000):
    _, H = curvature(Z, lam)
    step = 1.0 / np.linalg.eigvalsh(H).max()                    # 1/L guarantees descent
    w, b = np.zeros(Z.shape[1]), 0.0
    for _ in range(max_steps):
        gw, gb = gradient(w, b, Z, y, lam)
        if np.sqrt(gw @ gw + gb * gb) < tol:
            break
        w, b = w - step * gw, b - step * gb
    return w, b


def gradient_check(Z, y, lam, h=1e-6):
    rng = np.random.default_rng(SEED)
    w, b = rng.normal(size=Z.shape[1]), 0.3
    gw, gb = gradient(w, b, Z, y, lam)
    numeric = []
    for j in range(len(w) + 1):                                 # central differences, one coordinate at a time
        e = np.zeros(len(w) + 1)
        e[j] = h
        f_plus = objective(w + e[:-1], b + e[-1], Z, y, lam)
        f_minus = objective(w - e[:-1], b - e[-1], Z, y, lam)
        numeric.append((f_plus - f_minus) / (2 * h))
    analytic = np.append(gw, gb)
    numeric = np.array(numeric)
    return np.linalg.norm(analytic - numeric) / (np.linalg.norm(analytic) + np.linalg.norm(numeric))


def kfold(n, k, seed):
    return np.array_split(np.random.default_rng(seed).permutation(n), k)


def cv_mse(X, y, lam, folds, leaky):
    shared = Preprocessor(N_KEEP).fit(X, y) if leaky else None  # leaky: fitted on validation rows too
    total = 0.0
    for i, valid in enumerate(folds):
        train = np.concatenate(folds[:i] + folds[i + 1:])
        prep = shared if leaky else Preprocessor(N_KEEP).fit(X[train], y[train])
        w, b = fit_ridge(prep.transform(X[train]), y[train], lam)
        total += np.sum((prep.transform(X[valid]) @ w + b - y[valid]) ** 2)
    return total / len(y)


def main():
    X, y = make_data()
    test, dev = np.split(np.random.default_rng(SEED).permutation(len(y)), [N_TEST])
    X_dev, y_dev = X[dev], y[dev]
    assert X_dev.shape == (120, 60) and X[test].shape == (30, 60)
    assert not set(test) & set(dev)

    # Self-checks on the first 96 development rows before any model comparison.
    prep = Preprocessor(N_KEEP).fit(X_dev[:96], y_dev[:96])
    Z = prep.transform(X_dev[:96])
    assert Z.shape == (96, N_KEEP) and np.allclose(Z.mean(axis=0), 0)
    rel = gradient_check(Z, y_dev[:96], lam=0.1)
    A, H = curvature(Z, 0.1)
    exact = np.linalg.solve(H, A.T @ y_dev[:96] / len(Z))       # closed-form minimizer
    w, b = fit_ridge(Z, y_dev[:96], 0.1)
    gap = np.abs(np.append(w, b) - exact).max()
    print(f"gradient check relative error: {rel:.1e}")
    print(f"max |gradient descent - closed form|: {gap:.1e}")
    assert rel < 1e-6 and gap < 1e-6

    folds = kfold(len(y_dev), K_FOLDS, SEED + 1)
    scores = {name: np.array([cv_mse(X_dev, y_dev, lam, folds, leaky) for lam in LAMBDAS])
              for name, leaky in [("leaky", True), ("fold-local", False)]}
    print("lambda    leaky CV  fold-local CV")
    for lam, s_leak, s_fold in zip(LAMBDAS, scores["leaky"], scores["fold-local"]):
        print(f"{lam:<9.3g} {s_leak:8.3f} {s_fold:14.3f}")
    best = {name: float(LAMBDAS[np.argmin(s)]) for name, s in scores.items()}
    print(f"selected lambda: leaky={best['leaky']:g}, fold-local={best['fold-local']:g}")

    # Refit the fold-local choice on all development rows, then score the test set once.
    lam = best["fold-local"]
    prep = Preprocessor(N_KEEP).fit(X_dev, y_dev)
    w, b = fit_ridge(prep.transform(X_dev), y_dev, lam)
    train_mse = float(np.mean((prep.transform(X_dev) @ w + b - y_dev) ** 2))
    sq_err = (prep.transform(X[test]) @ w + b - y[test]) ** 2
    test_mse, test_se = float(sq_err.mean()), float(sq_err.std(ddof=1) / np.sqrt(N_TEST))
    baseline = float(np.mean((y_dev.mean() - y[test]) ** 2))
    X_new, y_new = make_data(n=100_000, seed=SEED + 100)       # possible only with synthetic data
    fresh_mse = float(np.mean((prep.transform(X_new) @ w + b - y_new) ** 2))
    record = {
        "seed": SEED, "n_dev": len(dev), "n_test": len(test), "k_folds": K_FOLDS,
        "test_ids_sha256": hashlib.sha256(np.sort(test).tobytes()).hexdigest()[:12],
        "n_keep": N_KEEP, "lambda": lam, "kept_columns": prep.keep_.tolist(),
        "cv_mse": {name: round(float(s.min()), 3) for name, s in scores.items()},
        "train_mse": round(train_mse, 3), "test_mse": round(test_mse, 3),
        "test_se": round(test_se, 3), "baseline_test_mse": round(baseline, 3),
        "fresh_mse": round(fresh_mse, 3),
        "numpy": np.__version__,
    }
    for key, value in record.items():                          # one JSON value per line
        print(f"{key}: {json.dumps(value)}")


if __name__ == "__main__":
    main()
~~~

The leaky and fold-local runs share the same folds, the same candidate grid, and the same model code, so the order of preprocessing is the only difference between them. Running the script with Python 3.11.4 and NumPy 2.4.6 printed the following output. NumPy 2.0.2 printed the same values apart from the version line.

~~~text
gradient check relative error: 2.0e-09
max |gradient descent - closed form|: 6.0e-11
lambda    leaky CV  fold-local CV
0.001        4.657          5.408
0.00316      4.654          5.409
0.01         4.644          5.414
0.0316       4.620          5.433
0.1          4.605          5.532
0.316        4.876          6.018
1            6.339          7.546
3.16         9.160          9.969
10          11.545         11.900
selected lambda: leaky=0.1, fold-local=0.001
seed: 7
n_dev: 120
n_test: 30
k_folds: 5
test_ids_sha256: "affa3e409698"
n_keep: 8
lambda: 0.001
kept_columns: [0, 1, 2, 17, 27, 28, 29, 44]
cv_mse: {"leaky": 4.605, "fold-local": 5.408}
train_mse: 3.976
test_mse: 6.619
test_se: 1.563
baseline_test_mse: 10.254
fresh_mse: 5.666
numpy: "2.4.6"
~~~

Both self-checks pass before any comparison runs. The gradient's relative error of `2.0 × 10⁻⁹` is the size expected from round-off, and gradient descent agrees with the closed-form solution to within `6.0 × 10⁻¹¹`.

<figure>
  <img src="/images/ai/learning-pipeline/cv-leakage-curves-en.svg" alt="Line chart of measured cross-validation MSE against lambda on a log scale from 0.001 to 10. The leaky curve lies below the fold-local curve at every lambda, with its minimum 4.605 at lambda 0.1. The fold-local minimum is 5.408 at lambda 0.001. A dashed line at 5.666 marks the final model's error on 100,000 new rows." width="480" height="318">
  <figcaption>Figure 3. Measured cross-validation MSE from the script's output. The leaky curve sits below the fold-local curve at every penalty, and both minima fall below the final model's error on new rows.</figcaption>
</figure>

Figure 3 plots the table. The leaky estimate falls 1.061 kWh² below the final model's error on new rows (5.666 − 4.605), and the fold-local estimate falls 0.258 below it. One synthetic development sample cannot show how much of the remaining 0.258 is chance. Leakage also moved the selected penalty from 0.001 to 0.1, so a leaky notebook would report the wrong number and refit with a different penalty.

The fold-local choice sits at the lower edge of the grid. Its curve is flat there, and separate calls of `cv_mse` with `λ` equal to `10⁻⁴`, `10⁻⁵`, and `10⁻⁶` also returned 5.408. On a steeper curve, an edge choice would mean the grid may have excluded the minimum. The kept columns include three of the four informative ones and five noise columns. Column 3, with the smallest true coefficient, was missed. The training MSE of 3.976 falls below the noise floor of 4, a sign that the fitted model absorbed some noise.

The test MSE of 6.619 has a standard error of 1.563. A rough interval of two standard errors, about 3.5 to 9.7, contains the fresh-row error of 5.666, so 30 test rows cannot distinguish 5.4 from 5.7. On the same rows, the model's error is 3.635 kWh² below the baseline's 10.254. The test set confirms that the model beats the baseline, and the cross-validation table, computed on four times as many rows, shows how the penalty affects error.

## Engineering judgment

Writing the pipeline by hand shows what each stage owns and gives you a reference implementation for testing a library pipeline. For production work, a maintained pipeline abstraction that bundles preprocessing with the model and refits the bundle inside every fold reduces the chance of wiring errors. Hand-written stages suit teaching, preprocessing that no library provides, and debugging a disagreement between two implementations. The errors in the table below produce plausible numbers and raise no exception.

<div class="table-scroll" role="region" aria-label="Silent pipeline bugs, their symptoms, and checks" tabindex="0">

| Bug | What you observe | Check that catches it |
| --- | --- | --- |
| Target stored with shape `(m, 1)` | The residual broadcasts to an `m × m` matrix, and the loss is still a positive number | Assert `y.ndim == 1` and `r.shape == (m,)` |
| Intercept included in the penalty | Predictions shrink toward 0 as `λ` grows | Fit a very large `λ` and check that predictions approach `ȳ` |
| Preprocessing fitted before the split | Cross-validation error is lower than error on later data | Run the leaky and fold-local orders side by side, as in Figure 3 |
| Test set used to choose among variants | The reported test error falls with each revision | Log every test evaluation and allow one per final candidate |
| Fitted state saved apart from the weights | Online and offline predictions differ for identical inputs | Save `fill_`, `mu_`, `sd_`, `keep_`, `w`, and `b` together and replay a stored batch |

</div>

The last row describes **training-serving skew**: a service that recomputes means from live traffic, or loads columns in another order, feeds the model inputs it was never fitted on. Version the fitted state with the weights and compare service predictions on a fixed batch against the offline pipeline before release.

For high-stakes uses such as power provisioning with safety margins, medical dosing, or credit decisions, fix acceptance thresholds before the test evaluation, evaluate on data from the deployment population and period, check errors in subgroups where mistakes are costly, monitor errors after release, and send predictions for inputs outside the development range to a person for review. A pipeline without leakage makes each reported number estimate what it claims for the population that produced the data. It cannot show that historical data represents future conditions.

## Learning checks

- Every fitted quantity, from an imputation value to a selected column index, must come from the training rows of the evaluation that uses it. Scored rows pass only through `transform` and `predict`.
- Label-dependent preprocessing leaks most directly. In the synthetic example, screening outside the folds understated the final model's error by 1.061 kWh², compared with 0.258 for the fold-local estimate.
- Check a hand-written gradient with central differences at a random point, and compare the optimizer's answer with a closed-form solution when one exists.
- Lock the test rows before computing any statistic, score them once, and save the seed, split fingerprint, hyperparameters, fitted state, and metrics together.

### Exercises

1. A training fold contains the values 2, 4, 6, and 8 in one column, and a validation row has the value 9. Standardize the validation value using statistics from the training fold, with the population standard deviation. Then standardize it again using statistics computed from all five values. Explain the difference.
2. A colleague loads the target with `y_train = data[:, -1:]`, so `y_train` has shape `(96, 1)`, and computes `r = Z @ w + b - y_train` followed by `loss = 0.5 * np.mean(r**2)`. State the shape of `r`, explain why the loss line raises no error, and give one fix and one assertion.
3. A team screens columns on all 120 development rows, runs cross-validation, refits, and scores the test set once. (a) Which estimate is biased, the cross-validation MSE or the test MSE? (b) After seeing the test MSE, the team wants to raise `N_KEEP` from 8 to 20 and report the new test MSE. Explain the problem and propose a protocol.

### Answer guidance

1. With training statistics, `μ = 5` and `σ = √((9 + 1 + 1 + 9)/4) = √5 ≈ 2.236`, so the value becomes `(9 − 5)/2.236 ≈ 1.789`. With all five values, `μ = 5.8` and `σ = √(32.8/5) ≈ 2.561`, so it becomes `(9 − 5.8)/2.561 ≈ 1.249`. Including the validation value pulls the mean toward it and widens the spread, so the row looks about 0.54 standard units less unusual than it would to a model trained without it.
2. `Z @ w` has shape `(96,)`, and subtracting a `(96, 1)` array broadcasts to `(96, 96)`. Every prediction is paired with every target, and the mean of those squares is a finite, plausible number. Load the target with `data[:, -1]` or call `ravel()`, and assert `y_train.ndim == 1` and `r.shape == (96,)`.
3. (a) The cross-validation MSE is optimistic, and the selected penalty may be wrong. The test rows influenced no fitted state, so the test MSE remains a fair estimate for the model that was scored. (b) Changing `N_KEEP` because of the test result turns the test set into a validation set. Treat `N_KEEP` as a hyperparameter, search it jointly with `λ` using fold-local cross-validation on the development rows (9 × 2 = 18 candidates and 90 fits for two values of `N_KEEP`), refit the winner, and score it once on test rows that played no part in any decision. If the original test set has already guided the choice, collect fresh test data before making a final claim.

### References

- Christophe Ambroise and Geoffrey J. McLachlan (2002). [Selection bias in gene extraction on the basis of microarray gene-expression data](https://doi.org/10.1073/pnas.102102699). *Proceedings of the National Academy of Sciences*, 99(10), 6562–6566.
- Shachar Kaufman, Saharon Rosset, Claudia Perlich, and Ori Stitelman (2012). [Leakage in data mining: Formulation, detection, and avoidance](https://doi.org/10.1145/2382577.2382579). *ACM Transactions on Knowledge Discovery from Data*, 6(4), 1–21.

### Further reading

- Trevor Hastie, Robert Tibshirani, and Jerome Friedman (2009). [*The Elements of Statistical Learning*](https://hastie.su.domains/ElemStatLearn/), 2nd edition, Springer. Chapter 7, Model Assessment and Selection.

Section 12.1, *Linear Regression and Ordinary Least Squares*, studies the model at the center of this pipeline on its own: what minimizing squared error means geometrically and when the least-squares solution exists and is unique.
