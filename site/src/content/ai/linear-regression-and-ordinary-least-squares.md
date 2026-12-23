---
title: "Linear Regression and Ordinary Least Squares"
description: "Derive the least-squares solution from squared error, read it as an orthogonal projection and as a Gaussian maximum likelihood estimate, and compute it stably with QR and SVD in NumPy."
date: 2026-12-22T23:55:00Z
topic: "Regression and Classification Models"
order: 26
lang: en
socialTitle: "Linear Regression and Ordinary Least Squares"
socialDescription: "Derive the normal equations, see least squares as a projection, and measure how collinearity affects variance and precision."
tags: [artificial-intelligence, machine-learning, linear-regression, least-squares, numerical-linear-algebra]
draft: false
---

A data platform team predicts how many minutes each nightly batch job will run from its input size in gigabytes, its number of partitions, and the fraction of reads served from cache. A linear model fitted to last month's jobs is accurate to within a few minutes. Then an engineer adds the number of input records, which grows almost in proportion to input size. The predictions barely change, but after the next refit the record-count weight turns negative, as though more records made a job faster. Both behaviors come from ordinary least squares, and this section explains each of them.

This section opens the chapter on regression and classification models. It uses the empirical risk view from [Hypothesis Spaces, Loss Functions, and Empirical Risk](/ai/hypothesis-spaces-loss-functions-and-empirical-risk/), the train and test discipline from [Implementing a Complete Learning Pipeline from Scratch](/ai/complete-learning-pipeline-from-scratch/), and the matrix calculus, rank, singular value decomposition (SVD), and maximum likelihood estimation covered in Part II. After working through it, you should be able to do four things.

- Write linear regression in matrix form, derive the normal equations, and state when the solution is unique.
- Interpret the fit as an orthogonal projection and as a Gaussian maximum likelihood estimate, and derive the mean and covariance of the weights.
- Explain why libraries solve least squares with QR or SVD, and measure how correlated features inflate variance and rounding error.
- Evaluate a fit with held-out MAE, RMSE, and R², and check the assumptions the algorithm never tests.

## The model and its matrix form

Each example `i = 1, …, n` has a feature vector `xᵢ ∈ ℝᵈ` and a real-valued target `yᵢ`. In the batch-job data, `d = 3`: `xᵢ` holds the size, partition count, and cache-hit fraction of job `i`, and `yᵢ` is its runtime in minutes. A linear regression model predicts with an intercept `w₀` plus a weighted sum of the features. Prepending a constant 1 to every feature vector moves the intercept into the weight vector, and stacking the `n` augmented rows gives the **design matrix** `X`.

~~~math
\begin{gathered}
\hat y_i=w_0+\sum_{j=1}^{d}w_j x_{ij},\\
X=\begin{bmatrix}1&x_1^\top\\ \vdots&\vdots\\ 1&x_n^\top\end{bmatrix}\in\mathbb R^{n\times(d+1)},\\
\hat y=Xw.
\end{gathered}
~~~

The vector `w ∈ ℝᵈ⁺¹` collects the intercept and the `d` feature weights, `y ∈ ℝⁿ` stacks the targets, and `ŷ = Xw` stacks the `n` predictions. The word linear refers to the parameters: each prediction is a linear function of `w`. The features may be nonlinear transformations of raw inputs. Replacing `xᵢ` by `φ(xᵢ) = (xᵢ, xᵢ², log xᵢ)` changes only the columns of `X`, and every result below still holds with `d` equal to the number of transformed features. A model such as `w₁ exp(w₂x)` is nonlinear in its parameters and needs iterative methods outside this section.

## Squared error and the normal equations

For a candidate `w`, the **residual vector** `r = y − Xw` holds one signed error per example. Ordinary least squares (OLS) chooses `w` to minimize the residual sum of squares `S(w)`. Squaring counts errors of either sign, charges large errors more than small ones, and makes `S` a quadratic function of `w` with an exact minimizer.

~~~math
\begin{aligned}
S(w)&=\lVert y-Xw\rVert_2^2=\sum_{i=1}^{n}(y_i-\hat y_i)^2\\
&=(y-Xw)^\top(y-Xw)\\
&=y^\top y-2w^\top X^\top y+w^\top X^\top Xw.
\end{aligned}
~~~

The middle term combines `yᵀXw` and `wᵀXᵀy`, two equal scalars. The matrix `XᵀX` is `(d + 1) × (d + 1)` and `Xᵀy` has `d + 1` entries. Differentiating with the rules `∇(wᵀa) = a` and `∇(wᵀAw) = 2Aw` for a symmetric matrix `A`, then setting the gradient to zero, gives the condition for a minimizer `ŵ`.

