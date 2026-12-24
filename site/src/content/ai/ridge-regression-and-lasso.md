---
title: "Ridge Regression and Lasso"
description: "Derive ridge shrinkage from the SVD and Lasso zeros from soft thresholding, implement both in NumPy, and choose the penalty by cross-validation without leaking data."
date: 2026-12-24T19:05:00Z
topic: "Regression and Classification Models"
order: 27
lang: en
socialTitle: "Ridge Regression and Lasso"
socialDescription: "See why an L2 penalty shrinks every weight, why an L1 penalty sets some to exactly zero, and how to choose between them."
tags: [artificial-intelligence, machine-learning, ridge-regression, lasso, regularization]
draft: false
---

A building manager predicts daily heating energy from 20 recorded channels: two outdoor thermometers mounted side by side, wind speed, hours of sun, the number of people inside, and 15 log channels unrelated to heating. Only 40 winter days are on record. Ordinary least squares (OLS) fits those days with a mean squared error (MSE) of 166 kWh². On 2,000 new days from the same synthetic generator, its MSE is 818 kWh². The two thermometers carry almost the same information, so the data barely determine how to split weight between them, and each irrelevant channel receives a nonzero weight fitted to noise.

Ridge regression and the Lasso address these problems by charging the model for the size of its weights. This section starts from [Linear Regression and Ordinary Least Squares](/ai/linear-regression-and-ordinary-least-squares/), which showed how collinear features inflate the variance of the weights, and from the penalty tuning in [Regularization and Model Selection](/ai/regularization-and-model-selection/). It also uses the singular value decomposition (SVD) and maximum a posteriori (MAP) estimation from Part II. After working through it, you should be able to do four things.

- Set up a penalized regression with training-only standardization and an unpenalized intercept.
- Derive the ridge solution and use the SVD to explain how much it shrinks each direction.
- Explain geometrically and algebraically why the Lasso produces exact zeros, and compute them by coordinate descent.
- Choose a penalty by cross-validation, and decide when OLS, ridge, or the Lasso fits a problem.

## Scaling and the intercept

A penalty compares the sizes of weights, and those sizes depend on units. Recording wind speed in km/h instead of m/s multiplies the column by 3.6 and divides its weight by 3.6, so an absolute-value penalty on that weight falls by a factor of 3.6 and a squared penalty by about 13, while the predictions stay the same. Standardizing every column to mean 0 and standard deviation 1 removes this dependence. The means and standard deviations come from the training rows alone, and the same numbers then transform validation and test rows. During cross-validation they are recomputed inside every fold.

The intercept `b` stays outside the penalty. If it were penalized, adding a constant to every target would no longer add the same constant to every prediction. Let `X ∈ ℝⁿˣᵈ` hold the standardized training features, without a column of ones, let `y_raw ∈ ℝⁿ` hold the targets with mean `ȳ`, and let `Ω(w)` be any penalty on the weights `w ∈ ℝᵈ`. Because each column of `X` sums to zero, the derivative with respect to `b` does not involve `w`.

~~~math
\begin{gathered}
\min_{b,w}\ \tfrac12\lVert y_{\text{raw}}-b\mathbf 1-Xw\rVert_2^2+\lambda\,\Omega(w),\\
\frac{\partial}{\partial b}=-\mathbf 1^\top(y_{\text{raw}}-b\mathbf 1-Xw)=-n(\bar y-b),\\
\hat b=\bar y.
\end{gathered}
~~~

The intercept is the training mean whatever the penalty is. Below, `y = y_raw − ȳ1` is the centered target vector, and only `w` remains to be found. The **penalty strength** `λ ≥ 0` multiplies `Ω`, and `λ = 0` returns OLS.

The loss used here is half the residual sum of squares, a sum over rows, so a given `λ` weakens relative to the loss as `n` grows. Software conventions differ. The `alpha` of scikit-learn's `Ridge` equals this `λ`, while its `Lasso` divides the loss by `n`, so there `alpha = λ/n`. The earlier regularization lesson also averaged the loss, which makes its penalty equal to `λ/n`.

## Ridge regression

Ridge regression penalizes the squared Euclidean norm of the weights. Setting the gradient, a vector with `d` entries, to zero gives a linear system.

