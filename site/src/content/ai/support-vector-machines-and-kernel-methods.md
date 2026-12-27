---
title: "Support Vector Machines and Kernel Methods"
description: "Derive hard- and soft-margin SVMs, verify the kernel trick by hand, and compare linear and RBF classifiers on noisy rings using NumPy."
date: 2026-12-27T19:19:00Z
topic: "Regression and Classification Models"
order: 30
lang: en
socialTitle: "Support Vector Machines and Kernel Methods"
socialDescription: "Derive hard- and soft-margin SVMs, verify the kernel trick by hand, and compare linear and RBF classifiers on noisy rings using NumPy."
socialImage:
  src: /images/ai/svm-kernel-methods/social-en.png
  alt: "Support Vector Machines and Kernel Methods with a diagram of the margin, support vectors, and slack."
  width: 1200
  height: 630
tags: [artificial-intelligence, machine-learning, classification, support-vector-machines, kernels]
draft: false
---

A camera sorts manufactured parts by two measured dimensions. Several lines separate the accepted and rejected examples in a small training batch. A line that passes close to a part can reverse its prediction after a small measurement change. The line with the widest clearance has the largest buffer against such changes on the training data. Now imagine that acceptable readings sit on an inner ring and rejected readings on an outer one. A line through the original measurements cannot enclose a ring.

A **support vector machine** (SVM) chooses a boundary by balancing the width of this buffer against violations of it. A **kernel** lets the same optimization use a representation in which a linear boundary can separate patterns such as rings. By the end of this section, you should be able to do four things.

- Derive the hard-margin objective from the geometry of a separating hyperplane.
- Use hinge loss and the parameter `C` to explain what changes when the training classes overlap.
- Derive the SVM dual and show why replacing its inner products with a valid kernel preserves convexity.
- Compare a linear SVM and an RBF kernel SVM on held-out data and explain how scaling and kernel width affect the result.

## A separator with clearance

Let each training input be `xᵢ ∈ ℝᵈ` with label `yᵢ ∈ {−1, +1}`, for `i = 1, …, n`. Write the score as `f(x) = wᵀx + b`, where `w ∈ ℝᵈ` is a nonzero normal vector and `b ∈ ℝ` is an intercept. The score's sign selects the class, and the hyperplane `f(x) = 0` is the boundary. The signed step from `xᵢ` to that plane along the unit normal `u = w/‖w‖₂` is `t`. Substituting the landing point into the boundary equation gives its distance.

~~~math
\begin{gathered}
0 = w^\top(x_i+tu)+b = f(x_i)+t\|w\|_2,\\
\operatorname{dist}(x_i,\{f=0\}) = |t| = \frac{|f(x_i)|}{\|w\|_2}.
\end{gathered}
~~~

The **functional margin** `mᵢ = yᵢ f(xᵢ)` is positive for a correct prediction away from the boundary. Dividing it by `‖w‖₂` gives the signed geometric distance after accounting for the label. Multiplying both `w` and `b` by a positive constant leaves the boundary and distances unchanged, while multiplying every functional margin by that constant. If both classes are present and strictly separable, rescale the parameters so the smallest functional margin is 1. The planes `f = −1` and `f = +1` then sit one unit of score on either side. Each is `1/‖w‖₂` from the boundary, so the total width is `2/‖w‖₂`.

Maximizing that width is equivalent to minimizing the squared norm. This gives the **hard-margin SVM**, a convex quadratic program with affine constraints.

~~~math
\begin{aligned}
\min_{w,b}\quad &\tfrac12\|w\|_2^2\\
\text{subject to}\quad &y_i(w^\top x_i+b)\ge 1\quad\text{for all }i.
\end{aligned}
~~~

Points strictly beyond the margin have inactive constraints. The solution is determined by points on the margin with positive dual coefficients, called **support vectors**. In degenerate data, a point can touch the margin with zero coefficient. Moving a point with an inactive constraint while it stays beyond its class's margin preserves the old optimality certificate and hence the boundary. The clearance describes the training geometry. Its usefulness on future data still depends on how those data are distributed.

## A penalty for margin violations

Noise and overlapping classes can make the hard constraints infeasible. The **soft-margin SVM** introduces one slack variable `ξᵢ ≥ 0` per training example. Slack measures the shortfall in functional margin. The parameter `C > 0` sets the price per unit of shortfall.