~~~math
\begin{aligned}
\nabla_w S(w)&=-2X^\top y+2X^\top Xw\\
&=-2X^\top(y-Xw),\\
\nabla_w S(\hat w)=0&\iff X^\top X\,\hat w=X^\top y.
\end{aligned}
~~~

These `d + 1` linear equations are the **normal equations**. A zero gradient marks a minimum only if `S` curves upward in every direction `v ∈ ℝᵈ⁺¹`, which the constant Hessian confirms.

~~~math
\begin{gathered}
H=\nabla_w^2 S=2X^\top X,\\
v^\top Hv=2\lVert Xv\rVert_2^2\ge 0,\\
\operatorname{rank}(X)=d+1\;\Rightarrow\;\hat w=(X^\top X)^{-1}X^\top y.
\end{gathered}
~~~

Because `H` is positive semidefinite, `S` is convex and every solution of the normal equations is a global minimizer. The inequality is strict for every nonzero `v` exactly when `Xv ≠ 0` for all `v ≠ 0`, that is, when the columns of `X` are linearly independent and `rank(X) = d + 1`. Then `XᵀX` is positive definite and invertible, and the minimizer is unique. Full column rank requires at least `d + 1` examples, and it fails whenever one column is a linear combination of others, as with a temperature recorded in both Celsius and Fahrenheit. Then infinitely many weight vectors share the smallest value of `S`.

Four jobs with input sizes of 1, 2, 3, and 4 GB ran for 3, 5, 6, and 9 minutes. With the column of ones, `X` is `4 × 2`, and the normal equations form a `2 × 2` system.

~~~math
\begin{gathered}
X^\top X=\begin{bmatrix}4&10\\10&30\end{bmatrix},\qquad X^\top y=\begin{bmatrix}23\\67\end{bmatrix},\\
\hat w=\frac{1}{20}\begin{bmatrix}30&-10\\-10&4\end{bmatrix}\begin{bmatrix}23\\67\end{bmatrix}=\begin{bmatrix}1.0\\1.9\end{bmatrix}.
\end{gathered}
~~~

The entries of `XᵀX` are `n = 4`, `Σxᵢ = 10`, and `Σxᵢ² = 30`, and those of `Xᵀy` are `Σyᵢ = 23` and `Σxᵢyᵢ = 67`. The determinant is `4 · 30 − 10² = 20`. The fitted line `ŷ = 1.0 + 1.9x` predicts 2.9, 4.8, 6.7, and 8.6 minutes, leaving residuals 0.1, 0.2, −0.7, and 0.4. The residuals sum to zero, the products `xᵢrᵢ` also sum to zero (`0.1 + 0.4 − 2.1 + 1.6 = 0`), and the residual sum of squares is 0.70.

## The geometry of the fit

The two zero sums are the normal equations rewritten as `Xᵀ(y − Xŵ) = 0`: the residual is orthogonal to every column of `X`. Treat `y` as one point in `ℝⁿ`. As `w` varies, the vectors `Xw` fill the **column space** `col(X)`, a subspace of dimension `rank(X)`. OLS picks the point of `col(X)` closest to `y`, which is the foot of the perpendicular dropped from `y`. Figure 1 draws the case `n = 3`, where `col(X)` is a plane through the origin.

<figure>
  <img src="/images/ai/linear-regression-ols/projection-geometry-en.svg" alt="A plane labeled col(X) contains the origin and the fitted vector y-hat equals X w-hat. The target vector y points out of the plane, and a dashed residual vector r equals y minus y-hat drops from y to y-hat at a right angle, labeled X transpose r equals 0." width="480" height="320">
  <figcaption>Figure 1. Least squares in the space of target vectors. The fitted vector ŷ is the point of col(X) closest to y, so the residual r meets the plane at a right angle.</figcaption>
</figure>

When `X` has full column rank, the map from `y` to `ŷ` is a matrix called the **projection matrix**, also known as the hat matrix.

~~~math
\begin{gathered}
\hat y=X\hat w=P_X\,y,\\
P_X=X(X^\top X)^{-1}X^\top\in\mathbb R^{n\times n},\\
P_X^2=P_X=P_X^\top.
\end{gathered}
~~~

