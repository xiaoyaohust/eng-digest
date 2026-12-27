---
title: "Multiclass Classification and Class Imbalance"
description: "Derive softmax regression and its gradient, see why accuracy hides failures on rare classes, and compare class weights, resampling, and cost-based decisions in NumPy."
date: 2026-12-27T15:30:00Z
topic: "Regression and Classification Models"
order: 29
lang: en
socialTitle: "Multiclass Classification and Class Imbalance"
socialDescription: "Build softmax regression from scratch, then find rare cases without mistaking shifted scores for real probabilities."
tags: [artificial-intelligence, machine-learning, classification, softmax, class-imbalance]
draft: false
---

A telehealth service sorts each intake form into routine, urgent, or emergency. In a hypothetical batch of 1,000 patients, 980 are routine, 15 are urgent, and 5 are emergencies. A program that marks every form as routine is right 98% of the time and misses all 20 patients who need prompt care. Suppose the service instead trains three separate yes/no models, one per level. For one patient they return 0.70, 0.45, and 0.30. These add up to 1.45, so they cannot be the probabilities of three mutually exclusive outcomes.

The first problem is about learning and deciding when some classes are rare. The second is about producing one consistent set of probabilities for more than two classes. This section starts with the second, extending [Logistic Regression and Probability Prediction](/ai/logistic-regression-and-probability-prediction/), and then returns to rarity. After working through it, you should be able to do four things.

- Compare One-vs-Rest, One-vs-One, and softmax regression, and tell multiclass problems from multilabel ones.
- Derive the softmax cross-entropy gradient and compute it without overflow.
- Explain why accuracy and the default decision rule can hide failures on a rare class.
- Choose among class weights, resampling, and cost-based decisions, and correct the probabilities that the first two shift.

## From two classes to many

In a **multiclass** problem, each example has exactly one of `K` labels, numbered 0 to `K − 1` here to match NumPy. In a **multilabel** problem, several labels can apply at once, such as fever and rash on the same form. Independent sigmoid outputs suit multilabel problems because each answers its own question. Multiclass outputs should compete for a total probability of 1.

One route to multiclass prediction reuses binary classifiers. **One-vs-Rest** (OvR) trains `K` models, each separating one class from all the others, and predicts the class with the largest score. The models are trained separately, so their scores may not share a scale and their probabilities need not sum to 1. OvR also creates imbalance: with 100 equally common classes, each model sees one positive for every 99 negatives.

**One-vs-One** (OvO) trains a model for each pair of classes, `K(K − 1)/2` in total, and lets them vote. Each model uses only the rows of its two classes, so it trains on less data that is usually less skewed. With 100 classes, however, 4,950 models vote on every prediction. Votes can tie, and vote counts are not calibrated probabilities.

**Softmax regression**, also called multinomial logistic regression, takes a second route. It trains one model that gives every class a score and converts all the scores into a single distribution. Figure 1 compares the three structures.

<figure>
  <img src="/images/ai/multiclass-imbalance/three-strategies-en.svg" alt="Three rows, each with a model structure on the left and a map of decision regions on the right. One-vs-Rest: three yes/no models output 0.70, 0.45, and 0.30, which sum to 1.45; hatched parts of the map are claimed by several classes or by none. One-vs-One: three pairwise models vote 0, 2, and 1, a tie; a small hatched triangle in the middle of the map has no winner. Softmax: one model outputs 0.786, 0.175, and 0.039, which sum to 1; three regions meet at one point and leave no gap." width="480" height="502">
  <figcaption>Figure 1. Three strategies for K = 3. The maps are schematic. Hatching marks inputs where yes/no answers or votes name no single winner; OvR resolves them by comparing scores that may not share a scale. Softmax assigns every input to one region, apart from ties on the boundaries.</figcaption>
</figure>

## Softmax regression

Let `x ∈ ℝᵈ` be a feature vector. The weight matrix `W ∈ ℝᴷˣᵈ` has one row `w_kᵀ` per class, and `b ∈ ℝᴷ` holds the biases. The scores `z ∈ ℝᴷ` are called **logits**, and the **softmax** function turns them into estimates `p̂_k` of `P(y = k | x)`.