~~~math
\begin{aligned}
\min_{w,b,\xi}\quad &\tfrac12\|w\|_2^2+C\sum_{i=1}^n\xi_i\\
\text{subject to}\quad &m_i\ge 1-\xi_i,\qquad \xi_i\ge 0.
\end{aligned}
~~~

<figure>
  <img src="/images/ai/svm-kernel-methods/margin-and-slack-en.svg" alt="A central decision boundary flanked by two parallel margin planes. Four circled support vectors include two negative samples and one positive sample on the margins, plus one positive sample inside the margin. The slack of the inside sample equals the score gap to its class margin." width="500" height="350">
  <figcaption>Figure 1. The dashed planes delimit the margin. The positive point in the margin has 0 &lt; ξᵢ &lt; 1 and is still correctly classified. It also helps determine the soft-margin solution, so it is circled as a support vector. The slack arrow spans a geometric distance of ξᵢ/‖w‖₂.</figcaption>
</figure>

For fixed `w, b`, the least feasible slack is the larger of zero and `1 − mᵢ`. Substitution removes all explicit constraints and gives the **hinge loss** objective.

~~~math
\min_{w,b}\;\tfrac12\|w\|_2^2+C\sum_{i=1}^n\max(0,1-m_i).
~~~

Slack between 0 and 1 means a point is correctly classified inside the margin. Slack of 1 puts it on the boundary, and slack greater than 1 indicates a misclassification. The hinge derivative with respect to `mᵢ` is zero above 1 and −1 below 1. At 1 the derivative is undefined, and the subgradient interval `[−1, 0]` includes zero. This flat region allows a sparse support set. The log loss `log(1 + exp(−mᵢ))` from [logistic regression](/ai/logistic-regression-and-probability-prediction/) has derivative `−1/(1 + exp(mᵢ))`, which is nonzero at every finite margin. Logistic regression uses the sigmoid of its score as a conditional probability estimate. The SVM score gives a signed margin score on an unbounded scale.

A large `C` makes violations expensive. The fit can use a narrower margin to satisfy more of the training constraints, which can increase variance when labels are noisy. A small `C` strengthens regularization relative to the loss, accepts more violations, and can underfit. The coefficient norm also depends on units. If one input is multiplied by ten, its coefficient can shrink tenfold for the same contribution to the score, making that direction cheaper in the penalty. Standardize feature columns with training means and standard deviations when equal treatment of units is appropriate. Apply the same transformation to every later split.

## From the constraints to inner products

Assign multipliers `αᵢ ≥ 0` to the margin constraints and `μᵢ ≥ 0` to the nonnegativity of slack. The **Lagrangian** adds the constraint residuals multiplied by those variables to the original objective.

~~~math
\begin{aligned}
L={}&\tfrac12\|w\|_2^2+C\sum_i\xi_i\\
   &+\sum_i\alpha_i(1-\xi_i-y_i f(x_i))\\
   &-\sum_i\mu_i\xi_i .
\end{aligned}
~~~

Minimizing the Lagrangian over `w, b, ξ` requires stationarity. Differentiation with respect to each gives the three relations below. The last one, together with nonnegative multipliers, bounds each coefficient by `C`.

~~~math
\begin{gathered}
w=\sum_i\alpha_i y_i x_i,\qquad \sum_i\alpha_i y_i=0,\\
C-\alpha_i-\mu_i=0.
\end{gathered}
~~~

The coefficient of each slack and the coefficient of `b` now vanish. The two remaining terms involving `w` combine to `−½‖w‖₂²`, since their linear part is `−wᵀΣᵢ αᵢyᵢxᵢ`. Expanding that squared norm gives the **dual**, an optimization in `α ∈ ℝⁿ`. The soft-margin primal is convex and has strictly feasible slack values, so the primal and dual optima agree.

~~~math
\begin{aligned}
\max_\alpha\quad &\sum_i\alpha_i\\
  &-\tfrac12\sum_{i,j}\alpha_i\alpha_j y_i y_j(x_i^\top x_j)\\
\text{s.t.}\quad &0\le\alpha_i\le C,\qquad\sum_i\alpha_i y_i=0 .
\end{aligned}
~~~

The Karush–Kuhn–Tucker (KKT) complementary slackness conditions tie the coefficients back to the training points.