Projecting a second time changes nothing, which is the meaning of `P_X² = P_X`. The column of ones lies in `col(X)`, so orthogonality to that column means the residuals have mean zero and the fitted values have the same mean `ȳ` as the targets. Subtracting `ȳ1` from `y` and `ŷ` leaves a right triangle with legs `ŷ − ȳ1` and `r`, and the Pythagorean theorem splits the total sum of squares (TSS) into an explained part (ESS) and the residual sum of squares (RSS). The coefficient of determination `R²` is defined from this split.

~~~math
\begin{gathered}
\underbrace{\lVert y-\bar y\mathbf 1\rVert_2^2}_{\text{TSS}}=\underbrace{\lVert \hat y-\bar y\mathbf 1\rVert_2^2}_{\text{ESS}}+\underbrace{\lVert r\rVert_2^2}_{\text{RSS}},\\
R^2=1-\frac{\text{RSS}}{\text{TSS}}.
\end{gathered}
~~~

In the hand example, `ȳ = 5.75`, TSS is 18.75, RSS is 0.70, and `R² = 1 − 0.70/18.75 ≈ 0.963`, the fraction of the target's variation around its mean that the fit accounts for. It has three limits. Adding a column, even pure noise, cannot increase training RSS, so training `R²` never falls as features are added. A high `R²` says nothing about causation or about patterns left in the residuals. On held-out data the decomposition fails, and `R²` is negative when the model predicts worse than the training mean.

## A statistical model for the noise

To describe how far `ŵ` may fall from the weights that generated the data, assume a **linear Gaussian model** `y = Xw* + ε` with `ε ~ N(0, σ²Iₙ)`. Here `X` is treated as fixed, `w* ∈ ℝᵈ⁺¹` holds the unknown true weights, `σ²` is the noise variance, and the `n` noise terms are independent with mean zero. The log-likelihood of `w` and `σ²` is the logarithm of a product of `n` normal densities.

~~~math
\begin{aligned}
\log p(y\mid X,w,\sigma^2)&=-\frac{n}{2}\log(2\pi\sigma^2)\\
&\quad-\frac{1}{2\sigma^2}\lVert y-Xw\rVert_2^2.
\end{aligned}
~~~

For any fixed `σ²`, the only term that depends on `w` is `−S(w)/(2σ²)`, so maximizing the likelihood over `w` returns the OLS solution. Setting the derivative with respect to `σ²` to zero gives `σ̂² = S(ŵ)/n`. That estimate is biased downward because `ŵ` was fitted to the same noise, and dividing by `n − d − 1` instead gives an unbiased estimate. Substituting the model into the closed form separates the true weights from a noise term.

~~~math
\begin{gathered}
\hat w=(X^\top X)^{-1}X^\top(Xw^\star+\varepsilon)\\
=w^\star+(X^\top X)^{-1}X^\top\varepsilon,\\
\mathbb E[\hat w]=w^\star,\qquad \operatorname{Cov}(\hat w)=\sigma^2(X^\top X)^{-1}.
\end{gathered}
~~~

The expectation follows from `E[ε] = 0`, so OLS is unbiased. The covariance follows from `Cov(Aε) = A Cov(ε) Aᵀ` with `A = (XᵀX)⁻¹Xᵀ`, because `σ²AAᵀ = σ²(XᵀX)⁻¹`. Both results require only zero-mean, uncorrelated noise with constant variance; the Gaussian assumption matters for likelihood-based intervals and tests. Under the same conditions, the Gauss–Markov theorem states that OLS has the smallest variance among unbiased estimators that are linear in `y`.

The covariance shows that the uncertainty of `ŵ` depends on the design as well as on `σ²`. Take two standardized features with sample correlation `ρ`. After centering, which separates them from the intercept, their block of `XᵀX` is `n[[1, ρ], [ρ, 1]]`, and inverting that block gives the variances below.

~~~math
\begin{gathered}
\operatorname{Var}(\hat w_1)=\operatorname{Var}(\hat w_2)=\frac{\sigma^2}{n}\cdot\frac{1}{1-\rho^2},\\
\operatorname{Var}(\hat w_1+\hat w_2)=\frac{2\sigma^2}{n(1+\rho)}.
\end{gathered}
~~~

The factor `1/(1 − ρ²)` is the **variance inflation factor** for this two-feature case. At `ρ = 0.99` it is about 50, so the standard deviation of each weight grows about sevenfold. The variance of the sum shrinks as `ρ` grows: the data say much about the combined effect of two features that move together and little about how to divide it between them. This is the mechanism behind the opening sign flip.

## Solving the normal equations in floating point