~~~math
z=Wx+b,\qquad
\hat p_k=\frac{e^{z_k}}{\sum_{j=0}^{K-1}e^{z_j}}.
~~~

Every exponential is positive, so each `p̂_k` lies strictly between 0 and 1, and the numerators add up to the shared denominator, so the outputs sum to 1. For two classes, `log(p̂_a/p̂_b) = z_a − z_b`, which is linear in `x`. The boundary between any two classes is therefore a hyperplane. When `K = 2`, dividing the numerator and denominator of `p̂₁` by `exp(z₁)` gives `1/(1 + exp(−(z₁ − z₀))) = σ(z₁ − z₀)`, which is binary logistic regression with the score `z₁ − z₀`.

Subtracting the same constant `c` from every logit changes nothing.

~~~math
\begin{aligned}
\operatorname{softmax}(z-c\mathbf 1)_k
&=\frac{e^{z_k-c}}{\sum_j e^{z_j-c}}\\
&=\frac{e^{-c}\,e^{z_k}}{e^{-c}\sum_j e^{z_j}}\\
&=\operatorname{softmax}(z)_k.
\end{aligned}
~~~

This **shift invariance** has two consequences. The first is numerical. In double precision `exp(1000)` overflows, but subtracting the largest logit makes every exponent at most 0 and the largest term exactly 1. Taking logarithms gives the stable **log-sum-exp** form.

~~~math
\begin{gathered}
m=\max_j z_j,\\
\log\hat p_k=(z_k-m)-\log\sum_{j}e^{z_j-m}.
\end{gathered}
~~~

The second concerns the parameters. Adding one vector `v` to every row of `W` adds `vᵀx` to every logit, so infinitely many weight matrices give identical probabilities. The penalty `(λ/2)‖W‖²`, where `‖W‖²` is the sum of squared weights (the squared Frobenius norm), selects one of them, and at its optimum the rows of `W` sum to zero. As in the binary case, it also keeps weights finite when the classes are separable. The biases are unpenalized and keep a harmless common shift.

### Loss and gradient

Encode the label of example `i` as a **one-hot** vector `y_i ∈ {0, 1}ᴷ`, with a 1 in the position of the true class. Assuming independent examples, the average negative log-likelihood is the **multiclass cross-entropy**.

~~~math
\mathcal L(W,b)=-\frac1n\sum_{i=1}^{n}\sum_{k=0}^{K-1}y_{ik}\log\hat p_{ik}.
~~~

Only the true class contributes to the inner sum, so each example pays the negative log of the probability given to its own label. To differentiate the loss `ℓ_i` of one example, substitute the softmax formula and use `Σ_k y_ik = 1`.

~~~math
\begin{gathered}
\ell_i=-\sum_k y_{ik}z_{ik}+\log\sum_j e^{z_{ij}},\\
\frac{\partial\ell_i}{\partial z_{ik}}=-y_{ik}+\frac{e^{z_{ik}}}{\sum_j e^{z_{ij}}}=\hat p_{ik}-y_{ik}.
\end{gathered}
~~~

Since `z_ik = w_kᵀx_i + b_k`, the chain rule multiplies this residual by `x_i` for the weights and by 1 for the bias. Stacking the examples as rows of `X ∈ ℝⁿˣᵈ` and of `P̂, Y ∈ ℝⁿˣᴷ` gives both gradients.

~~~math
\begin{gathered}
\nabla_W\mathcal L=\frac1n(\hat P-Y)^\top X,\\
\nabla_b\mathcal L=\frac1n\sum_{i=1}^{n}(\hat p_i-y_i).
\end{gathered}
~~~

The first has shape `K × d`, matching `W`. This is the binary gradient, prediction minus label times input, with one row per class. The loss is convex in `(W, b)`, because log-sum-exp is convex and the logits are linear in the parameters, so gradient descent with a suitable step size approaches a global minimum.

### One example by hand

Take `K = 3`, logits `z = (2.0, 0.5, −1.0)`, and a rare true class `y = 2`. The largest logit is `m = 2`, so the shifted logits are `(0, −1.5, −3)`.

~~~math
\begin{gathered}
e^{z-m}=(1,\ 0.2231,\ 0.0498),\\
\text{sum}=1.2729,\\
\hat p=(0.7856,\ 0.1753,\ 0.0391),\\
\ell=-\log 0.0391=3.2413,\\
\hat p-y=(0.7856,\ 0.1753,\ -0.9609).
\end{gathered}
~~~