~~~math
\begin{aligned}
J_{\text{ridge}}(w)&=\tfrac12\lVert y-Xw\rVert_2^2+\tfrac{\lambda}{2}\lVert w\rVert_2^2,\\
\nabla J_{\text{ridge}}(w)&=-X^\top(y-Xw)+\lambda w=0\\
&\iff(X^\top X+\lambda I_d)\,w=X^\top y,\\
\hat w_{\text{ridge}}&=(X^\top X+\lambda I_d)^{-1}X^\top y.
\end{aligned}
~~~

The matrix `XᵀX + λI_d` is `d × d`. To see that it is invertible, take any nonzero `v ∈ ℝᵈ` and `λ > 0`.

~~~math
v^\top(X^\top X+\lambda I_d)v=\lVert Xv\rVert_2^2+\lambda\lVert v\rVert_2^2>0.
~~~

The matrix is therefore positive definite. It is also the Hessian of the objective, so the objective is strictly convex and its minimizer is unique, even when columns are duplicated or `d > n` and `XᵀX` is singular.

The SVD shows what the penalty does. Write the thin SVD `X = UΣVᵀ` with left singular vectors `u_j ∈ ℝⁿ`, singular values `σ_j ≥ 0`, and right singular vectors `v_j ∈ ℝᵈ`. Then `Xᵀy = VΣUᵀy`, and for a vector `w = Va` the left side of the ridge system becomes `V(Σ² + λI)a`. Matching the two gives `a = (Σ² + λI)⁻¹ΣUᵀy`. The entry for direction `j` is `σ_j u_jᵀy/(σ_j² + λ)`, which the next formula writes as the OLS coefficient `u_jᵀy/σ_j` times a **shrinkage factor**.

~~~math
\begin{gathered}
\hat w_{\text{ridge}}=\sum_{j:\,\sigma_j>0}\frac{\sigma_j^2}{\sigma_j^2+\lambda}\cdot\frac{u_j^\top y}{\sigma_j}\,v_j,\\
\operatorname{df}(\lambda)=\operatorname{tr}\!\left[X(X^\top X+\lambda I_d)^{-1}X^\top\right]\\
=\sum_j\frac{\sigma_j^2}{\sigma_j^2+\lambda}.
\end{gathered}
~~~

Since `σ_j² = ‖Xv_j‖²`, each squared singular value measures how much the training inputs vary along `v_j`. A direction with `σ_j²` far above `λ` keeps nearly all of its OLS coefficient, one with `σ_j² = λ` keeps half, and one with `σ_j²` far below `λ` is pushed close to zero. For two nearly identical thermometers, the strong direction is their sum and the weak one is their difference. With noise variance `σ_ε²`, the OLS coefficient along `v_j` has variance `σ_ε²/σ_j²`. Ridge multiplies that variance by the square of the shrinkage factor, which removes most of it in weak directions. The price is bias, because the expected coefficient is also multiplied by the factor.

The sum of the factors, `df(λ)`, is the **effective degrees of freedom**: the trace of the matrix that maps `y` to the fitted values. It equals `d` at `λ = 0` when `X` has full column rank, and falls toward 0 as `λ` grows. For a direction with `σ_j > 0`, no finite `λ` makes the factor zero, so ridge weights shrink smoothly and, apart from coincidences, stay nonzero.

## The Lasso

The Lasso replaces the squared norm with the sum of absolute values.

~~~math
\begin{gathered}
J_{\text{lasso}}(w)=\tfrac12\lVert y-Xw\rVert_2^2+\lambda\lVert w\rVert_1,\\
\lVert w\rVert_1=\sum_{j=1}^{d}\lvert w_j\rvert.
\end{gathered}
~~~

This objective is convex, and its penalty has a kink wherever a weight is zero. For a geometric view, note that each penalized solution also minimizes the residual sum of squares subject to a budget, `‖w‖₂ ≤ t` for ridge or `‖w‖₁ ≤ t` for the Lasso, where `t` is the norm of that solution. The constrained solution is the point where an expanding error contour first touches the budget region. Figure 1 draws both cases for the same two-feature problem.

<figure>
  <img src="/images/ai/ridge-regression-lasso/constraint-geometry-en.svg" alt="Two square panels with axes w1 and w2 and the same elliptical error contours centered on the OLS estimate in the upper right. Left, ridge: the highlighted contour touches a disk of radius 1 at (0.95, 0.32). Right, Lasso: the highlighted contour touches a diamond at its corner (1, 0), where w2 equals 0." width="480" height="316">
  <figcaption>Figure 1. Error contours around the same OLS estimate, (2.3, 1.2), meet the two budget regions. The ridge disk is touched away from the axes. The Lasso diamond is touched at a corner, so w₂ is exactly zero.</figcaption>