Numerical libraries avoid forming and inverting `XᵀX`, because forming it squares the sensitivity of the problem. The **condition number** `κ₂(X) = σ_max/σ_min` is the ratio of the largest to the smallest singular value of `X`, and it bounds how much a small relative change in the inputs can be magnified in the solution. With the thin SVD `X = UΣVᵀ`, where `U` is `n × (d + 1)` with orthonormal columns, `Σ` is diagonal and positive, and `V` is orthogonal, the squaring is visible directly.

~~~math
\begin{gathered}
X^\top X=V\Sigma U^\top U\Sigma V^\top=V\Sigma^2V^\top,\\
\kappa_2(X^\top X)=\frac{\sigma_{\max}^2}{\sigma_{\min}^2}=\kappa_2(X)^2.
\end{gathered}
~~~

Double precision carries about 16 significant decimal digits, and a solve with condition number `κ` can lose about `log₁₀ κ` of them. Forming `XᵀX` therefore risks losing `2 log₁₀ κ₂(X)` digits, and at `κ₂(X) = 10⁸` none remain reliable.

Two alternatives work on `X` directly. The **QR decomposition** writes `X = QR`, where `Q` is `n × (d + 1)` with orthonormal columns and `R` is `(d + 1) × (d + 1)` upper triangular. Substituting into the normal equations and using `QᵀQ = I` gives a triangular system.

~~~math
R^\top Q^\top Q R\,\hat w=R^\top Q^\top y\;\Longrightarrow\;R\,\hat w=Q^\top y.
~~~

Canceling `Rᵀ` is valid when `R` is invertible, which is the full-rank case. Back substitution solves the triangular system, and `κ₂(R) = κ₂(X)`, so nothing is squared. The SVD route computes `ŵ = VΣ⁺Uᵀy`, where `Σ⁺` inverts the singular values above a cutoff and sets the others to zero. `np.linalg.lstsq` takes this route. In NumPy 2, its default cutoff is machine precision times `max(n, d + 1)` times the largest singular value, and when `X` is rank deficient it returns the minimizer with the smallest norm `‖w‖₂`. The SVD costs more arithmetic than QR and also reports the singular values, which diagnose near rank deficiency. When residuals are large, the least-squares problem itself has a `κ₂(X)²` sensitivity term, so the experiment below uses an exact fit to isolate the algorithm.

## Worked example: synthetic batch-job runtimes

The following illustrative experiment uses synthetic data generated by the script, so the true weights are known. It compares the three solvers and checks orthogonality and held-out error on well-conditioned data, measures how much correlated features make the weights vary across noise draws, and measures how much accuracy each solver loses as two columns become nearly identical.

The batch-job generator draws 200 jobs, with runtime `6 + 1.2·size − 0.15·partitions − 20·cache` minutes plus Gaussian noise of standard deviation 3, and splits 150 training jobs from 50 test jobs before any fit. The variance experiment fixes a design with `n = 50` and feature correlation `ρ = 0` or `0.99`, then refits under 2,000 noise draws with `σ = 1` and true weights `(0, 2, 1)`. The precision experiment uses noiseless targets `y = Xw` with `w = (1, 2, 3)`, so every error comes from arithmetic; its second feature column equals the first plus `δ` times Gaussian noise. The script needs Python 3 and NumPy and reads no files.

~~~python
import numpy as np

SEED = 12


def design(features):
    """Prepend a column of ones so that w[0] is the intercept."""
    return np.column_stack([np.ones(len(features)), features])   # (n, d+1)


def fit_inverse(X, y):
    return np.linalg.inv(X.T @ X) @ (X.T @ y)                    # explicit (X^T X)^{-1}; for comparison only


def fit_qr(X, y):
    Q, R = np.linalg.qr(X)                                       # Q: (n, d+1), R: (d+1, d+1) upper triangular
    return np.linalg.solve(R, Q.T @ y)


def fit_svd(X, y):
    return np.linalg.lstsq(X, y, rcond=None)[0]                  # SVD-based least squares


def metrics(y, y_hat):
    r = y - y_hat
    sse = r @ r
    return np.mean(np.abs(r)), np.sqrt(sse / len(y)), 1.0 - sse / np.sum((y - y.mean()) ** 2)


def hand_example():
    X = design(np.array([1.0, 2.0, 3.0, 4.0]))                   # input size in GB, shape (4, 2)
    y = np.array([3.0, 5.0, 6.0, 9.0])                           # runtime in minutes
    w = np.linalg.solve(X.T @ X, X.T @ y)                        # normal equations on a 2 x 2 system
    r = y - X @ w
    print("hand example: w =", np.round(w, 6), "residuals =", np.round(r, 6))
    print(f"hand example: RSS = {r @ r:.4f}, R^2 = {metrics(y, X @ w)[2]:.4f}")


