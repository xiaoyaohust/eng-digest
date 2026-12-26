---
title: "Logistic Regression and Probability Prediction"
description: "Derive the sigmoid from log-odds and cross-entropy from the Bernoulli likelihood, train a regularized model in NumPy, and choose a decision threshold from error costs."
date: 2026-12-26T22:30:00Z
topic: "Regression and Classification Models"
order: 28
lang: en
socialTitle: "Logistic Regression and Probability Prediction"
socialDescription: "Turn a linear score into a probability, fit it by maximum likelihood, and see why separable data needs an L2 penalty."
tags: [artificial-intelligence, machine-learning, logistic-regression, classification, regularization]
draft: false
---

A subscription service wants the probability that each customer cancels within 30 days. In a small made-up sample, eight customers had been inactive for 1 to 8 days, and those inactive for 4, 6, 7, and 8 days canceled. Coding a cancellation as 1 and fitting a line by least squares gives `0.1667 · days − 0.25`. The line assigns −0.083 to a customer inactive for one day and 4.750 to one inactive for 30 days, and no probability can take either value.

Logistic regression keeps the linear score and changes what it predicts. This section builds on [Linear Regression and Ordinary Least Squares](/ai/linear-regression-and-ordinary-least-squares/) and on the penalties in [Ridge Regression and Lasso](/ai/ridge-regression-and-lasso/). It also uses maximum likelihood, cross-entropy, convexity, and gradient descent from Part II. After working through it, you should be able to do four things.

- Derive the sigmoid from a linear model of the log-odds, and interpret a coefficient as an odds ratio.
- Derive the cross-entropy loss, its gradient, and its Hessian from the Bernoulli likelihood.
- Explain why weights diverge on linearly separable data and how an `ℓ₂` penalty restores a finite solution.
- Separate the estimated probability from the decision threshold, and set the threshold from error costs.

## Where a straight line fails

Unbounded output is the first of three problems. The second is that squared error penalizes confident, correct predictions. Suppose three more customers join the sample, each inactive for 30 days, and all three canceled. The first line already placed them on the cancellation side, yet its prediction of 4.750 for a label of 1 costs `(1 − 4.75)² = 14.06` each. Refitting reduces that cost by flattening the line. The estimate for a customer inactive for 6 days falls from 0.750 to 0.506, and the point where the line crosses 0.5 moves from 4.50 to 5.73 days.

The third problem concerns noise. A label `y ∈ {0, 1}` that equals 1 with probability `p` follows a Bernoulli distribution with variance `p(1 − p)`. The variance is 0.25 at `p = 0.5` and 0.0475 at `p = 0.95`, so it changes with the inputs. Least squares weights all rows equally, which matches constant noise variance. Figure 1 shows the first two problems beside the sigmoid function derived below.

<figure>
  <img src="/images/ai/logistic-regression/line-and-sigmoid-en.svg" alt="Two panels. Left: labels 0 and 1 against days inactive. A dashed line fitted to eight customers leaves the range 0 to 1 at both ends. After three canceled customers are added at 30 days, the refitted line is much flatter and still exceeds 1 near 30 days. A single logistic curve, the same for both datasets, stays between 0 and 1. Right: the sigmoid rises from near 0 at z = −6 through 0.5 at z = 0 to near 1 at z = 6." width="480" height="412">
  <figcaption>Figure 1. Left: three correctly placed customers at 30 days flatten the least squares line, while the logistic fit stays the same to three decimals. Shading marks values outside [0, 1]. Right: the sigmoid maps any score into (0, 1), with 0.5 at z = 0.</figcaption>
</figure>

## From log-odds to the sigmoid

Let `x ∈ ℝᵈ` be a feature vector, `w ∈ ℝᵈ` the weights, and `b ∈ ℝ` the bias. The **score** `z = wᵀx + b` is any real number, so it should be matched to a quantity with the same range. The **odds** `p/(1 − p)` compare the probability of an event with the probability of its absence and range from 0 to infinity. Their logarithm, the **log-odds** or **logit**, covers the whole real line. Logistic regression assumes that the log-odds are linear in the features. Writing `p̂` for the model's estimate of `P(y = 1 | x)` and solving for it gives the **sigmoid** function `σ`.

~~~math
\begin{gathered}
\log\frac{\hat p}{1-\hat p}=z=w^\top x+b,\\
\frac{\hat p}{1-\hat p}=e^{z}\ \Rightarrow\ \hat p=\frac{e^{z}}{1+e^{z}},\\
\hat p=\frac{1}{1+e^{-z}}=\sigma(z).
\end{gathered}
~~~