</figure>

The diamond's corners lie on the axes, and a whole range of contour positions touches the same corner. The disk has no corners, so a zero weight requires the contours to line up exactly. The Lasso does not always produce zeros: a contour can also touch the diamond along an edge, which leaves both weights nonzero.

The algebra is simplest for orthonormal features, `XᵀX = I_d`. The OLS estimate is then `z = Xᵀy`, and the objective separates into one problem per weight. The derivative of `|w_j|` is its sign when `w_j ≠ 0`. At zero, any slope in `[−1, 1]` gives a line that stays below `|w_j|`. These slopes are the **subgradients**, and a point is a minimizer when 0 is among the subgradients of the objective.

~~~math
\begin{gathered}
\min_{w_j}\ \tfrac12(w_j-z_j)^2+\lambda\lvert w_j\rvert,\\
\hat w_j>0:\ \hat w_j=z_j-\lambda,\ \text{if } z_j>\lambda,\\
\hat w_j<0:\ \hat w_j=z_j+\lambda,\ \text{if } z_j<-\lambda,\\
\hat w_j=0:\ 0\in-z_j+\lambda[-1,1],\ \text{if } \lvert z_j\rvert\le\lambda.
\end{gathered}
~~~

The three cases combine into the **soft-thresholding** operator `S_λ`, shown with the ridge solution for the same features.

~~~math
\begin{gathered}
\hat w_j^{\text{lasso}}=S_\lambda(z_j)=\operatorname{sign}(z_j)\max(\lvert z_j\rvert-\lambda,0),\\
\hat w_j^{\text{ridge}}=\frac{z_j}{1+\lambda}.
\end{gathered}
~~~

The absolute-value penalty pulls with constant strength `λ` however small the weight is, so it can hold a weight at zero against a small `z_j`. The ridge pull `λw_j` fades as `w_j` approaches zero, so any nonzero `z_j` leaves a nonzero weight.

For a calculation by hand, take four rows with targets 8, 6, 3, 3, whose mean is 5, and centered orthonormal columns `x₁ = ½(1, 1, −1, −1)` and `x₂ = ½(1, −1, 1, −1)`. Then `z₁ = ½(8 + 6 − 3 − 3) = 4` and `z₂ = ½(8 − 6 + 3 − 3) = 1`. With `λ = 1.5`, the three estimates are as follows.

~~~math
\begin{gathered}
\hat w^{\text{ols}}=(4,\ 1),\\
\hat w^{\text{ridge}}=\left(\tfrac{4}{2.5},\ \tfrac{1}{2.5}\right)=(1.6,\ 0.4),\\
\hat w^{\text{lasso}}=(4-1.5,\ 0)=(2.5,\ 0).
\end{gathered}
~~~

Ridge keeps 40% of each weight and preserves their 4-to-1 ratio. The Lasso subtracts 1.5 from the first weight and sets the second to exactly zero. Figure 2 marks these values on the two shrinkage functions.

<figure>
  <img src="/images/ai/ridge-regression-lasso/shrinkage-functions-en.svg" alt="Line chart of the penalized estimate against the OLS estimate z from minus 5 to 5 with lambda 1.5. OLS is the dashed diagonal. Ridge is a straight line through the origin with slope 0.4. Lasso is flat at zero for z between minus 1.5 and 1.5 and parallel to the diagonal outside. Dots at z = 1 and z = 4 mark 1, 0.4, 0 and 4, 1.6, 2.5 for OLS, ridge, and Lasso." width="480" height="362">
  <figcaption>Figure 2. Penalized estimates as functions of the OLS estimate z for orthonormal features and λ = 1.5. Dots mark the hand example, z = 1 and z = 4. Ridge scales every estimate, and the Lasso shifts large ones and zeros small ones.</figcaption>
</figure>

With correlated columns the weights interact, and no comparable closed form exists. **Coordinate descent** updates one weight at a time while the others stay fixed. Collecting the terms that contain `w_j` gives `½‖x_j‖²w_j² − ρ_j w_j + λ|w_j|`, where `ρ_j` is the inner product of column `x_j` with the residual computed without feature `j`. Its minimizer is again a soft threshold.

~~~math
\begin{gathered}
\rho_j=x_j^\top\Bigl(y-\sum_{k\ne j}x_k w_k\Bigr),\\
w_j\leftarrow\frac{S_\lambda(\rho_j)}{\lVert x_j\rVert_2^2}.
\end{gathered}
~~~