def make_jobs(n, rng):
    """Synthetic nightly batch jobs: runtime in minutes from three job properties."""
    size_gb = rng.uniform(5, 50, n)
    partitions = rng.integers(4, 33, n).astype(float)
    cache_hit = rng.uniform(0.0, 0.9, n)
    noise = rng.normal(0.0, 3.0, n)                              # sigma = 3 minutes
    runtime = 6.0 + 1.2 * size_gb - 0.15 * partitions - 20.0 * cache_hit + noise
    return np.column_stack([size_gb, partitions, cache_hit]), runtime


def worked_example():
    rng = np.random.default_rng(SEED)
    F, y = make_jobs(200, rng)
    order = rng.permutation(len(y))
    train, test = order[:150], order[150:]                       # split before any fitting
    X_train, X_test = design(F[train]), design(F[test])          # (150, 4), (50, 4)
    w = fit_svd(X_train, y[train])
    print("w (svd) =", np.round(w, 3))
    print("max |w_inverse - w_svd| = %.1e, max |w_qr - w_svd| = %.1e" % (
        np.abs(fit_inverse(X_train, y[train]) - w).max(), np.abs(fit_qr(X_train, y[train]) - w).max()))
    r = y[train] - X_train @ w
    scale = np.linalg.norm(X_train, axis=0) * np.linalg.norm(r)  # Cauchy-Schwarz bound on each |x_j^T r|
    print(f"max |X^T r| / (|x_j| |r|) = {np.max(np.abs(X_train.T @ r) / scale):.1e}, "
          f"mean residual = {r.mean():.1e}, cond(X_train) = {np.linalg.cond(X_train):.1f}")
    for name, X_part, y_part in [("train", X_train, y[train]), ("test", X_test, y[test])]:
        print("%-5s MAE = %.3f, RMSE = %.3f, R^2 = %.3f" % (name, *metrics(y_part, X_part @ w)))
    print("mean-only baseline, test: MAE = %.3f, RMSE = %.3f, R^2 = %.3f"
          % metrics(y[test], np.full(len(test), y[train].mean())))


def variance_experiment(rho, n=50, sigma=1.0, repeats=2000):
    """Refit the same design under fresh noise to measure how much each weight moves."""
    rng = np.random.default_rng(SEED + 1)
    z1, z2 = rng.normal(size=(2, n))
    X = design(np.column_stack([z1, rho * z1 + np.sqrt(1 - rho**2) * z2]))   # (n, 3)
    w_true = np.array([0.0, 2.0, 1.0])
    W = np.array([fit_svd(X, X @ w_true + rng.normal(0.0, sigma, n)) for _ in range(repeats)])
    theory = sigma * np.sqrt(np.diag(np.linalg.inv(X.T @ X)))    # sqrt of diag of sigma^2 (X^T X)^{-1}
    print(f"rho = {rho}: sample corr = {np.corrcoef(X[:, 1], X[:, 2])[0, 1]:.3f}, "
          f"cond(X) = {np.linalg.cond(X):.1f}")
    print("  sd of w1, w2: measured", np.round(W[:, 1:].std(axis=0), 3), "theory", np.round(theory[1:], 3))
    print(f"  sd of w1 + w2 = {np.std(W[:, 1] + W[:, 2]):.3f}, share of fits with w2 < 0 = {np.mean(W[:, 2] < 0):.3f}")
    return X, W


def precision_experiment():
    """Noiseless targets, so the exact least-squares answer is w_true."""
    rng = np.random.default_rng(SEED + 2)
    t, u = rng.uniform(0.0, 1.0, 100), rng.normal(size=100)
    w_true = np.array([1.0, 2.0, 3.0])
    print("delta   cond(X)   cond(X^T X)  err_inverse  err_qr   err_svd")
    for delta in [1e-1, 1e-3, 1e-5, 1e-7]:
        X = design(np.column_stack([t, t + delta * u]))          # second column nearly copies the first
        y = X @ w_true
        errs = [np.linalg.norm(fit(X, y) - w_true) / np.linalg.norm(w_true)
                for fit in (fit_inverse, fit_qr, fit_svd)]
        print(f"{delta:<7.0e} {np.linalg.cond(X):8.2e} {np.linalg.cond(X.T @ X):10.2e}"
              f"   {errs[0]:9.1e} {errs[1]:9.1e} {errs[2]:9.1e}")