Training needs its derivative. Differentiating `(1 + e⁻ᶻ)⁻¹` and splitting the result into two fractions gives a compact form, because the second fraction equals `1 − σ(z)`.

~~~math
\begin{aligned}
\sigma'(z)&=\frac{e^{-z}}{(1+e^{-z})^2}\\
&=\frac{1}{1+e^{-z}}\cdot\frac{e^{-z}}{1+e^{-z}}\\
&=\sigma(z)\bigl(1-\sigma(z)\bigr).
\end{aligned}
~~~

The log-odds form explains the coefficients. Raising `x_j` by one unit with the other features fixed adds `w_j` to the log-odds and multiplies the odds by `exp(w_j)`, the **odds ratio**. The change in probability depends on the starting point. When the odds double, a probability of 0.5 becomes 0.667, and 0.667 becomes 0.8. The slope of `p̂` with respect to `x_j` is `w_j p̂(1 − p̂)`, which is at most `w_j/4` in size.

The condition `p̂ = 0.5` is equivalent to `wᵀx + b = 0`, a hyperplane in feature space. Any other cutoff `τ` gives the parallel hyperplane `wᵀx + b = log(τ/(1 − τ))`. Logistic regression is therefore a linear classifier even though its probability curve bends.

## Maximum likelihood and cross-entropy

For one example, the Bernoulli likelihood equals `p̂` when `y = 1` and `1 − p̂` when `y = 0`. A single expression covers both cases. Assume `n` examples whose labels are independent given their features. The likelihoods multiply, and taking the negative logarithm and averaging gives the **binary cross-entropy**, or log-loss.

~~~math
\begin{gathered}
p(y\mid x;w,b)=\hat p^{\,y}(1-\hat p)^{1-y},\\
\mathcal L(w,b)=-\frac1n\log\prod_{i=1}^{n}\hat p_i^{\,y_i}(1-\hat p_i)^{1-y_i}\\
=-\frac1n\sum_{i=1}^{n}\bigl[y_i\log\hat p_i\\
\qquad\quad+(1-y_i)\log(1-\hat p_i)\bigr].
\end{gathered}
~~~

Maximizing the likelihood is the same as minimizing `ℒ`. Each example pays the negative log of the probability given to the label that occurred, so a confident error is expensive. Figure 2 plots this cost for both labels.

<figure>
  <img src="/images/ai/logistic-regression/cross-entropy-loss-en.svg" alt="Loss of one example, from 0 to 5, against predicted probability from 0 to 1. The solid curve for y = 1 falls from above 4.6 near probability 0.01, through 0.69 at 0.5, to 0.11 at 0.9. The dashed curve for y = 0 is its mirror image and rises steeply as the probability approaches 1." width="480" height="362">
  <figcaption>Figure 2. The loss of one example for each label. With y = 1, a prediction of 0.9 costs 0.11, 0.5 costs 0.69, and 0.01 costs 4.61. The loss has no upper limit as the predicted probability of the observed label approaches 0.</figcaption>
</figure>

For the gradient, let `ℓ` be the loss of one example and apply the chain rule through `p̂` and `z`. The factor `p̂(1 − p̂)` from the sigmoid cancels the denominator.

~~~math
\begin{gathered}
\frac{\partial\ell}{\partial\hat p}=-\frac{y}{\hat p}+\frac{1-y}{1-\hat p}=\frac{\hat p-y}{\hat p(1-\hat p)},\\
\frac{\partial\ell}{\partial z}=\frac{\hat p-y}{\hat p(1-\hat p)}\cdot\hat p(1-\hat p)=\hat p-y,\\
\nabla_w\mathcal L=\frac1n X^\top(\hat p-y),\\
\frac{\partial\mathcal L}{\partial b}=\frac1n\sum_{i=1}^{n}(\hat p_i-y_i).
\end{gathered}
~~~

In the last two lines, `X ∈ ℝⁿˣᵈ` holds one example per row, and `p̂` and `y` are vectors in `ℝⁿ`. The gradient for mean squared error, halved, has the same form with linear predictions in place of `p̂`. Setting the bias derivative to zero also shows that, at the optimum, the average predicted probability on the training rows equals the observed share of positives.