A descent step lowers the first two logits and raises the third. The three gradient entries sum to zero, as they do for every example. Giving class 2 a weight of 5 raises the loss to 16.2066 and scales the gradient to `(3.9280, 0.8765, −4.8044)`. The direction is unchanged, and this example now pulls five times as hard on the average.

## Why imbalance breaks the usual workflow

The opening program scored 98% because accuracy counts patients, and nearly all patients are routine. Measuring each class separately exposes the failure. A **confusion matrix** counts examples by true class and predicted class. The **recall** of class `k` is the fraction of true class `k` examples that were predicted as `k`, and its **precision** is the fraction of predictions of `k` that were correct. Their harmonic mean is the F1 score, and **macro-F1** averages F1 over classes with equal weight. The all-routine program has zero recall on two of its three classes. A later section develops ROC and precision-recall curves, threshold tuning, and calibration.

Training is affected as well. Cross-entropy gives every row the same weight. At `W = 0` and `b = 0` each row loses `log K`, so with shares of 85%, 12%, and 3%, the majority class supplies 85% of the initial loss and most of the gradient. A small rare class also supplies few examples, which makes its weights uncertain.

The decision rule matters even more. Let `π_k` be the share of class `k` in the population. By Bayes' rule, `P(y = k | x)` is proportional to `p(x | y = k)π_k`. Predicting the largest probability, the **argmax** rule, picks emergency over routine only where the emergency density is at least `85/3 ≈ 28` times the routine density. This rule minimizes the expected number of errors, and it treats a missed emergency and a false alarm as equally bad. A model can therefore estimate probabilities accurately and still miss most emergencies. Figure 2 shows the boundary moving when the rare rows receive more weight.

<figure>
  <img src="/images/ai/multiclass-imbalance/weights-and-boundaries-en.svg" alt="Two columns compare training without and with class weights. With every row weighing 1, the class shares of the loss weight are 85, 12, and 3 percent, the emergency region covers only high temperatures, and test emergency recall is 0.442. With inverse-frequency weights, each class holds one third, the emergency and urgent regions expand toward the routine cluster, and test emergency recall is 0.783. Both panels show the same 400 patients by heart rate and temperature." width="480" height="440">
  <figcaption>Figure 2. Loss shares and decision regions of two softmax models fitted in the worked example below. The dots are the same 400 synthetic training patients in both panels, drawn at random within each class to keep the 85/12/3 shares.</figcaption>
</figure>

## Three places to intervene

### In the loss: class weights

**Class-weighted cross-entropy** multiplies the loss of each example by a weight `α_k > 0` for its true class.

~~~math
\begin{gathered}
\mathcal L_{\text{weighted}}=-\frac1n\sum_{i=1}^{n}\alpha_{y_i}\log\hat p_{i,y_i},\\
\frac{\partial\,(\alpha_{y_i}\ell_i)}{\partial z_{ik}}=\alpha_{y_i}(\hat p_{ik}-y_{ik}).
\end{gathered}
~~~

A common choice is the inverse frequency `α_k = n/(K n_k)`, where `n_k` is the number of training rows in class `k`. The weights average 1 over the rows, and every class receives the same total weight. Weights can also come from the costs of errors.

Weighting changes what the model estimates. Fix `x` and write `P_k` for the true `P(y = k | x)`. The expected weighted loss at `x` is, up to a constant factor, the cross-entropy between the normalized values `α_kP_k` and `p̂`, which is smallest when the two are equal.

~~~math
\begin{gathered}
\text{minimize}\quad-\sum_k\alpha_kP_k\log\hat p_k\\
\Rightarrow\ \hat p_k=\frac{\alpha_kP_k}{\sum_j\alpha_jP_j}\\
\propto p(x\mid y=k)\,\alpha_k\pi_k.
\end{gathered}
~~~

The model behaves as if the class shares were proportional to `α_kπ_k`. Inverse-frequency weights make every share `1/K`, so a 3% class is treated as a 33% class. Recall rises, and the probability of the rare class is systematically overestimated. A **prior correction** to the logits reverses the shift.