if __name__ == "__main__":
    hand_example()
    worked_example()
    variance_experiment(0.0)
    variance_experiment(0.99)
    precision_experiment()
    print("numpy", np.__version__)
~~~

Running the script with Python 3.11.4 and NumPy 2.0.2 printed the following output.

~~~text
hand example: w = [1.  1.9] residuals = [ 0.1  0.2 -0.7  0.4]
hand example: RSS = 0.7000, R^2 = 0.9627
w (svd) = [  6.939   1.198  -0.196 -20.513]
max |w_inverse - w_svd| = 8.0e-14, max |w_qr - w_svd| = 3.6e-14
max |X^T r| / (|x_j| |r|) = 6.7e-15, mean residual = -1.7e-14, cond(X_train) = 164.2
train MAE = 2.311, RMSE = 2.922, R^2 = 0.973
test  MAE = 2.576, RMSE = 3.368, R^2 = 0.964
mean-only baseline, test: MAE = 15.452, RMSE = 17.770, R^2 = -0.004
rho = 0.0: sample corr = 0.051, cond(X) = 1.3
  sd of w1, w2: measured [0.135 0.151] theory [0.138 0.15 ]
  sd of w1 + w2 = 0.201, share of fits with w2 < 0 = 0.000
rho = 0.99: sample corr = 0.992, cond(X) = 16.0
  sd of w1, w2: measured [1.07 1.07] theory [1.067 1.062]
  sd of w1 + w2 = 0.135, share of fits with w2 < 0 = 0.184
delta   cond(X)   cond(X^T X)  err_inverse  err_qr   err_svd
1e-01   1.89e+01   3.57e+02     3.8e-14   9.8e-16   7.9e-16
1e-03   1.87e+03   3.48e+06     5.8e-12   4.8e-14   3.8e-14
1e-05   1.87e+05   3.48e+10     2.3e-06   6.6e-12   4.7e-14
1e-07   1.87e+07   3.47e+14     1.9e-02   7.0e-11   6.0e-12
numpy 2.0.2
~~~

The hand example reproduces `ŵ = (1.0, 1.9)` and RSS 0.70. On the batch-job data, `κ₂(X) = 164.2`, and the three solvers agree to within `8.0 × 10⁻¹⁴`. Each entry of `Xᵀr`, scaled by the norms of its column and of `r`, is at most `6.7 × 10⁻¹⁵`, and the residual mean is `−1.7 × 10⁻¹⁴`: orthogonality holds up to rounding. The fitted weights (6.939, 1.198, −0.196, −20.513) lie close to the generating values (6, 1.2, −0.15, −20). Training RMSE 2.922 and test RMSE 3.368 sit near the noise standard deviation of 3 minutes, the floor for any model's expected error on this data. The test `R²` of 0.964 compares with −0.004 for the mean-only baseline, whose test MAE of 15.452 minutes is six times the model's 2.576.

With uncorrelated features (sample correlation 0.051), the standard deviations of `ŵ₁` and `ŵ₂` across 2,000 refits are 0.135 and 0.151, within 3% of the values 0.138 and 0.150 from `σ²(XᵀX)⁻¹`. With sample correlation 0.992, both rise to 1.07, against predicted values of 1.067 and 1.062, an increase of about 7.9 times for `ŵ₁`. This design has condition number 16.0, so rounding plays no part, yet 18.4% of the refits give `ŵ₂` a negative sign while its true value is 1. The standard deviation of `ŵ₁ + ŵ₂` falls from 0.201 to 0.135, close to the formula's values of 0.200 and 0.142 for the ideal standardized design. Figure 2 plots 300 of the refits over the loss contours.

<figure>
  <img src="/images/ai/linear-regression-ols/collinearity-contours-en.svg" alt="Two square panels with axes w1 and w2 from minus 2 to 5. Left, sample correlation 0.05: three small near-circular loss contours and a tight cloud of estimates around the true point (2, 1). Right, sample correlation 0.99: three long thin ellipses along the line where w1 plus w2 is constant, with estimates spread from about (minus 1, 4) to (5, minus 2)." width="480" height="384">
  <figcaption>Figure 2. Measured weight estimates from 300 of the 2,000 refits, drawn over ellipses where the noise-free loss exceeds its minimum by 1, 4, and 9. With σ = 1, these are also the one-, two-, and three-standard-deviation contours of the estimates. Correlated features stretch both along the direction in which ŵ₁ + ŵ₂ stays constant.</figcaption>