Differentiating once more gives the Hessian. Since `∂p̂_i/∂w = p̂_i(1 − p̂_i)x_i`, each row contributes a weighted outer product.

~~~math
\begin{gathered}
H=\frac1n X^\top S X,\\
S=\operatorname{diag}\bigl(\hat p_i(1-\hat p_i)\bigr),\\
v^\top H v=\frac1n\sum_{i=1}^{n}\hat p_i(1-\hat p_i)(x_i^\top v)^2\ge0.
\end{gathered}
~~~

The inequality holds for every `v ∈ ℝᵈ`, so `H` is positive semidefinite. Appending a column of ones to `X` covers the bias with the same argument. The loss is therefore convex in `(w, b)`, and every local minimum is global. The gradient equations are nonlinear in `w` because of the sigmoid, and in general they have no closed-form solution. Iterative methods solve them. Gradient descent uses only the gradient. Newton's method, known here as **iteratively reweighted least squares** (IRLS), solves a linear system with `H` at each step and usually needs few steps when `d` is moderate. L-BFGS approximates curvature from recent gradients and suits larger `d`.

Computing `p̂` first and then its logarithm can fail. In double precision `σ(40)` rounds to 1, so `log(1 − p̂)` becomes negative infinity. Substituting `log σ(z) = z − log(1 + eᶻ)` and `log(1 − σ(z)) = −log(1 + eᶻ)` gives a loss in terms of the score, and factoring out the larger exponent prevents overflow.

~~~math
\begin{aligned}
\ell&=\log(1+e^{z})-yz\\
&=\max(z,0)-yz+\log\bigl(1+e^{-\lvert z\rvert}\bigr).
\end{aligned}
~~~

For `z = 40` and `y = 0` this returns 40, the correct loss.

## One gradient step by hand

Take four customers with `x₁` weeks inactive and `x₂` open complaints. Start from `w = (log 2, log 3)` and `b = −log 2`, so each extra week doubles the odds, each complaint triples them, and the odds are `2^(x₁ − 1) · 3^(x₂)`.

<div class="table-scroll" role="region" aria-label="Scores, probabilities, and residuals for four customers" tabindex="0">

| Customer | <code style="text-transform: none">x₁</code> | <code style="text-transform: none">x₂</code> | <code style="text-transform: none">y</code> | Odds <code style="text-transform: none">eᶻ</code> | <code style="text-transform: none">z</code> | <code style="text-transform: none">p̂</code> | <code style="text-transform: none">p̂ − y</code> |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 0 | 0 | 0 | 1/2 | −0.693 | 1/3 | 1/3 |
| B | 1 | 0 | 1 | 1 | 0 | 1/2 | −1/2 |
| C | 2 | 0 | 0 | 2 | 0.693 | 2/3 | 2/3 |
| D | 1 | 1 | 1 | 3 | 1.099 | 3/4 | −1/4 |

</div>

The probabilities given to the observed labels are 2/3, 1/2, 1/3, and 3/4, whose product is 1/12. The loss is the negative log of that product divided by 4. A step with learning rate 1 then subtracts the gradient.

~~~math
\begin{gathered}
\mathcal L=\tfrac14\log12=0.6212,\\
\tfrac{\partial\mathcal L}{\partial w_1}=\tfrac14\bigl(0-\tfrac12+\tfrac43-\tfrac14\bigr)=\tfrac{7}{48}=0.1458,\\
\tfrac{\partial\mathcal L}{\partial w_2}=\tfrac14\bigl(-\tfrac14\bigr)=-0.0625,\\
\tfrac{\partial\mathcal L}{\partial b}=\tfrac14\bigl(\tfrac13-\tfrac12+\tfrac23-\tfrac14\bigr)=0.0625,\\
w\leftarrow(0.5473,\ 1.1611),\quad b\leftarrow-0.7556.
\end{gathered}
~~~

The loss falls to 0.5977. Customer C stayed after two inactive weeks, which lowers the odds ratio for a week from 2 to `exp(0.5473) = 1.729`. The only complaint came from a customer who canceled, so its odds ratio rises from 3 to 3.193.

## Separable data and the `ℓ₂` penalty

Data are **linearly separable** when some hyperplane puts every positive example on one side and every negative example on the other. Define the margin `m_i = (2y_i − 1)(wᵀx_i + b)`, which is positive when row `i` is on its correct side. In terms of margins, the loss of row `i` is `log(1 + exp(−m_i))`. Multiplying a separating `(w, b)` by `c > 0` leaves the hyperplane in place and multiplies every margin by `c`.