~~~math
\begin{gathered}
\alpha_i(1-\xi_i-m_i)=0,\\
(C-\alpha_i)\xi_i=0.
\end{gathered}
~~~

If `mᵢ > 1`, then `αᵢ = 0`. If `0 < αᵢ < C`, then `ξᵢ = 0` and `mᵢ = 1`, which gives an equation for the intercept. If `ξᵢ > 0`, then `αᵢ = C`. The hard-margin case follows by omitting the slacks, which removes the upper bound on `αᵢ` and keeps complementary slackness at the margin. In either case the training examples enter the dual and new predictions through inner products. Let `SV` be the indices with positive coefficients.

~~~math
f(x)=\sum_{i\in\mathrm{SV}}\alpha_i y_i(x_i^\top x)+b.
~~~

## Kernels change the representation

Let `φ: ℝᵈ → ℋ` map an input into an inner-product space `ℋ`. A **kernel function** computes the inner product `K(x,z) = ⟨φ(x), φ(z)⟩` directly from the two original inputs. Replacing the inner products in both the dual and the prediction rule with `K` trains and applies a linear separator in `ℋ`. This is the **kernel trick**. The feature space may have many coordinates or even infinitely many, as for the Gaussian kernel. The resulting boundary can be curved in input space.

<figure>
  <img src="/images/ai/svm-kernel-methods/feature-map-en.svg" alt="Two concentric rings in the input plane become two layers in a three-dimensional feature space. Adding squared radius as height places the outer ring above a horizontal separating plane and the inner ring below it." width="500" height="302">
  <figcaption>Figure 2. In this schematic, the map adds x₁² + x₂² as a third coordinate. A horizontal plane between the layers corresponds to a circle in the input space.</figcaption>
</figure>

A valid real kernel is symmetric and must yield a positive semidefinite Gram matrix `K ∈ ℝⁿˣⁿ`, with entries `Kᵢⱼ = K(xᵢ,xⱼ)`, on every finite collection. This finite-matrix condition is the form relevant here when discussing Mercer kernels. For any coefficient vector `v ∈ ℝⁿ`, `vᵀKv` is the squared norm of `Σᵢ vᵢφ(xᵢ)` and is therefore nonnegative. If `D = diag(y)`, then `vᵀDKDv = (Dv)ᵀK(Dv) ≥ 0`. The dual's negative quadratic term is thus concave, so maximizing the dual is still a convex optimization problem.

- The **linear kernel**, `xᵀz`, keeps the original representation.
- The **polynomial kernel**, `(xᵀz + c)ᵖ`, includes feature products. Here `p` is a positive integer and `c ≥ 0`. For `c > 0`, products of lower degrees also contribute.
- The **radial basis function** (RBF) or **Gaussian kernel**, `exp(−γ‖x − z‖₂²)`, gives similarity 1 for identical inputs and decays with squared distance. Its positive parameter `γ` sets the distance scale. At distance `1/√γ`, similarity is `e⁻¹`.

At large `γ`, only nearby training points contribute much, and the boundary can form small regions around individual examples. At very small positive `γ`, similarities are nearly constant. The constant term cancels because `Σᵢ αᵢyᵢ = 0`. Expanding the exponential to first order then gives an affine score on a bounded input region. At `γ = 0` the score is constant. Changing the units of one coordinate changes its squared contribution to every RBF distance, so preprocessing sets the meaning of `γ`.

## Two calculations by hand

**A widest separator.** Consider positives `(2,1), (4,3)` and negatives `(0,1), (−2,−1)`. The constraints for the closest pair, `(2,1)` and `(0,1)`, require `2w₁ + w₂ + b ≥ 1` and `w₂ + b ≤ −1`. Subtracting gives `w₁ ≥ 1`, so every feasible normal has norm at least 1. Choosing `w = (1,0)` and `b = −1` meets that bound. The closest pair has functional margin 1, and the two outer points each have margin 3. Thus the closest pair are the support vectors, the boundary is `x₁ = 1`, and the total width is `2/‖w‖₂ = 2`.

**An inner product without six coordinates.** For `x = (1,2)` and `z = (2,−1)`, the degree-two kernel with `c = 1` computes `(2 − 2 + 1)² = 1`. Expanding the square gives a constant, two linear terms, and three quadratic terms. Splitting each term symmetrically between the two inputs gives this explicit feature map.