The method cycles through the coordinates until none moves noticeably. This works because the kinked part of the objective is a sum of one-coordinate terms, so a point that no single-coordinate change improves is a global minimum. The subgradient conditions provide an independent check of the result.

~~~math
\begin{aligned}
x_j^\top(y-X\hat w)&=\lambda\operatorname{sign}(\hat w_j)&&\text{if }\hat w_j\ne0,\\
\lvert x_j^\top(y-X\hat w)\rvert&\le\lambda&&\text{if }\hat w_j=0.
\end{aligned}
~~~

Setting `ŵ = 0` in the second line shows that every weight is zero once `λ ≥ λ_max = max_j |x_jᵀy|`. This is the natural upper end of a grid of penalties.

## Correlated features and prior beliefs

Suppose two columns are identical. Predictions depend only on the sum `s = w₁ + w₂`. For a fixed `s`, `w₁² + w₂²` is smallest when the weights are equal, so ridge splits the weight evenly. The value `|w₁| + |w₂|` equals `|s|` for every split with matching signs, so the Lasso has many solutions. With near copies, the Lasso often keeps one and zeros the other, and small changes in the data can switch the choice. When `d > n`, there is always a Lasso solution with at most `n` nonzero weights, so useful features may be dropped when more than `n` of them matter. The **elastic net** adds both penalties, which retains zeros while pulling the weights of correlated features toward each other.

Both penalties also arise from MAP estimation. Assume `y = Xw + ε` with `ε ~ N(0, σ_ε²Iₙ)` and independent priors on the weights. Multiplying the negative log posterior by `σ_ε²` gives the two objectives above.

~~~math
\begin{gathered}
-\log p(w\mid X,y)=\frac{1}{2\sigma_\varepsilon^2}\lVert y-Xw\rVert_2^2\\
-\sum_{j=1}^{d}\log p(w_j)+\text{const},\\
p(w_j)\propto e^{-w_j^2/(2\tau^2)}\ \Rightarrow\ \lambda=\sigma_\varepsilon^2/\tau^2\ \text{(ridge)},\\
p(w_j)\propto e^{-\lvert w_j\rvert/\beta}\ \Rightarrow\ \lambda=\sigma_\varepsilon^2/\beta\ \text{(Lasso)}.
\end{gathered}
~~~

A Gaussian prior with standard deviation `τ` gives ridge, and a Laplace prior with scale `β` gives the Lasso. Noisier data or a tighter prior increases `λ`. The exact zeros belong to the posterior mode; under a Laplace prior, the posterior probability that a weight equals zero is still zero.

## Worked example: synthetic heating data

This illustrative experiment uses a synthetic dataset, so the relevant channels are known. Energy is `500 − 9·outdoor + 6·wind − 5·sun − 0.2·people` kWh plus Gaussian noise with standard deviation 20. The outdoor temperature itself is never recorded; both thermometers read it with independent errors of standard deviation 0.7 °C. The question is how the two penalties change test error and weights relative to the OLS baseline. Five-fold cross-validation on the 40 training days chooses each `λ`, and the 2,000 test days are used only for scoring. The script then refits the Lasso on 200 bootstrap resamples and repeats the whole comparison on 40 fresh training sets. It needs Python 3 and NumPy and reads no files.

~~~python
import numpy as np

SEED = 12
NAMES = ["temp_a", "temp_b", "wind", "sun", "people"] + [f"log_{k:02d}" for k in range(1, 16)]


def make_days(n, rng):
    """Synthetic winter days: heating energy in kWh and 20 recorded channels."""
    outdoor = rng.normal(2.0, 5.0, n)                            # true outdoor temperature, never recorded
    temp_a = outdoor + rng.normal(0.0, 0.7, n)                   # two thermometers read the same air
    temp_b = outdoor + rng.normal(0.0, 0.7, n)
    wind, sun = rng.gamma(4.0, 1.5, n), rng.uniform(0.0, 8.0, n) # m/s, hours
    people = rng.normal(300.0, 60.0, n)
    logs = rng.normal(size=(n, 15)) * np.geomspace(0.1, 1000.0, 15)   # unrelated channels, mixed units
    energy = 500.0 - 9.0 * outdoor + 6.0 * wind - 5.0 * sun - 0.2 * people + rng.normal(0.0, 20.0, n)
    return np.column_stack([temp_a, temp_b, wind, sun, people, logs]), energy   # (n, 20), (n,)