~~~math
\begin{gathered}
m_i>0\ \text{for all } i\ \Rightarrow\\
\mathcal L(cw,cb)=\frac1n\sum_{i=1}^{n}\log\bigl(1+e^{-c\,m_i}\bigr)\to0\\
\text{as } c\to\infty.
\end{gathered}
~~~

The loss approaches 0 and never reaches it, so no finite maximum likelihood estimate exists. Gradient descent keeps increasing `‖w‖₂`, and the probabilities move toward 0 and 1. The training data cannot justify that certainty, and separation is easy to obtain when `d` is large relative to `n`. A squared penalty makes large weights costly.

~~~math
\begin{gathered}
J(w,b)=\mathcal L(w,b)+\frac{\lambda}{2}\lVert w\rVert_2^2,\\
\nabla_wJ=\frac1n X^\top(\hat p-y)+\lambda w.
\end{gathered}
~~~

For `λ > 0`, take any nonzero direction `(u, c)` in the space of `(w, b)`. The second derivative along it is `(1/n)Σ p̂_i(1 − p̂_i)(x_iᵀu + c)² + λ‖u‖²`. It is positive if `u ≠ 0`, and if `u = 0` the first term is positive because `c ≠ 0`. The objective is strictly convex. When the training set contains both classes, `J` also grows without bound in every direction, so exactly one finite minimizer exists.

As in ridge regression, the bias is left out of the penalty, and features are standardized with means and scales from the training rows only. The MAP view also carries over: independent `N(0, s²)` priors on the weights correspond to `λ = 1/(ns²)`. Here `ℒ` is an average. Scikit-learn 1.10 uses the same average with penalty `alpha/n`, so its `alpha` equals `nλ`, and it applies `alpha = 1` unless told otherwise.

## From probability to decision

The model outputs a probability, and a separate rule turns it into an action. Suppose a retention offer wasted on a customer who would have stayed costs `C_FP`, a missed cancellation costs `C_FN`, and correct decisions cost nothing extra. An offer has expected cost `(1 − p̂)C_FP`, and withholding it costs `p̂C_FN`. Making the offer is cheaper above a threshold `τ`.

~~~math
\begin{gathered}
\hat p\,C_{FN}>(1-\hat p)\,C_{FP}\\
\iff\ \hat p>\tau=\frac{C_{FP}}{C_{FP}+C_{FN}}.
\end{gathered}
~~~

With costs of 10 and 40, `τ = 0.2`. If the costs change, only `τ` changes, and no retraining is needed. The rule relies on **calibration**: among customers assigned a probability near 0.2, about 20% should cancel. The later section on evaluation covers calibration methods and threshold curves in full.

## Worked example: 40 synthetic customers

This illustrative experiment uses a synthetic dataset, so the true probabilities are known. Each customer has 12 measurements in different units, and only two affect cancellation. The question is how an `ℓ₂` penalty changes probability estimates and decisions when 40 training rows turn out to be separable. The baseline is the same model with `λ = 0`. A validation set of 100 customers chooses `λ`, and 10,000 test customers are used only for scoring. Alongside log-loss, the script reports the **Brier score**, the mean of `(p̂ − y)²`. It needs Python 3 and NumPy and reads no files.

~~~python
import numpy as np

SEED = 0
TRUE_W = np.r_[2.0, 1.5, np.zeros(10)]                       # only 2 of the 12 measurements matter
GRID = [0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0]
COST_FP, COST_FN = 10.0, 40.0                                # wasted offer, missed cancellation


def sigmoid(z):
    return np.exp(-np.logaddexp(0.0, -z))                    # 1 / (1 + exp(-z)) without overflow


def log_loss(z, y):
    """Mean cross-entropy from scores z, shape (n,), and labels y in {0, 1}."""
    return np.mean(np.maximum(z, 0.0) - y * z + np.log1p(np.exp(-np.abs(z))))


def gradient(X, y, w, b, lam):
    residual = sigmoid(X.dot(w) + b) - y                     # (n,)
    return X.T.dot(residual) / len(y) + lam * w, residual.mean()   # (d,), scalar