~~~math
\begin{gathered}
\tilde\pi_k=\frac{\alpha_k\pi_k}{\sum_j\alpha_j\pi_j},\\
z_k^{\text{corrected}}=z_k+\log\frac{\pi_k}{\tilde\pi_k}.
\end{gathered}
~~~

With class weights this equals subtracting `log α_k`, since softmax ignores the leftover constant. The correction is exact when the model can represent the true probabilities and has ample data. In other cases it is an approximation to check on validation data.

### In the data: resampling

Random **undersampling** drops majority rows. Training gets cheaper, and information is lost. Random **oversampling** repeats minority rows. For a linear model it acts much like weighting, while a flexible model may memorize the copies. **SMOTE** creates synthetic rows `x_i + u(x_j − x_i)`, where `x_j` is one of the nearest minority neighbors of `x_i` and `u` is uniform on `[0, 1]`. Its points can fall inside another class where classes overlap. Interpolation also has no clear meaning for categorical features, and nearest neighbors become less informative in high dimensions. All three change the class shares, so they shift probabilities in the same way as weights.

Order matters. Split first, then resample only the training rows, and inside cross-validation repeat this within each fold. If resampling comes first, copies of one patient land on both sides of the split, and SMOTE builds training rows from test patients. This is the leakage described in [Why Data Leakage Distorts Evaluation](/ai/why-data-leakage-distorts-evaluation/). Validation and test sets keep the natural class shares.

### In the decision: costs

The third option leaves training unweighted and changes the rule. Let `C(a, k)` be the cost of action `a` when the true class is `k`, and choose the action with the lowest expected cost.

~~~math
a^\star(x)=\arg\min_a\sum_{k=0}^{K-1}C(a,k)\,\hat p(y=k\mid x).
~~~

Argmax is the special case in which all errors cost the same. Costs can change without retraining, but the rule needs trustworthy probabilities. If the model was trained with weights or balanced resampling, apply the prior correction first. Otherwise rarity is counted twice.

## Worked example: 10,000 synthetic patients

This illustrative experiment uses a synthetic dataset with 8,500 routine, 1,200 urgent, and 300 emergency patients. The two features are heart rate and temperature, drawn from normal distributions with invented means and one shared spread, a setting in which the linear softmax form is correct. The question is how three training methods compare on the same test set: (A) standard softmax regression as the baseline, (B) inverse-frequency weights, and (C) oversampling inside the training set. The script also applies the cost rule. In its invented matrix, treating an emergency as routine costs 40, treating it as urgent costs 10, treating an urgent patient as routine costs 5, and a false alarm costs 1 or 2.

The split takes 60% of each class for training. Feature means and scales come from training rows only, and `λ = 0.001` was fixed in advance, so no validation set is needed. The script requires Python 3 and NumPy and reads no files.

~~~python
import numpy as np

SEED = 0
COUNTS = (8500, 1200, 300)                                   # routine, urgent, emergency: 85%, 12%, 3%
CENTERS = np.array([[75.0, 36.8], [93.0, 37.3], [99.0, 38.1]])   # mean heart rate and temperature
SPREAD = np.array([10.0, 0.5])
COST = np.array([[0.0, 5.0, 40.0],                           # COST[action, true class]
                 [1.0, 0.0, 10.0],
                 [2.0, 1.0, 0.0]])


def log_softmax(Z):
    """Row-wise log-probabilities from logits Z, shape (n, K)."""
    Z = Z - Z.max(axis=1, keepdims=True)                     # largest logit becomes 0, so exp cannot overflow
    return Z - np.log(np.exp(Z).sum(axis=1, keepdims=True))


def loss_and_gradient(X, y, W, b, alpha, lam):
    """Weighted cross-entropy + lam / 2 * ||W||^2 for X (n, d), y (n,), W (K, d), b (K,)."""
    rows, weight = np.arange(len(y)), alpha[y]               # weight of each row, set by its true class
    log_p = log_softmax(X.dot(W.T) + b)                      # (n, K)
    loss = -np.mean(weight * log_p[rows, y]) + lam / 2 * np.sum(W ** 2)
    residual = np.exp(log_p)
    residual[rows, y] -= 1.0                                 # P - Y
    residual *= weight[:, None] / len(y)
    return loss, residual.T.dot(X) + lam * W, residual.sum(axis=0)   # scalar, (K, d), (K,)