def standardize(X_fit):
    """Learn means and scales from the rows used for fitting only."""
    mean, scale = X_fit.mean(axis=0), X_fit.std(axis=0)
    return lambda X: (X - mean) / scale


def ridge(Z, y_c, lam):
    U, s, Vt = np.linalg.svd(Z, full_matrices=False)             # U: (n, r), s: (r,), Vt: (r, d)
    return Vt.T @ (s / (s**2 + lam) * (U.T @ y_c))


def soft_threshold(z, lam):
    return max(z - lam, 0.0) - max(-z - lam, 0.0)                # sign(z) * max(|z| - lam, 0)


def lasso(Z, y_c, lam, w=None, tol=1e-7, max_sweeps=10_000):
    """Cyclic coordinate descent on 0.5 * ||y_c - Z w||^2 + lam * ||w||_1."""
    w = np.zeros(Z.shape[1]) if w is None else w.copy()
    columns, norms, r = list(Z.T), (Z**2).sum(axis=0), y_c - Z.dot(w)   # r always equals y_c - Z w
    for _ in range(max_sweeps):
        largest = 0.0
        for j, z_j in enumerate(columns):
            new = soft_threshold(z_j.dot(r) + norms[j] * w[j], lam) / norms[j]
            if new != w[j]:
                r -= z_j * (new - w[j])
                largest = max(largest, abs(new - w[j]))
                w[j] = new
        if largest < tol * np.abs(y_c).max():                    # no coordinate moved noticeably
            return w
    raise RuntimeError("coordinate descent did not converge")


def path(method, Z, y_c, grid):
    """Coefficients for every penalty, largest first; Lasso starts from its previous solution."""
    W, w = [], np.zeros(Z.shape[1])
    for lam in grid:
        w = ridge(Z, y_c, lam) if method == "ridge" else lasso(Z, y_c, lam, w)
        W.append(w)
    return np.array(W)                                           # (len(grid), d)


def cross_validate(method, X, y, grid, folds):
    errors = np.zeros((len(folds), len(grid)))
    for k, held_out in enumerate(folds):
        fit = np.setdiff1d(np.arange(len(y)), held_out)
        scaler, b = standardize(X[fit]), y[fit].mean()           # preprocessing refitted inside the fold
        W = path(method, scaler(X[fit]), y[fit] - b, grid * len(fit) / len(y))   # same penalty per row
        predictions = b + scaler(X[held_out]).dot(W.T)           # (held-out rows, len(grid))
        errors[k] = ((y[held_out][:, None] - predictions) ** 2).mean(axis=0)
    return errors.mean(axis=0)


GRIDS = {"ridge": np.logspace(4, -2, 31), "lasso": np.logspace(3.4, 0.4, 31)}


def fit_all(X, y, rng):
    folds = np.array_split(rng.permutation(len(y)), 5)
    scaler, b = standardize(X), y.mean()
    Z, y_c = scaler(X), y - b
    fits = {"ols": (0.0, np.linalg.lstsq(Z, y_c, rcond=None)[0], "-")}
    for method, grid in GRIDS.items():
        cv = cross_validate(method, X, y, grid, folds)
        best = int(np.argmin(cv))
        fits[method] = (grid[best], path(method, Z, y_c, grid)[best], f"{cv[best]:.1f}")
    return scaler, b, fits


def hand_example():
    Z = 0.5 * np.array([[1, 1], [1, -1], [-1, 1], [-1, -1]])     # orthonormal, centered columns
    y_c = np.array([8.0, 6.0, 3.0, 3.0]) - 5.0
    print("hand example: ols", Z.T @ y_c, "ridge", ridge(Z, y_c, 1.5), "lasso", lasso(Z, y_c, 1.5))