def fit(X, y, lam=0.0, steps=10_000, keep=()):
    """Batch gradient descent on log_loss + lam / 2 * ||w||^2; b is not penalized."""
    w, b, saved = np.zeros(X.shape[1]), 0.0, {}
    augmented = np.column_stack([X, np.ones(len(y))])
    rate = 1.0 / (np.linalg.norm(augmented, 2) ** 2 / (4 * len(y)) + lam)   # 1 / curvature bound
    for step in range(1, steps + 1):
        g_w, g_b = gradient(X, y, w, b, lam)
        w, b = w - rate * g_w, b - rate * g_b
        if step in keep:
            saved[step] = (w, b)
    return w, b, saved


def line_versus_sigmoid():
    days, canceled = np.arange(1.0, 9.0), np.array([0, 0, 0, 1, 0, 1, 1, 1.0])
    for name, x, y in (("8 customers ", days, canceled),
                       ("plus 3 at 30", np.r_[days, 30, 30, 30], np.r_[canceled, 1, 1, 1])):
        slope, base = np.polyfit(x, y, 1)
        mean, scale = x.mean(), x.std()
        w, b, _ = fit(((x - mean) / scale)[:, None], y)
        w, b = w[0] / scale, b - w[0] * mean / scale         # back to raw days
        print(f"{name} line {slope:.4f} x {base:+.4f}, at 1, 6, 30 days: {slope + base:.3f} {6 * slope + base:.3f} "
              f"{30 * slope + base:.3f}, crosses 0.5 at {(0.5 - base) / slope:.2f} | "
              f"logistic w {w:.3f}, b {b:.3f}, crosses at {-b / w:.2f}")


def hand_example():
    X, y = np.array([[0, 0], [1, 0], [2, 0], [1, 1.0]]), np.array([0, 1, 0, 1.0])
    w, b = np.log([2.0, 3.0]), -np.log(2.0)
    g_w, g_b = gradient(X, y, w, b, 0.0)
    print("hand p", sigmoid(X.dot(w) + b).round(4), f"loss {log_loss(X.dot(w) + b, y):.4f} grad", g_w.round(4), round(g_b, 4))
    w, b = w - g_w, b - g_b
    print("updated w", w.round(4), f"b {b:.4f} loss {log_loss(X.dot(w) + b, y):.4f} odds ratios", np.exp(w).round(3))
    with np.errstate(divide="ignore"):
        print("y = 0, z = 40: naive", -np.log(1.0 - sigmoid(40.0)), "stable", log_loss(np.array([40.0]), 0.0))


def make_customers(n, rng):
    """Synthetic customers: 12 measurements in mixed units, the label, and the true probability."""
    latent = rng.normal(size=(n, 12))
    p = sigmoid(latent.dot(TRUE_W) - 1.0)
    return 50.0 + latent * np.geomspace(0.1, 100.0, 12), (rng.random(n) < p).astype(float), p


def threshold_costs(p, y):
    cells = []
    for tau in (0.2, 0.5, 0.8):
        wasted, missed = 1000 * np.mean((p > tau) & (y == 0)), 1000 * np.mean((p <= tau) & (y == 1))
        cells.append(f"{wasted:5.0f}{missed:5.0f}{COST_FP * wasted + COST_FN * missed:7.0f}")
    return " |".join(cells)