~~~math
\phi(x)=(1,\sqrt2 x_1,\sqrt2 x_2,x_1^2,\sqrt2 x_1 x_2,x_2^2).
~~~

This gives `φ(x) = (1, √2, 2√2, 1, 2√2, 4)` and `φ(z) = (1, 2√2, −√2, 4, −2√2, 1)`. The six termwise products add up to `1 + 4 − 4 + 4 − 8 + 4 = 1`, exactly the direct kernel value.

## A NumPy experiment on noisy rings

This illustrative experiment tests whether a curved boundary improves classification on a **synthetic dataset** of two noisy concentric rings. Each class supplies 60 training, 20 validation, and 20 test rows. Only the training split sets the feature means and standard deviations. The linear baseline takes subgradient steps on the primal hinge objective. The RBF solver uses simplified **sequential minimal optimization** (SMO), updating two coefficients at a time.

The code uses Python 3 and NumPy and needs no external data. The RBF function receives arrays of shape `(m, d)` and `(n, d)` and returns an `(m, n)` matrix. The solver stores signed coefficients `βᵢ = yᵢαᵢ`, so increasing one and decreasing another by the same amount preserves `Σᵢ βᵢ = 0`. For a feasible pair, their gradient difference is the slope of the dual along that step. Dividing by the pair's curvature finds the maximum along that direction and clipping the step to the available room respects the bounds. If curvature is nonpositive, the implementation takes the entire feasible step. The largest eligible increase gradient minus the smallest eligible decrease gradient gives a stopping check. At the optimum, the intercept lies between these gradients, so the implementation takes their midpoint at convergence.

~~~python
import numpy as np


def make_data():
    rng = np.random.default_rng(42)
    train, val, test = [], [], []
    for label, radius in [(-1, 0.75), (1, 1.35)]:
        angle = rng.uniform(0, 2 * np.pi, 100)
        r = radius + rng.normal(0, 0.16, 100)
        X = r[:, None] * np.column_stack((np.cos(angle), np.sin(angle)))
        X[:, 0] *= 10  # Express the first coordinate in smaller units.
        rows = np.column_stack((X, np.full(len(X), label)))
        a, b, c = np.split(rng.permutation(rows), [60, 80])
        train.append(a)
        val.append(b)
        test.append(c)

    train, val, test = map(np.vstack, (train, val, test))
    mean, scale = train[:, :2].mean(axis=0), train[:, :2].std(axis=0)
    return tuple(((rows[:, :2] - mean) / scale, rows[:, 2])
                 for rows in (train, val, test))


def fit_linear(X, y, C, steps=5000):
    w, b = np.zeros(X.shape[1]), 0.0
    for step in range(steps):
        active = y * (X @ w + b) < 1
        # Take a subgradient of the objective divided by n.
        rate = 1 / (step + 1) ** 0.6
        w -= rate * (w - C * (X[active].T @ y[active])) / len(y)
        b += rate * C * y[active].sum() / len(y)
    return lambda Z: Z @ w + b


def rbf(X, Z, gamma):
    differences = X[:, None, :] - Z[None, :, :]
    return np.exp(-gamma * (differences**2).sum(axis=2))


def fit_rbf(X, y, C, gamma, tolerance=1e-6):
    K = rbf(X, X, gamma)
    beta = np.zeros(len(y))  # beta_i = y_i * alpha_i
    lower, upper = np.minimum(0, y * C), np.maximum(0, y * C)
    gradient = y.copy()  # Gradient of y @ beta - beta @ K @ beta / 2.

    for _ in range(50_000):
        i = np.argmax(np.where(beta < upper - 1e-12, gradient, -np.inf))
        j = np.argmin(np.where(beta > lower + 1e-12, gradient, np.inf))
        gap = gradient[i] - gradient[j]
        if gap <= tolerance:
            break
        # Increase beta[i] and decrease beta[j] by the same amount.
        room = min(upper[i] - beta[i], beta[j] - lower[j])
        curvature = K[i, i] + K[j, j] - 2 * K[i, j]
        delta = min(room, gap / curvature) if curvature > 0 else room
        beta[i] += delta
        beta[j] -= delta
        gradient -= delta * (K[:, i] - K[:, j])
    else:
        raise RuntimeError("Dual solver reached its iteration limit")

    # The two eligible gradients bound the intercept at the optimum.
    b = (gradient[i] + gradient[j]) / 2
    support = np.abs(beta) > 1e-8

    def score(Z):
        return (rbf(Z, X[support], gamma) * beta[support]).sum(axis=1) + b

    return score, support