def main():
    rng = np.random.default_rng(SEED)
    X, y = make_days(40, rng)
    X_test, y_test = make_days(2000, rng)
    scaler, b, fits = fit_all(X, y, rng)
    Z, y_c = scaler(X), y - b
    print(f"corr(temp_a, temp_b) = {np.corrcoef(X[:, 0], X[:, 1])[0, 1]:.3f}, cond(Z) = {np.linalg.cond(Z):.1f}, "
          f"lambda_max = {np.abs(Z.T @ y_c).max():.1f}")
    print("model   lambda  cv_mse  train_mse  test_mse  ||w||_2  nonzero |  temp_a  temp_b    wind     sun  people")
    for name, (lam, w, cv) in fits.items():
        mse = [np.mean((t - b - scaler(F).dot(w)) ** 2) for F, t in ((X, y), (X_test, y_test))]
        print(f"{name:<6}{lam:8.2f}{cv:>8}{mse[0]:11.1f}{mse[1]:10.1f}{np.linalg.norm(w):9.2f}"
              f"{np.count_nonzero(w):9d} |" + "".join(f"{v:8.2f}" for v in w[:5]))
    lam_r, lam_l, w_l = fits["ridge"][0], fits["lasso"][0], fits["lasso"][1]
    s2 = np.linalg.svd(Z, compute_uv=False) ** 2
    print(f"ridge shrink factors: largest {s2[0] / (s2[0] + lam_r):.3f}, smallest {s2[-1] / (s2[-1] + lam_r):.3f}, "
          f"df = {np.sum(s2 / (s2 + lam_r)):.1f}")
    corr = Z.T @ (y_c - Z @ w_l)                                 # optimality: = lam * sign(w_j) or |.| <= lam
    active = w_l != 0
    print(f"lasso check: active gap {np.abs(corr - lam_l * np.sign(w_l))[active].max():.1e}, "
          f"inactive max {np.abs(corr[~active]).max():.2f} <= {lam_l:.2f}")
    lasso_path = path("lasso", Z, y_c, GRIDS["lasso"])
    print("largest lambda with a nonzero weight:",
          ", ".join(f"{n} {GRIDS['lasso'][np.argmax(lasso_path[:, j] != 0)]:.0f}" for j, n in enumerate(NAMES[:5])),
          f"| log channels {GRIDS['lasso'][np.argmax((lasso_path[:, 5:] != 0).any(axis=1))]:.0f}")
    print("lasso keeps:", ", ".join(np.array(NAMES)[active]))

    counts, one_thermometer = np.zeros(len(NAMES)), 0            # resample days, same penalty
    for _ in range(200):
        rows = rng.integers(0, len(y), len(y))
        w = lasso(standardize(X[rows])(X[rows]), y[rows] - y[rows].mean(), lam_l)
        counts += w != 0
        one_thermometer += (w[0] != 0) != (w[1] != 0)
    share = counts / 200
    print("bootstrap selection share:", ", ".join(f"{n} {p:.2f}" for n, p in zip(NAMES[:5], share)),
          f"| log channels {share[5:].min():.2f} to {share[5:].max():.2f} | one thermometer {one_thermometer / 200:.2f}")

    scores = []                                                  # repeat everything on fresh training sets
    for _ in range(40):
        X_new, y_new = make_days(40, rng)
        scaler, b, fits = fit_all(X_new, y_new, rng)
        scores.append([np.mean((y_test - b - scaler(X_test).dot(w)) ** 2) for _, w, _ in fits.values()])
    scores = np.array(scores)
    print("40 training sets, mean test MSE: ols %.1f, ridge %.1f, lasso %.1f" % tuple(scores.mean(axis=0)))
    print(f"ridge beats ols in {np.mean(scores[:, 1] < scores[:, 0]):.2f}, "
          f"lasso beats ridge in {np.mean(scores[:, 2] < scores[:, 1]):.2f}")
    print("numpy", np.__version__)


if __name__ == "__main__":
    hand_example()
    main()
~~~

Running the script with Python 3.11.4 and NumPy 2.0.2 printed the following output.

~~~text
hand example: ols [4. 1.] ridge [1.6 0.4] lasso [2.5 0. ]
corr(temp_a, temp_b) = 0.977, cond(Z) = 16.2, lambda_max = 1504.4
model   lambda  cv_mse  train_mse  test_mse  ||w||_2  nonzero |  temp_a  temp_b    wind     sun  people
ols       0.00       -      165.6     818.2    45.90       20 |  -21.89  -16.33   22.80  -10.85  -21.04
ridge     6.31   706.8      210.0     729.2    37.58       20 |  -16.28  -16.98   17.88   -7.24  -17.71
lasso   125.89   507.7      298.4     521.9    38.48        8 |  -11.47  -25.19   20.70   -4.31  -16.14
ridge shrink factors: largest 0.946, smallest 0.063, df = 15.3
lasso check: active gap 4.8e-04, inactive max 125.69 <= 125.89
largest lambda with a nonzero weight: temp_a 794, temp_b 1259, wind 794, sun 200, people 794 | log channels 200
lasso keeps: temp_a, temp_b, wind, sun, people, log_01, log_02, log_03
bootstrap selection share: temp_a 0.68, temp_b 0.95, wind 1.00, sun 0.82, people 1.00 | log channels 0.11 to 0.64 | one thermometer 0.37
40 training sets, mean test MSE: ols 922.1, ridge 776.4, lasso 610.7
ridge beats ols in 0.78, lasso beats ridge in 1.00
numpy 2.0.2
~~~