def main():
    rng = np.random.default_rng(SEED)
    X, y, _ = make_customers(40, rng)
    X_val, y_val, _ = make_customers(100, rng)
    X_test, y_test, p_test = make_customers(10_000, rng)
    mean, scale = X.mean(axis=0), X.std(axis=0)              # learned from the 40 training rows only
    Z, Z_val, Z_test = ((A - mean) / scale for A in (X, X_val, X_test))

    fits = {lam: fit(Z, y, lam, keep=(10, 100, 1000, 10_000)) for lam in [0.0, *GRID]}
    val = {lam: log_loss(Z_val.dot(w) + b, y_val) for lam, (w, b, _) in fits.items()}
    best = min(GRID, key=val.get)
    print("validation log-loss:", ", ".join(f"{lam:g}: {v:.3f}" for lam, v in val.items()), "| chosen", best)
    print("model     steps  ||w||_2  train_loss  test_loss  test_brier")
    for lam in (0.0, best):
        for step, (w, b) in fits[lam][2].items():
            z = Z_test.dot(w) + b
            print(f"lam={lam:<4g}{step:7d}{np.linalg.norm(w):9.2f}{log_loss(Z.dot(w) + b, y):12.4f}"
                  f"{log_loss(z, y_test):11.3f}{np.mean((sigmoid(z) - y_test) ** 2):12.3f}")
    score = lambda p: f"{-np.mean(np.log(np.where(y_test == 1, p, 1 - p))):.3f} {np.mean((p - y_test) ** 2):.3f}"
    print("loss, brier of the training rate", score(np.full(len(y_test), y.mean())), "| of the true probabilities", score(p_test))
    margin = {lam: np.min((2 * y - 1) * (Z.dot(fits[lam][0]) + fits[lam][1])) for lam in (0.0, best)}
    g_w, g_b = gradient(Z, y, *fits[best][:2], best)
    print(f"smallest training margin: lam=0 {margin[0.0]:.2f}, lam={best} {margin[best]:.2f} | "
          f"gradient norm at lam={best}: {np.hypot(np.linalg.norm(g_w), g_b):.1e}")

    print("per 1,000 test customers: wasted offers, missed cancellations, cost at tau = 0.2 | 0.5 | 0.8")
    for name, p in [(f"lam={lam:g}", sigmoid(Z_test.dot(fits[lam][0]) + fits[lam][1])) for lam in (0.0, best)] + [("true p", p_test)]:
        high = p > 0.9
        print(f"{name:<8}{threshold_costs(p, y_test)} || p > 0.9: {high.sum()} rows, mean p {p[high].mean():.3f}, "
              f"canceled {y_test[high].mean():.3f}")
    print(f"offer to everyone costs {1000 * COST_FP * np.mean(y_test == 0):.0f}, to nobody {1000 * COST_FN * y_test.mean():.0f}")

    losses, separated = [], 0                                # 40 fresh training sets, same penalty
    for _ in range(40):
        X, y, _ = make_customers(40, rng)
        mean, scale = X.mean(axis=0), X.std(axis=0)
        Z, Z_test = (X - mean) / scale, (X_test - mean) / scale
        models = [fit(Z, y, lam)[:2] for lam in (0.0, best)]
        separated += np.min((2 * y - 1) * (Z.dot(models[0][0]) + models[0][1])) > 0
        losses.append([log_loss(Z_test.dot(w) + b, y_test) for w, b in models])
    losses = np.array(losses)
    print(f"40 training sets: {separated} separated, median test loss {np.median(losses[:, 0]):.3f} vs {np.median(losses[:, 1]):.3f}, "
          f"penalty better in {np.sum(losses[:, 1] < losses[:, 0])}")
    print("numpy", np.__version__)


if __name__ == "__main__":
    line_versus_sigmoid()
    hand_example()
    main()
~~~

Running the script with Python 3.11.4 and NumPy 2.0.2 printed the following output.

~~~text
8 customers  line 0.1667 x -0.2500, at 1, 6, 30 days: -0.083 0.750 4.750, crosses 0.5 at 4.50 | logistic w 1.282, b -5.770, crosses at 4.50
plus 3 at 30 line 0.0238 x +0.3633, at 1, 6, 30 days: 0.387 0.506 1.078, crosses 0.5 at 5.73 | logistic w 1.282, b -5.770, crosses at 4.50
hand p [0.3333 0.5    0.6667 0.75  ] loss 0.6212 grad [ 0.1458 -0.0625] 0.0625
updated w [0.5473 1.1611] b -0.7556 loss 0.5977 odds ratios [1.729 3.193]
y = 0, z = 40: naive inf stable 40.0
validation log-loss: 0: 8.045, 0.001: 2.166, 0.003: 1.352, 0.01: 0.860, 0.03: 0.641, 0.1: 0.556, 0.3: 0.569, 1: 0.626 | chosen 0.1
model     steps  ||w||_2  train_loss  test_loss  test_brier
lam=0        10     2.52      0.2325      0.526       0.171
lam=0       100     6.53      0.1137      1.023       0.222
lam=0      1000    17.12      0.0313      2.610       0.254
lam=0     10000    34.70      0.0037      5.299       0.266
lam=0.1      10     1.33      0.3419      0.490       0.162
lam=0.1     100     1.36      0.3376      0.490       0.162
lam=0.1    1000     1.36      0.3376      0.490       0.162
lam=0.1   10000     1.36      0.3376      0.490       0.162
loss, brier of the training rate 0.660 0.234 | of the true probabilities 0.387 0.125
smallest training margin: lam=0 3.74, lam=0.1 -0.73 | gradient norm at lam=0.1: 2.6e-17
per 1,000 test customers: wasted offers, missed cancellations, cost at tau = 0.2 | 0.5 | 0.8
lam=0     151  126   6565 |  142  133   6760 |  134  141   6997 || p > 0.9: 3565 rows, mean p 0.997, canceled 0.636
lam=0.1   355   23   4462 |  103  142   6695 |    8  298  11993 || p > 0.9: 248 rows, mean p 0.934, canceled 0.964
true p    214   30   3338 |   76  106   4985 |   14  218   8868 || p > 0.9: 943 rows, mean p 0.955, canceled 0.955
offer to everyone costs 6281, to nobody 14876
40 training sets: 22 separated, median test loss 2.958 vs 0.516, penalty better in 40
numpy 2.0.2
~~~