def accuracy(score, X, y):
    return np.mean(np.where(score(X) >= 0, 1, -1) == y)


(train, val, test) = make_data()
X, y = train
settings = [(0.01, 0.5), (1, 0.001), (1, 0.5), (1, 150)]
models = [("Linear C=1", fit_linear(X, y, C=1), None)]
for C, gamma in settings:
    score, support = fit_rbf(X, y, C, gamma)
    models.append((f"RBF C={C:g}, gamma={gamma:g}", score, support))

# Select among the RBF settings using validation accuracy alone.
winner, selected_score, _ = max(
    models[1:], key=lambda model: accuracy(model[1], *val)
)
print(f"Selected: {winner}")
print("Model                         Train    Val   Test   SVs")
for name, score, support in models:
    sv = "—" if support is None else f"{support.sum()}/{len(y)}"
    print(f"{name:28} {accuracy(score, *train):6.1%} "
          f"{accuracy(score, *val):6.1%} {accuracy(score, *test):6.1%} {sv:>7}")

probes = np.array([[-1.5, 0.0], [0.0, 0.0], [1.5, 0.0]])
scores = ", ".join(f"{value:+.3f}" for value in selected_score(probes))
print(f"Probe scores: {scores}")
~~~

Select the RBF setting by validation accuracy. The output below displays every test score for teaching purposes. In a model selection workflow, keep those scores hidden until the choice is fixed and report the held-out result for the chosen model.

~~~text
Selected: RBF C=1, gamma=0.5
Model                         Train    Val   Test   SVs
Linear C=1                    55.0%  40.0%  50.0%       —
RBF C=0.01, gamma=0.5         93.3%  92.5%  90.0% 120/120
RBF C=1, gamma=0.001          53.3%  40.0%  55.0% 120/120
RBF C=1, gamma=0.5            95.0%  97.5%  95.0%  49/120
RBF C=1, gamma=150           100.0%  87.5%  72.5% 120/120
Probe scores: +0.572, -2.813, +0.752
~~~

<figure>
  <img src="/images/ai/svm-kernel-methods/ring-experiment-en.svg" alt="Validation and test accuracies for a linear SVM and four RBF settings. The selected RBF setting with C = 1 and γ = 0.5 has 97.5% validation accuracy, 95.0% test accuracy, and 49 of 120 support vectors. The largest γ gives 72.5% test accuracy." width="500" height="438">
  <figcaption>Figure 3. Accuracy and support-vector counts from the local NumPy run. Validation accuracy selects the highlighted row. The primal linear baseline does not compute dual coefficients.</figcaption>
</figure>

The selected model scores 95.0% on the test split, against 50.0% for the linear baseline, and retains 49 of 120 training points as support vectors. At three equally spaced standardized inputs `(−1.5,0), (0,0), (1.5,0)`, the selected model produces scores of +0.572, −2.813, and +0.752. No affine score can be positive at both endpoints and negative at their midpoint. The sign changes show that the fitted boundary crosses this line twice or more. At the same `γ = 0.5`, lowering `C` to 0.01 leaves all 120 points active and test accuracy drops to 90.0%. At `C = 1`, the small `γ = 0.001` gives an underfit model with 55.0% test accuracy. The largest `γ = 150` fits all the training labels and scores 72.5% on the test split, consistent with overfitting. Each test error moves accuracy by 2.5 percentage points on these 40 rows. These outcomes describe one seeded split and motivate repeated validation on a real dataset.

## Choosing a model and budgeting for it

A dense Gram matrix occupies `O(n²)` memory and costs `O(n²d)` to build for dense RBF inputs. Classical dense dual solvers often take roughly quadratic to cubic time in `n`, depending on the solver and the data. Decomposition methods can cache parts of the matrix, with runtime depending on how many updates and kernel evaluations they need. An RBF prediction evaluates `n_SV` kernel terms, costing `O(n_SV d)` for dense inputs. A primal linear update over one full pass costs `O(nd)`, and linear prediction costs `O(d)`.