</figure>

In the precision table, at `δ = 10⁻¹` all three solvers recover `w` to better than `10⁻¹³`. At `δ = 10⁻⁷`, where `κ₂(XᵀX) = 3.47 × 10¹⁴`, the explicit inverse has a relative error of `1.9 × 10⁻²`, about 2%, while QR stays at `7.0 × 10⁻¹¹` and SVD at `6.0 × 10⁻¹²`. Figure 3 plots these errors. Errors this small depend on the linear algebra library behind NumPy, so another installation may print different digits in the error columns.

<figure>
  <img src="/images/ai/linear-regression-ols/solver-precision-en.svg" alt="Line chart of measured relative error on a log scale from 10 to the minus 16 up to 1, for delta 10 to the minus 1, minus 3, minus 5, and minus 7. The explicit inverse of X transpose X climbs from 3.8e-14 to 1.9e-2. QR climbs from 9.8e-16 to 7.0e-11, and SVD from 7.9e-16 to 6.0e-12." width="480" height="324">
  <figcaption>Figure 3. Measured relative error of the fitted weights for noiseless targets. The explicit inverse of XᵀX loses accuracy as κ₂(X)² grows, while QR and SVD stay many orders of magnitude closer to the exact answer.</figcaption>
</figure>

The two experiments isolate two separate effects of correlated columns. Variance inflation is statistical: at `ρ = 0.99` and `κ₂(X) = 16.0`, every solver returns the same unstable weights, and the remedies are more data, a different design, or a penalty on the weights. Rounding error is numerical: it grows with `κ₂(X)`, and a stable solver removes most of it.

## Assumptions, failure modes, and checks

OLS always returns the projection of `y` onto `col(X)`. Whether its weights and predictions are useful depends on conditions the algorithm never checks.

<div class="table-scroll" role="region" aria-label="Least-squares assumptions, failure symptoms, and checks" tabindex="0">

| Condition | What goes wrong | How to check |
| --- | --- | --- |
| The target is nonlinear in the chosen features | Errors are systematic in some ranges of `x`, and each weight describes a poor average slope | Plot residuals against fitted values and against each feature, and look for curves or bands |
| Strong collinearity or rank deficiency | Weights are large and change sign between refits; `XᵀX` is singular or nearly so | Inspect the singular values or `κ₂(X)` of standardized columns, compute variance inflation factors, and refit on bootstrap resamples |
| Non-constant variance or correlated errors | `ŵ` stays unbiased, but `σ²(XᵀX)⁻¹` misstates its uncertainty | Plot absolute residuals against fitted values; for time-ordered data, plot residuals against time |
| Outliers and examples with extreme feature values | A single example pulls the fit, because a residual of 10 adds 100 times as much to `S` as a residual of 1 | Compute the hat values `hᵢᵢ = (P_X)ᵢᵢ`, whose average is `(d + 1)/n`, and refit without flagged examples |
| Queries outside the training range | Predictions rest on a linear trend that the data never tested | Compare each query with the training range of every feature and flag out-of-range inputs |
| Weights read as causal effects | A weight measures association with the other columns held fixed in the data | Treat intervention claims as hypotheses for a controlled experiment |
| `d + 1 ≥ n` | Training RSS can reach zero, the minimizer is not unique, and held-out error grows | Compare the parameter count with the example count and judge the model by validation error |

</div>

When predictions feed decisions about people or safety, such as credit limits, medication doses, or capacity margins for critical services, a high test `R²` is insufficient evidence. Fix acceptance criteria before the test evaluation, report errors by relevant subgroup and by region of feature space, restrict use to the feature ranges that were validated, monitor residuals after deployment, and give a qualified person the authority and the information to override a prediction. A weight that looks like a lever for changing outcomes needs a controlled experiment before anyone acts on it.

## Learning checks

- OLS minimizes `‖y − Xw‖²`. The normal equations `XᵀXŵ = Xᵀy` always have a solution, and that solution is unique exactly when `X` has full column rank.
- The fitted vector is the orthogonal projection of `y` onto `col(X)`. With an intercept, training residuals have zero mean and TSS = ESS + RSS.
- If the noise has mean zero, no correlation, and constant variance, `ŵ` is unbiased with covariance `σ²(XᵀX)⁻¹`. Correlated features inflate the variance of individual weights while their combined effect stays well determined.
- Solve least squares with QR or SVD. Forming `XᵀX` squares the condition number, and in the experiment at `κ₂(X) ≈ 1.9 × 10⁷` the explicit inverse was more than nine orders of magnitude less accurate than the SVD.