The first lines reproduce Figure 1 and the hand calculation. The smallest training margin without a penalty is 3.74, which confirms that the 40 rows are separable. Between 10 and 10,000 steps, training loss falls from 0.2325 to 0.0037 while test loss rises from 0.526 to 5.299. Predicting the training rate for everyone scores 0.660. The weight norm reaches 34.70 and is still growing. With `λ = 0.1`, chosen on the validation set, the norm settles at 1.36 and test loss at 0.490. The true probabilities score 0.387, a loss that comes from the randomness of the labels. Figure 3 plots both training runs.

<figure>
  <img src="/images/ai/logistic-regression/separable-training-en.svg" alt="Two line charts against gradient steps from 1 to 10,000 on a log scale. Left, log-loss: without a penalty, test loss dips near 0.5, then climbs to 5.30 while training loss approaches 0; with lambda 0.1, test loss levels off at 0.49 and training loss at about 0.34. Right, weight norm: without a penalty it climbs to 34.7; with lambda 0.1 it levels off at 1.36." width="480" height="390">
  <figcaption>Figure 3. Measured log-loss and weight norm from the script's two training runs. Without a penalty, the norm and the test loss keep rising. With λ = 0.1, both level off within 100 steps.</figcaption>
</figure>

At `τ = 0.5` the two models look similar: 275 and 245 errors per 1,000 customers. The probabilities differ far more. Without the penalty, 3,565 test customers receive `p̂ > 0.9`, with a mean of 0.997, and 63.6% of them canceled. With the penalty, 248 do, with a mean of 0.934, and 96.4% canceled, so that model is slightly underconfident there.

The threshold results follow. With nearly every probability close to 0 or 1, moving `τ` from 0.5 to 0.2 lowers the unpenalized model's cost only from 6,760 to 6,565, above the 6,281 for making the offer to everyone. The penalized model's cost falls from 6,695 to 4,462 with no retraining. The true probabilities would cost 3,338.

One sample proves little, so the script repeats the fit on 40 fresh training sets. Gradient descent separated 22 of them. The median test loss is 2.958 without the penalty and 0.516 with it, and the penalty wins all 40 comparisons. The unpenalized numbers depend on the step limit. Stopping early also restrains the weights, as the loss of 0.526 at step 10 shows.

## Choosing and checking the model

<div class="table-scroll" role="region" aria-label="Conditions for choosing a binary classifier" tabindex="0">

| Condition | Logistic regression | Thresholded linear regression | Nonlinear model |
| --- | --- | --- | --- |
| Output | Probability in (0, 1) | Unbounded number | Score or probability, depending on the method |
| Suitable when | Log-odds are close to linear in the features | Only a quick label baseline is needed | Interactions or curved boundaries matter and data are plentiful |
| Fitting | Convex and iterative | Closed form | Often nonconvex or greedy, with more tuning |
| Reading the model | Odds ratios | Change in the fitted value | Usually needs separate explanation tools |
| Main risk | Missed nonlinearity, divergence without a penalty | Values outside [0, 1], pull from distant points | Overfitting on small data |

</div>

Several failures recur. A linear boundary cannot represent an exclusive-or pattern or an interaction unless a feature such as `x₁x₂` is added; residuals grouped by feature value can reveal the gap. A large coefficient describes association given the other features. Under collinearity it can change sign between samples, and it does not measure the effect of intervening. A threshold of 0.5 is optimal only when the two errors cost the same. A model can also rank customers perfectly with badly wrong probabilities, since any increasing transformation of `p̂` preserves the order.

Probabilities also age. If the share of positives changes after deployment, `p̂` can become biased while the ranking stays useful. In medicine, credit, or fraud control, compare predicted and observed rates on recent local data and within relevant subgroups. Record who chose the threshold and which costs justified it, review it on a schedule, and send uncertain or high-impact cases to a person who can overrule the model.