<div class="table-scroll" role="region" aria-label="Comparison of classifiers by data conditions and compute cost" tabindex="0">
  <table>
    <thead><tr><th scope="col">Model</th><th scope="col">Features and sample size</th><th scope="col">Score and sparsity</th><th scope="col">Compute</th></tr></thead>
    <tbody>
      <tr><th scope="row">Linear SVM</th><td>Linear boundary in the supplied features. Suits many rows or sparse high-dimensional inputs.</td><td>Margin score. Hinge loss is inactive beyond the margin. The deployed model needs only w and b.</td><td>O(nd) per dense primal pass, O(d) per prediction.</td></tr>
      <tr><th scope="row">RBF kernel SVM</th><td>Curved boundary when distances are meaningful. Suits datasets small enough for training and serving costs.</td><td>Margin score. Stores and compares with the support set.</td><td>O(n²) memory for a full Gram matrix, O(n<sub>SV</sub>d) per prediction.</td></tr>
      <tr><th scope="row">Logistic regression</th><td>Linear log odds in the supplied features. Suits many rows or sparse high-dimensional inputs.</td><td>Conditional probability estimate. Every finite margin contributes to the loss gradient.</td><td>O(nd) per dense first-order pass, O(d) per prediction.</td></tr>
    </tbody>
  </table>
</div>

With hundreds of thousands of training rows, begin with a linear baseline. If its errors show nonlinear structure, compare random Fourier features, which approximate a shift-invariant kernel's inner products with finite feature vectors, or consider gradient-boosted trees for tabular data and neural networks when the data and compute justify them. Measure prediction latency as well as training cost, especially when most rows become support vectors.

Check feature scales before tuning, then search over `C` and `γ` jointly inside validation or cross-validation. A high `C` with a highly local kernel can fit individual noisy labels. Under severe class imbalance, inspect errors by class and fit any probability calibration on data held out from training. In decisions such as diagnosis or fraud screening, validate on representative data, assess calibration across relevant groups, and route ambiguous or consequential cases to qualified human review.

## Learning checks

- The hard-margin SVM minimizes the normal's squared norm after normalizing the smallest functional margin to 1.
- The soft-margin SVM pays for shortfalls with hinge loss. `C` controls their price relative to the norm penalty.
- The dual uses inner products and support-vector coefficients. A positive semidefinite kernel keeps the dual concave.
- For an RBF SVM, scale the features, tune `C` and `γ` together, and account for support vectors in serving costs.

### Exercises

1. Place a new negative point at `(−3,4)` in the widest-separator example. Find its functional margin and geometric distance. Decide whether adding it changes the solution.
2. Two points differ by `(1,1)`, and `γ = 0.5`. Compute their RBF similarity before and after multiplying the first coordinate by 10. Explain how training-only standardization addresses this change of units.
3. A team sees 100% training accuracy and 72.5% test accuracy for the largest `γ` in the experiment. Explain which split to consult when tuning further and how to obtain a fresh final estimate after seeing this test score.

### Answer guidance

1. The score is −4, so the negative label gives margin 4. The norm is 1, so the distance is 4. The new constraint is feasible at the old optimum, so the solution stays the same.
2. The similarities are `exp(−1)` and `exp(−50.5)`. The training standard deviation and mean transform with the units, so subtracting the mean and dividing by that deviation restores the same standardized differences.
3. Use validation data or cross-validation within the development data. Reserve a fresh independent test sample if the reported test result has influenced development.

### References

- Consulted for soft margins and kernel SVMs. Corinna Cortes and Vladimir Vapnik (1995), [*Support-Vector Networks*](https://homepages.math.uic.edu/~lreyzin/papers/cortes95.pdf).
- Consulted for paired dual updates. John C. Platt (1998), [*Sequential Minimal Optimization: A Fast Algorithm for Training Support Vector Machines*](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/tr-98-14.pdf).
- Consulted for the kernel approximation. Ali Rahimi and Benjamin Recht (2007), [*Random Features for Large-Scale Kernel Machines*](https://papers.nips.cc/paper_files/paper/2007/hash/013a006f03dbc5392effeb8f18fda755-Abstract.html).
- Further reading on kernels and optimization. Bernhard Schölkopf and Alexander J. Smola, [*Learning with Kernels*](https://mitpress.mit.edu/9780262194754/learning-with-kernels/).

The next section, *Evaluation Metrics, Decision Thresholds, and Probability Calibration*, starts with scores such as an SVM's and develops ways to evaluate their ranking, choose decision thresholds, and estimate probabilities.