### Exercises

1. Three jobs with input sizes 0, 1, and 2 GB ran for 1, 2, and 4 minutes. Fit `ŷ = w₀ + w₁x` by solving the normal equations by hand. Report `ŵ`, the residuals, RSS, and `R²`, and verify both orthogonality conditions.
2. A colleague predicts the cooling power of a server room from an intercept, the outdoor temperature in Celsius, the same temperature in Fahrenheit, and server load. The call `np.linalg.inv(X.T @ X) @ X.T @ y` returned four weights without an error, but the weights change drastically after one more day of data is added. Explain what is wrong with `X`, state what `np.linalg.lstsq` would report for the rank and the smallest singular value, and fix the design.
3. A team fits the batch-job model and reports a training `R²` of 0.97. It proposes two decisions: (a) raise the cache-hit fraction of every job by 0.1 and expect runtimes to fall by about 2 minutes, because the cache weight is about −20.5; (b) use the model to schedule a new 200 GB job. Assess both proposals with this section's material and state what evidence you would request.

### Answer guidance

1. `XᵀX = [[3, 3], [3, 5]]` and `Xᵀy = (7, 10)`, with determinant 6, so `ŵ = (1/6)[[5, −3], [−3, 3]](7, 10) = (5/6, 3/2) ≈ (0.833, 1.5)`. The fitted values are 0.833, 2.333, and 3.833, and the residuals are `1/6`, `−1/3`, and `1/6`. They sum to zero, and `0 · (1/6) + 1 · (−1/3) + 2 · (1/6) = 0`. RSS is `1/36 + 4/36 + 1/36 = 1/6 ≈ 0.167`. With `ȳ = 7/3`, TSS is `42/9 ≈ 4.667`, so `R² = 1 − (1/6)/(42/9) = 1 − 9/252 ≈ 0.964`.
2. Fahrenheit equals 1.8 times Celsius plus 32, so the Fahrenheit column equals 1.8 times the Celsius column plus 32 times the intercept column. `X` has four columns and rank 3, so `XᵀX` is singular in exact arithmetic. Rounding makes it nearly singular, which is why `inv` can return numbers instead of raising `LinAlgError`, and those numbers are dominated by rounding error. `lstsq` would report rank 3, a smallest singular value that falls below the default cutoff relative to the largest, and the minimum-norm solution, which splits the temperature effect between the two temperature columns. Drop one temperature column. The column space stays the same, so the fitted values do not change, and the remaining weights become unique.
3. (a) The weight of about −20.5 measures association with the other features held fixed in the training data. In real job logs, jobs with high cache hits may differ in ways the model omits, such as input format or start time, and changing cache behavior is an intervention. Request a controlled experiment that assigns the cache change to a random subset of jobs, and request held-out MAE and RMSE, because training `R²` describes only the fit to the training jobs. In this synthetic dataset the generating weight is −20, so the causal reading happens to hold by construction. Real data gives no such guarantee. (b) Training sizes span 5 to 50 GB, so 200 GB is four times the largest size the model has seen. The linear trend was never tested there, and effects such as memory pressure can change the slope. Request runtimes of large jobs, or schedule the job with a wide time margin and a person monitoring the run.

### References

- NumPy Developers. [`numpy.linalg.lstsq`](https://numpy.org/doc/stable/reference/generated/numpy.linalg.lstsq.html). NumPy reference documentation. Consulted for the default singular value cutoff and the minimum-norm solution in the rank-deficient case.

### Further reading

- Trevor Hastie, Robert Tibshirani, and Jerome Friedman (2009). [*The Elements of Statistical Learning*](https://hastie.su.domains/ElemStatLearn/), 2nd edition, Springer. Chapter 3, Linear Methods for Regression.
- Lloyd N. Trefethen and David Bau III (1997). *Numerical Linear Algebra*. SIAM. The lectures on least squares and on the conditioning and stability of least-squares algorithms.
- Gene H. Golub and Charles F. Van Loan (2013). *Matrix Computations*, 4th edition. Johns Hopkins University Press. Chapter 5, Orthogonalization and Least Squares.

When columns are strongly correlated or `d + 1` approaches `n`, the diagonal of `(XᵀX)⁻¹` grows and the least-squares weights swing with every new sample. The next section, *Ridge Regression and Lasso*, adds a penalty on the size of `w` to the squared error, accepting a small bias in exchange for a large reduction in that variance.