## Learning checks

- Logistic regression is linear in the log-odds. A one-unit increase in `x_j` multiplies the odds by `exp(w_j)`, and the change in probability depends on the starting value.
- The Bernoulli likelihood gives cross-entropy, whose gradient is `Xᵀ(p̂ − y)/n`. The loss is convex and is minimized iteratively.
- On separable data the unpenalized weights diverge. An `ℓ₂` penalty gives a unique finite solution when both classes are present.
- The model estimates a probability, and error costs set the threshold. Both steps depend on calibration.

### Exercises

1. Use `w = (log 2, log 3)` and `b = −log 2` from the hand example. A customer has been inactive for three weeks and has one open complaint. Calculate the odds and `p̂`. Repeat after the complaint is resolved. Find the loss of the first prediction if the customer stays. Then decide in each case whether to make an offer when `C_FP = 45` and `C_FN = 5`.
2. A colleague standardizes 500 rows, splits off 50 for training with 60 features, and minimizes `-np.log(1 - p)` and `-np.log(p)` with no penalty. The loss is `inf` at one row with `y = 0` and `z = 40`. After a fix, training loss tends to 0, `‖w‖₂` grows with every extra step, and validation loss rises. Identify three problems and correct them. Compute the stable loss for that row and for a row with `y = 1` and `z = −3`.
3. A readmission model was trained at a hospital where 20% of patients return within a month. A second hospital, where 5% return, plans to (a) keep the threshold at 0.5 because it is the default, (b) cancel home visits because their coefficient is 0.6, and (c) show `p̂` to families because the highest-ranked patients do return most often. Assess each plan and state what evidence you would request.

### Answer guidance

1. The odds are `2² · 3 = 12`, so `p̂ = 12/13 = 0.923`. Without the complaint they are 4, so `p̂ = 0.8`. If the customer stays, the loss is `−log(1/13) = 2.565`. The threshold is `45/50 = 0.9`: make the offer in the first case and withhold it in the second.
2. Standardizing before splitting leaks validation information, so fit the means and scales on the 50 training rows. The logarithm is taken after `p` rounds to 1, so compute the loss from `z`. With 60 features and 50 rows, separation is expected and the weights diverge, so add an `ℓ₂` penalty and choose `λ` on validation data. The stable losses are 40 and `3 + log(1 + e⁻³) = 3.049`.
3. (a) Derive the threshold from the costs of a missed readmission and an unnecessary follow-up, then check it on local data. (b) The odds ratio `exp(0.6) = 1.82` is an association, and sicker patients may be the ones who receive visits. Request a randomized or carefully designed causal study before changing care. (c) Ranking says nothing about the values. With a lower base rate, `p̂` may be too high. Request predicted and observed rates by probability group and by patient subgroup at the second hospital, recalibrate if they disagree, and have clinicians review how the numbers are used.

### References

- scikit-learn developers. [`LogisticRegression`](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html). API reference, version 1.10. Consulted for the scaling of the loss and the default penalty.

### Further reading

- D. R. Cox (1958). [The Regression Analysis of Binary Sequences](https://doi.org/10.1111/j.2517-6161.1958.tb00292.x). *Journal of the Royal Statistical Society, Series B* 20(2).
- A. Albert and J. A. Anderson (1984). [On the Existence of Maximum Likelihood Estimates in Logistic Regression Models](https://doi.org/10.1093/biomet/71.1.1). *Biometrika* 71(1), 1–10.
- Glenn W. Brier (1950). [Verification of Forecasts Expressed in Terms of Probability](https://doi.org/10.1175/1520-0493(1950)078%3C0001:VOFEIT%3E2.0.CO;2). *Monthly Weather Review* 78(1), 1–3.
- Christopher M. Bishop (2006). [*Pattern Recognition and Machine Learning*](https://www.microsoft.com/en-us/research/people/cmbishop/prml-book/), Springer. Section 4.3, Probabilistic Discriminative Models.
- Trevor Hastie, Robert Tibshirani, and Jerome Friedman (2009). [*The Elements of Statistical Learning*](https://hastie.su.domains/ElemStatLearn/), 2nd edition, Springer. Section 4.4, Logistic Regression.

One score is enough to separate two classes. The next section, *Multiclass Classification and Class Imbalance*, gives each class its own score, normalizes the scores with the softmax function, and examines training and evaluation when one class is rare.