The condition number is only 16.2, so rounding error is negligible and the OLS problem is statistical. Moving from OLS to ridge to the Lasso raises training MSE from 165.6 to 210.0 to 298.4 and lowers test MSE from 818.2 to 729.2 to 521.9. The noise variance of 400 and the thermometer errors put the floor near 420. The ridge shrinkage factors run from 0.946 to 0.063, and its 20 weights use 15.3 effective degrees of freedom. The Lasso solution satisfies the optimality conditions to within the solver tolerance.

The thermometer weights behave as predicted. Ridge gives them nearly equal values, −16.28 and −16.98, and the Lasso gives −11.47 and −25.19. Figure 3 shows the full paths.

<figure>
  <img src="/images/ai/ridge-regression-lasso/coefficient-paths-en.svg" alt="Two line charts of standardized coefficients against log10 lambda. Left, ridge from minus 2 to 4: all curves shrink smoothly toward zero, and the two thermometer curves merge near minus 17. Right, Lasso from 0.4 to 3.4: gray curves of unrelated channels and the sun reach exactly zero by about 2.4, thermometer A, wind, and people reach zero just below 3, and thermometer B is last at about 3.2." width="480" height="392">
  <figcaption>Figure 3. Measured coefficient paths on the 40 training days. Dashed vertical lines mark the penalties chosen by cross-validation, 6.31 for ridge and 125.89 for the Lasso. Ridge weights fade together, and Lasso weights reach exactly zero one after another.</figcaption>
</figure>

As `λ` grows, the Lasso removes thermometer A while keeping thermometer B: on the script's grid, B is the only nonzero weight at 1,000 and 1,259. At the cross-validated penalty it keeps all five relevant channels and three irrelevant ones. No grid value separates the two groups, because the sun channel enters at the same penalty, 200, as the first log channels. Cross-validation selects for prediction error, which can favor keeping a few noise features.

The selection is also unstable. Across the resamples, wind and people are always selected, thermometer A in 68% of fits, and individual log channels in 11% to 64%. In 37% of fits exactly one thermometer survives. Over 40 fresh training sets, mean test MSE is 922.1 for OLS, 776.4 for ridge, and 610.7 for the Lasso, and the Lasso beats ridge every time. That ranking reflects a generator in which 15 of 20 channels are irrelevant. With many small, genuine effects, ridge can win.

## Choosing a method and checking it

<div class="table-scroll" role="region" aria-label="Conditions for choosing OLS, ridge, or Lasso" tabindex="0">

| Condition | OLS | Ridge | Lasso |
| --- | --- | --- | --- |
| Signal | Few features, all plausibly relevant | Many small or moderate effects | A few strong effects among many irrelevant features |
| Collinearity | High variance; not unique if rank deficient | Unique; shares weight across the group | May keep one of a group, and the choice can vary |
| `d` relative to `n` | Needs `d` well below `n` | Works for `d > n` | Works for `d > n`; at most `n` nonzero weights |
| Reading the weights | Unbiased if the linear model holds | Biased; all features stay | Biased; short feature list |
| Computation | QR or SVD | One SVD serves every `λ` | Iterative; warm starts along the `λ` grid |

</div>

Several mistakes recur. Skipping standardization makes the result depend on units. Standardizing before splitting lets validation rows influence the preprocessing. Both penalties bias the weights toward zero, so OLS standard errors and p-values do not apply to them, and computing OLS p-values on the features the Lasso selected ignores the search that selected them. A selected feature is a useful predictor in this sample. It need not be a cause, and an omitted feature may matter just as much: here both thermometers are readings of the temperature that drives heating, and moving a thermometer indoors would not warm the building.

When a model supports decisions in medicine, credit, or safety, report selection frequencies across resamples along with held-out error for relevant subgroups. Have a domain expert review the selected features before anyone acts on them, validate on data from a later period or another site, and keep a person authorized to override the model.

## Learning checks