def fit(X, y, alpha, lam=0.001, steps=1500):
    """Batch gradient descent from zero; b is not penalized."""
    W, b = np.zeros((len(alpha), X.shape[1])), np.zeros(len(alpha))
    scaled = np.column_stack([X, np.ones(len(y))]) * np.sqrt(alpha[y])[:, None]
    rate = 1.0 / (np.linalg.norm(scaled, 2) ** 2 / (2 * len(y)) + lam)   # 1 / curvature bound
    for _ in range(steps):
        _, g_W, g_b = loss_and_gradient(X, y, W, b, alpha, lam)
        W, b = W - rate * g_W, b - rate * g_b
    return W, b


def hand_example():
    z, one_hot = np.array([[2.0, 0.5, -1.0]]), np.array([0.0, 0.0, 1.0])
    p = np.exp(log_softmax(z))[0]
    print("exp(z - m)", np.exp(z - z.max())[0].round(4), "sum", np.exp(z - z.max()).sum().round(4), "p", p.round(4))
    print(f"loss {-np.log(p[2]):.4f} grad", (p - one_hot).round(4), f"| weight 5: loss {-5 * np.log(p[2]):.4f} grad",
          (5 * (p - one_hot)).round(4))
    with np.errstate(over="ignore", invalid="ignore"):
        big = 1000.0 + z
        print("logits + 1000: naive", (np.exp(big) / np.exp(big).sum())[0], "stable", np.exp(log_softmax(big))[0].round(4))


def make_split(rng):
    """Synthetic patients, split 60/40 within each class, scaled with training statistics only."""
    y = np.repeat(np.arange(3), COUNTS)
    X = CENTERS[y] + SPREAD * rng.normal(size=(len(y), 2))
    shuffled = [rng.permutation(np.flatnonzero(y == k)) for k in range(3)]
    train = np.concatenate([rows[:len(rows) * 6 // 10] for rows in shuffled])
    test = np.concatenate([rows[len(rows) * 6 // 10:] for rows in shuffled])
    mean, scale = X[train].mean(axis=0), X[train].std(axis=0)
    return (X[train] - mean) / scale, y[train], (X[test] - mean) / scale, y[test], mean, scale


def train_models(X, y, rng):
    counts, equal = np.bincount(y), np.ones(3)
    alpha = len(y) / (3 * counts)                            # inverse frequency; averages 1 over the rows
    extra = [rng.choice(np.flatnonzero(y == k), counts.max() - counts[k]) for k in range(3)]
    over = np.concatenate([np.arange(len(y)), *extra])       # repeats training rows only
    return alpha, {"A standard": fit(X, y, equal), "B weighted": fit(X, y, alpha),
                   "C oversampled": fit(X[over], y[over], equal)}


def evaluate(p, y, action):
    confusion = np.zeros((3, 3), dtype=int)                  # rows: true class, columns: action
    np.add.at(confusion, (y, action), 1)
    hits, actual, chosen = confusion.diagonal(), confusion.sum(axis=1), confusion.sum(axis=0)
    return confusion, np.array([hits.sum() / len(y), *(hits / actual), hits[2] / chosen[2],
                                np.mean(2 * hits / (actual + chosen)), p[:, 2].mean(), 1000 * COST[action, y].mean()])


def experiment(rng):
    X, y, X_test, y_test, *_ = make_split(rng)
    alpha, models = train_models(X, y, rng)
    log_p = {name: log_softmax(X_test.dot(W.T) + b) for name, (W, b) in models.items()}
    log_p["B corrected"] = log_softmax(log_p["B weighted"] - np.log(alpha))   # undo the weights
    results = {}
    for name in ("A standard", "B weighted", "C oversampled", "B corrected"):
        p = np.exp(log_p[name])
        results[name + ", argmax"] = evaluate(p, y_test, p.argmax(axis=1))
        if name[0] != "C":
            results[name + ", cost"] = evaluate(p, y_test, p.dot(COST.T).argmin(axis=1))
    return y, y_test, alpha, results


if __name__ == "__main__":
    hand_example()
    y, y_test, alpha, results = experiment(np.random.default_rng(SEED))
    print("train", np.bincount(y), "test", np.bincount(y_test), "alpha", alpha.round(3))
    print("model and rule         accuracy  recall: rout  urg   emer  prec emer  macro-F1  mean p emer  cost/1000")
    for name, (_, m) in results.items():
        print(f"{name:<22}{m[0]:9.3f}{m[1]:14.3f}{m[2]:6.3f}{m[3]:7.3f}{m[4]:11.3f}{m[5]:10.3f}{m[6]:13.3f}{m[7]:11.0f}")
    for name in ("A standard, argmax", "B weighted, argmax"):
        print(f"confusion {name}:", results[name][0].tolist())
    runs = [experiment(np.random.default_rng(SEED + r))[3] for r in range(1, 11)]
    print("10 fresh datasets, mean (standard deviation)")
    for name in results:
        m = np.array([run[name][1] for run in runs])
        print(f"{name:<22} recall emer {m[:, 3].mean():.3f} ({m[:, 3].std():.3f})  mean p emer {m[:, 6].mean():.3f}"
              f" ({m[:, 6].std():.3f})  cost/1000 {m[:, 7].mean():.0f} ({m[:, 7].std():.0f})")
    print("numpy", np.__version__)
~~~

Running the script with Python 3.11.4 and NumPy 2.0.2 printed the following output.

~~~text
exp(z - m) [1.     0.2231 0.0498] sum 1.2729 p [0.7856 0.1753 0.0391]
loss 3.2413 grad [ 0.7856  0.1753 -0.9609] | weight 5: loss 16.2066 grad [ 3.928   0.8765 -4.8044]
logits + 1000: naive [nan nan nan] stable [0.7856 0.1753 0.0391]
train [5100  720  180] test [3400  480  120] alpha [ 0.392  2.778 11.111]
model and rule         accuracy  recall: rout  urg   emer  prec emer  macro-F1  mean p emer  cost/1000
A standard, argmax        0.905         0.980 0.487  0.442      0.688     0.685        0.030        553
A standard, cost          0.822         0.865 0.498  0.908      0.356     0.614        0.030        307
B weighted, argmax        0.819         0.846 0.637  0.783      0.412     0.639        0.077        329
B weighted, cost          0.549         0.565 0.333  0.967      0.168     0.393        0.077        536
C oversampled, argmax     0.819         0.846 0.635  0.783      0.410     0.638        0.078        330
B corrected, argmax       0.904         0.980 0.479  0.467      0.675     0.688        0.030        548
B corrected, cost         0.826         0.869 0.502  0.892      0.360     0.618        0.030        310
confusion A standard, argmax: [[3332, 66, 2], [224, 234, 22], [11, 56, 53]]
confusion B weighted, argmax: [[2877, 495, 28], [68, 306, 106], [2, 24, 94]]
10 fresh datasets, mean (standard deviation)
A standard, argmax     recall emer 0.479 (0.069)  mean p emer 0.030 (0.001)  cost/1000 546 (24)
A standard, cost       recall emer 0.885 (0.019)  mean p emer 0.030 (0.001)  cost/1000 305 (12)
B weighted, argmax     recall emer 0.811 (0.025)  mean p emer 0.076 (0.006)  cost/1000 310 (13)
B weighted, cost       recall emer 0.983 (0.014)  mean p emer 0.076 (0.006)  cost/1000 553 (31)
C oversampled, argmax  recall emer 0.806 (0.030)  mean p emer 0.076 (0.005)  cost/1000 312 (14)
B corrected, argmax    recall emer 0.500 (0.070)  mean p emer 0.030 (0.001)  cost/1000 543 (25)
B corrected, cost      recall emer 0.871 (0.028)  mean p emer 0.030 (0.001)  cost/1000 305 (14)
numpy 2.0.2
~~~

The first lines match the hand calculation and show the naive formula failing on large logits. In the confusion matrices, rows are true classes and columns are decisions. Figure 3 plots the three training methods under argmax.

<figure>
  <img src="/images/ai/multiclass-imbalance/measured-comparison-en.svg" alt="Left, bars for three methods. Accuracy: standard 0.905, weighted 0.819, oversampled 0.819. Emergency recall: 0.442, 0.783, 0.783. Emergency precision: 0.688, 0.412, 0.410. Macro-F1: 0.685, 0.639, 0.638. Right, mean predicted emergency probability: standard 0.030, weighted 0.077, oversampled 0.078, with a dashed line at the true test share of 0.030." width="480" height="440">
  <figcaption>Figure 3. Measured test results from the script. Left: weights and oversampling raise emergency recall and lower the other three metrics. Right: both also raise the mean predicted emergency probability to more than twice the true share.</figcaption>
</figure>

Model A reaches 0.905 accuracy, against 0.850 for marking everyone as routine, yet it finds only 53 of 120 emergencies. Model B finds 94, a recall of 0.783. The price is precision, which falls from 0.688 to 0.412, and accuracy, which falls to 0.819. Model C is almost identical to B, as expected for a linear model. Macro-F1 also falls, from 0.685 to 0.639, while the cost per 1,000 patients drops from 553 to 329. The metric gives classes equal weight and knows nothing about the costs.

The probabilities tell the other half of the story. Emergencies make up 0.030 of the test set, and A predicts 0.030 on average. B and C predict 0.077 and 0.078. Dividing out the weights returns B to 0.030.

Changing only the decision works about as well as changing the training. Model A with the cost rule finds 109 of 120 emergencies at a cost of 307. Applying the same rule to B's uncorrected probabilities raises its cost from 329 to 536, because rarity is counted twice. After correction the cost is 310. Across 10 fresh datasets, A with the cost rule averages 305 and B with argmax averages 310, a gap smaller than the standard deviation of either. The evidence supports using one of these methods over plain argmax, whose average is 546. It does not rank them against each other.

## Choosing and checking a method

<div class="table-scroll" role="region" aria-label="Conditions for choosing a multiclass strategy" tabindex="0">

| Condition | One-vs-Rest | One-vs-One | Softmax |
| --- | --- | --- | --- |
| Models to train | `K` | `K(K − 1)/2` | 1 |
| Suitable when | Only a binary learner is available, or labels can overlap | The learner scales poorly with rows and `K` is small | Labels are exclusive and probabilities are needed |
| Probabilities | Need not sum to 1 | Votes only, unless combined by a further step | Sum to 1; calibration still needs checking |
| Main risk | Each subproblem is skewed | Many models, tied votes | One linear score per class may be too simple |

</div>

<div class="table-scroll" role="region" aria-label="Conditions for choosing an imbalance strategy" tabindex="0">

| Condition | Standard training and cost rule | Class weights | Resampling in training |
| --- | --- | --- | --- |
| Suitable when | Costs are known and probabilities are reliable | Only a class label is used, or the rare class is underfitted | The learner accepts no weights, or data must shrink |
| Probabilities | Keep the natural class shares | Shifted; correct before use | Shifted; correct before use |
| If costs change | Change `C` | Retrain, or correct and apply `C` | Retrain, or correct and apply `C` |
| Main risk | Poor calibration in the rare class | Rarity counted twice | Leakage, memorized copies, lost rows |

</div>

Several mistakes recur. Reporting accuracy alone hides the rare class. Setting a price or a reserve from weighted probabilities overstates the risk. Softmax on a multilabel problem forces compatible labels to compete, and independent sigmoids on an exclusive problem allow contradictory answers. Resampling adds no observations: ten emergencies copied 100 times are still ten emergencies. When rare cases are few and overlap heavily with other classes, collecting more of them or measuring a better feature helps more than any reweighting.

Medical triage, fraud detection, and security alerts need further checks. Report recall for each class with the number of cases behind it, on recent local data and within relevant subgroups. Have the people accountable for the outcomes approve the cost matrix. Let trained staff overrule the model, and send uncertain cases to them. Audit a random sample of the cases marked routine, since missed emergencies are found there. Track class shares after deployment, because a change in `π_k` shifts every probability.

## Learning checks

- Softmax regression gives each class a linear score and normalizes the scores jointly. Its gradient is `(P̂ − Y)ᵀX/n`, and subtracting the largest logit prevents overflow.
- Accuracy follows the majority class. Per-class recall and precision show who is missed and how many alarms are false.
- Class weights and balanced resampling raise recall by raising the assumed share of the rare class. Correct the probabilities before treating them as risks.
- Split before resampling, and count rarity once: in training or, after correction, in the cost rule.

### Exercises

1. A model outputs `z = (1, 2, 0)` for an example whose true class is 2. Calculate the softmax probabilities, the loss, and the gradient with respect to `z`. Repeat the loss and gradient with a class weight of 8. State what happens to the probabilities if 100 is added to every logit.
2. A colleague has 10,000 transactions, of which 100 are fraudulent. The colleague applies SMOTE until the classes are equal, splits the result at random, and reports 97% recall and 97% precision on the test part. The model's output is then used as the probability of fraud when setting aside reserves. Identify three problems and correct them. A transaction receives an output of 0.90. Estimate its corrected probability, assuming that the balanced training shifted only the class shares.
3. For one patient, an unweighted and well calibrated model gives `p̂ = (0.90, 0.07, 0.03)` for routine, urgent, and emergency. Use the cost matrix in the script to find the best action. Then multiply the probabilities by the weights `(0.392, 2.778, 11.111)`, normalize, and apply the same cost rule. Explain which decision you would use and what evidence you would request before deployment.

### Answer guidance

1. The shifted logits are `(−1, 0, −2)`, with exponentials 0.3679, 1, and 0.1353 and sum 1.5032. The probabilities are `(0.2447, 0.6652, 0.0900)`, the loss is `2 + log 1.5032 = 2.4076`, and the gradient is `(0.2447, 0.6652, −0.9100)`. A weight of 8 gives a loss of 19.2608 and a gradient of `(1.9578, 5.3219, −7.2798)`. Adding 100 to every logit changes nothing.
2. SMOTE before the split leaks information, so split first and resample only training rows. The test set is half fraud, so its precision does not apply to a 1% population; keep the natural shares in the test set. The outputs reflect a 50% share, so correct them. An output of 0.90 has odds of 9. Multiplying by `0.01/0.99` gives odds of 0.0909 and a probability of 0.083.
3. The expected costs are 1.55 for routine, 1.20 for urgent, and 1.87 for emergency, so the best action is urgent. The weighted probabilities are `(0.401, 0.221, 0.379)`, with costs of 16.25, 4.19, and 1.02, which selects emergency. Use the first decision, since the second counts rarity twice. Request calibration on recent local patients, recall by class and subgroup with case counts, clinical approval of the cost matrix, and an audit of patients marked routine.

### References

- scikit-learn developers. [`LogisticRegression`](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html). API reference, version 1.10. Consulted for the inverse-frequency formula, which it calls `balanced`.
- scikit-learn developers. [Multiclass and multioutput algorithms](https://scikit-learn.org/stable/modules/multiclass.html). User guide. Consulted for the number of One-vs-One classifiers and the multilabel use of One-vs-Rest.

### Further reading

- Christopher M. Bishop (2006). [*Pattern Recognition and Machine Learning*](https://www.microsoft.com/en-us/research/people/cmbishop/prml-book/), Springer. Section 4.1.2, Multiple Classes, and Section 4.3.4, Multiclass Logistic Regression.
- Trevor Hastie, Robert Tibshirani, and Jerome Friedman (2009). [*The Elements of Statistical Learning*](https://hastie.su.domains/ElemStatLearn/), 2nd edition, Springer. Section 4.4, Logistic Regression.
- N. V. Chawla, K. W. Bowyer, L. O. Hall, and W. P. Kegelmeyer (2002). [SMOTE: Synthetic Minority Over-sampling Technique](https://doi.org/10.1613/jair.953). *Journal of Artificial Intelligence Research* 16, 321–357.
- Charles Elkan (2001). [The Foundations of Cost-Sensitive Learning](https://cseweb.ucsd.edu/~elkan/rescale.pdf). *Proceedings of the 17th International Joint Conference on Artificial Intelligence*, 973–978.
- Marco Saerens, Patrice Latinne, and Christine Decaestecker (2002). [Adjusting the Outputs of a Classifier to New a Priori Probabilities: A Simple Procedure](https://doi.org/10.1162/089976602753284446). *Neural Computation* 14(1), 21–41.

Softmax regression draws linear boundaries by modeling class probabilities. The next section, *Support Vector Machines and Kernel Methods*, places a boundary by maximizing its margin to the nearest examples and uses kernels to build nonlinear boundaries.