- Standardize with training statistics, leave the intercept unpenalized, and state how the loss is scaled before comparing values of `λ`.
- Ridge multiplies the OLS coefficient along each singular direction by `σ_j²/(σ_j² + λ)`. It has a unique solution for every `λ > 0`.
- The Lasso soft-thresholds: its pull stays at `λ` near zero, so weak coefficients become exactly zero. Coordinate descent applies this rule one weight at a time.
- Ridge shares weight among correlated features. The Lasso may pick one of them, and resampling shows how stable that pick is.

### Exercises

1. Features are orthonormal and the OLS estimate is `z = (−3, 0.5, 2)`. Compute the ridge and Lasso estimates for `λ = 1`. Then find the smallest `λ` at which every Lasso weight is zero, and explain why ridge has no such finite value.
2. A colleague standardizes all rows of a dataset, splits it into five folds, appends a column of ones, and solves `(XᵀX + λI)w = Xᵀy` with the identity matrix covering the ones column. When the targets are converted from °C to kelvin by adding 273.15, the predictions rise by a smaller amount. Identify both errors. For one fit with `n = 40`, centered features, and `λ = 10`, calculate how much the fitted intercept rises.
3. A Lasso fitted to 300 patients and 2,000 biomarkers selects 12 biomarkers. The team wants to (a) describe the 12 as causes of the disease, (b) stop measuring the other 1,988, and (c) report the cross-validation error at the chosen `λ` as the expected error on new patients. Assess each proposal and state what evidence you would request.

### Answer guidance

1. Ridge divides by `1 + λ = 2`, which gives `(−1.5, 0.25, 1)`. The Lasso gives `(−2, 0, 1)`, because `|0.5| ≤ 1`. All Lasso weights are zero from `λ = max_j |z_j| = 3`. The ridge weight `z_j/(1 + λ)` is nonzero for every finite `λ` when `z_j ≠ 0`.
2. The first error is leakage: means and standard deviations were computed with the validation rows, so they must be recomputed in each fold's training rows. The second is the penalized intercept. With centered features its equation is `(n + λ)b = nȳ`, so `b = 40ȳ/50 = 0.8ȳ`. Adding 273.15 to every target raises `b` by `0.8 × 273.15 = 218.52`, which is 54.63 too little. Removing the ones column from the penalty, or centering `y` and adding `ȳ` back, fixes it.
3. (a) Selection shows predictive association given the other measured biomarkers. Causal claims need an experiment or a causal study design. (b) Correlated biomarkers can replace one another, so an unselected one may carry the same information. Request selection frequencies across resamples and a refit without each selected biomarker, and examine groups of correlated biomarkers. (c) The chosen `λ` minimizes that error over the grid, so the minimum tends to be optimistic. Request nested cross-validation or an untouched test set, then validation at another hospital with results by patient subgroup and clinical review before use.

### References

- scikit-learn developers. [`sklearn.linear_model.Ridge`](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Ridge.html) and [`sklearn.linear_model.Lasso`](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Lasso.html). API reference. Consulted for how each objective scales the loss and the penalty.

### Further reading

- Arthur E. Hoerl and Robert W. Kennard (1970). [Ridge Regression: Biased Estimation for Nonorthogonal Problems](https://doi.org/10.1080/00401706.1970.10488634). *Technometrics* 12(1), 55–67.
- Robert Tibshirani (1996). [Regression Shrinkage and Selection via the Lasso](https://doi.org/10.1111/j.2517-6161.1996.tb02080.x). *Journal of the Royal Statistical Society, Series B* 58(1), 267–288.
- Hui Zou and Trevor Hastie (2005). [Regularization and Variable Selection via the Elastic Net](https://doi.org/10.1111/j.1467-9868.2005.00503.x). *Journal of the Royal Statistical Society, Series B* 67(2), 301–320.
- Jerome Friedman, Trevor Hastie, and Robert Tibshirani (2010). [Regularization Paths for Generalized Linear Models via Coordinate Descent](https://doi.org/10.18637/jss.v033.i01). *Journal of Statistical Software* 33(1).
- Trevor Hastie, Robert Tibshirani, and Jerome Friedman (2009). [*The Elements of Statistical Learning*](https://hastie.su.domains/ElemStatLearn/), 2nd edition, Springer. Section 3.4, Shrinkage Methods.

Ridge and the Lasso change how the weights of a linear model are estimated, and its output is still an unbounded real number. The next section, *Logistic Regression and Probability Prediction*, passes the same linear score through a function that returns a probability for a discrete class, where these penalties apply again.
