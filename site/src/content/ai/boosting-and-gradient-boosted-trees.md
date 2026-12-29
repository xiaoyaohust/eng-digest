---
title: "Boosting and Gradient Boosted Trees"
description: "Derive the updates for AdaBoost and gradient boosting, fit two trees by hand, and use validation loss to select a stopping round in NumPy."
date: 2026-12-29T05:13:39Z
topic: "Decision Trees and Ensemble Learning"
order: 35
lang: en
socialTitle: "Boosting and Gradient Boosted Trees"
socialDescription: "Derive the updates for AdaBoost and gradient boosting, fit two trees by hand, and use validation loss to select a stopping round in NumPy."
socialImage:
  src: /images/ai/boosting-gradient-boosted-trees/social-en.png
  alt: "Boosting and Gradient Boosted Trees with a validation error curve marked at its minimum."
  width: 1200
  height: 630
tags: [artificial-intelligence, machine-learning, decision-trees, boosting, gradient-boosting]
draft: false
---

A battery lab wants to predict capacity loss from charging temperature. Suppose the mean loss rises gradually as temperature increases. A decision stump, a tree with a single split, returns just two values. It can underpredict near the warm end and overpredict closer to the split. Averaging stumps fitted on bootstrap samples can smooth the transition if their thresholds vary, but the average can retain the systematic errors they share. A second stump can fit the signed corrections left by the first. Its threshold can fall at a different temperature, giving the sum another step.

By the end of this section, you should be able to do four things.

- Explain what each round fits in AdaBoost and gradient boosting.
- Derive pseudo-residuals for squared error and binary log-loss, and compute a leaf update for either loss.
- Fit two stages of a regression ensemble by hand and reproduce a NumPy experiment.
- Use a validation curve to choose a stopping round and interpret the effects of shrinkage and tree depth.

## Fit one correction at a time

Bagging fits trees independently on resampled versions of the original targets and averages their predictions for regression. Deep trees can already describe complex relationships, and averaging reduces the variance caused by unstable splits. Boosting builds a sum of trees in sequence. Each new tree depends on the current ensemble, so it can correct shared errors and reduce the bias of shallow trees. The growing sum can also become sensitive to noise.

Let the training set contain n input–target pairs (xᵢ, yᵢ), and let L(y, F) be the loss incurred by assigning raw score F to target y. Start with the constant that minimizes total training loss. At round m, add the correction hₘ(x), scaled by the learning rate ν. There are M rounds and 0 < ν ≤ 1. Earlier trees stay fixed while the next tree is fitted. This is **forward stagewise additive modeling**.

~~~math
\begin{aligned}
F_0(x)&=\arg\min_\gamma\sum_{i=1}^n L(y_i,\gamma),\\
F_m(x)&=F_{m-1}(x)+\nu h_m(x),\\
m&=1,\ldots,M.
\end{aligned}
~~~

<figure>
  <img src="/images/ai/boosting-gradient-boosted-trees/parallel-vs-sequential-en.svg" alt="Bagging fits two trees in parallel to resampled original targets and averages them. Gradient boosting fits trees in sequence to the current pseudo-residuals and adds scaled corrections to the initial score." width="460" height="520">
  <figcaption>Bagging repeats a fit against the original targets. Gradient boosting recomputes the fitting targets after each update.</figcaption>
</figure>

### AdaBoost changes which examples matter

In binary AdaBoost, labels and base classifier predictions both take values in {−1, +1}. Initialize the score to zero and the sample weights wᵢ⁽ᵐ⁾ to 1/n at m = 1. At each round, fit a classifier to minimize weighted misclassification. Its weighted error εₘ determines its vote αₘ. Add αₘhₘ(x) to the score and classify by the sign of the resulting sum. The indicator 𝕀 equals one when its condition holds. The proportionality in the weight update means the new weights must be normalized to sum to one.

~~~math
\epsilon_m=\sum_i w_i^{(m)}\mathbb I[y_i\ne h_m(x_i)]
~~~

~~~math
\alpha_m=\tfrac12\ln\frac{1-\epsilon_m}{\epsilon_m}
~~~

~~~math
w_i^{(m+1)}\propto w_i^{(m)}e^{-\alpha_m y_i h_m(x_i)}
~~~

The same update follows from minimizing exponential loss L(y, F) = exp(−yF) stage by stage. For a fixed classifier, each sample contributes its current exponential loss times e⁻ᵅ if classified correctly, or eᵅ if misclassified. With current losses normalized into weights, the objective for a trial vote α becomes the expression below. Setting its derivative to zero gives e²ᵅ = (1 − εₘ)/εₘ and yields the vote above.

~~~math
\begin{aligned}
Q(\alpha)&=(1-\epsilon_m)e^{-\alpha}+\epsilon_m e^\alpha,\\
Q'(\alpha)&=-(1-\epsilon_m)e^{-\alpha}+\epsilon_m e^\alpha.
\end{aligned}
~~~

For 0 < εₘ < 1/2 the vote is positive, so mistakes gain relative weight. At 1/2 the vote is zero. A learner above 1/2 needs to be replaced or have its predictions flipped when that is supported. At zero error there is no finite minimizing vote, so an implementation can stop. A consistently mislabeled point can accumulate large weight because exponential loss grows rapidly as its signed margin yF becomes more negative. Gradient boosting retains the stagewise sum and lets us choose a differentiable loss with a different response to such errors.

## Follow the gradient in prediction space

In ordinary parameter gradient descent, a vector θ ∈ ℝᵏ takes a step along −∇θℒ, scaled by a step size η (θ ← θ − η∇θℒ). In gradient boosting, first view the training predictions as a vector **F** = (F(x₁), …, F(xₙ))ᵀ ∈ ℝⁿ. The training loss is a sum over samples, so changing coordinate i changes only the ith term. Its negative derivative at the current ensemble is the **pseudo-residual** rᵢₘ. The vector of these values specifies the direction in which the training scores should move to first order.

~~~math
\begin{aligned}
\mathcal L(\mathbf F)&=\sum_{i=1}^n L(y_i,F(x_i)),\\
r_{im}&=-\left.\frac{\partial L(y_i,s)}{\partial s}
          \right|_{s=F_{m-1}(x_i)} .
\end{aligned}
~~~

A free update to each training score gives no rule for a new input. Friedman’s gradient boosting machine fits a regression tree to the n pseudo-residuals by least squares. This approximates the direction with a function that can also be evaluated on unseen inputs. The tree partitions input space into Jₘ leaf regions Rⱼₘ. After splitting, choose a constant γⱼₘ for each region by minimizing the original loss along that leaf’s direction, exactly or approximately. The sum below describes the correction. Each input falls in one leaf, so it receives just one leaf value from this tree.

~~~math
\begin{aligned}
Q_j(\gamma)&=\sum_{i:x_i\in R_{jm}} L(y_i,F_{m-1}(x_i)+\gamma),\\
h_m(x)&=\sum_{j=1}^{J_m}\gamma_{jm}\mathbb I[x\in R_{jm}].
\end{aligned}
~~~

### Squared error gives ordinary residuals

For L(y, s) = ½(y − s)², differentiating the square gives a factor of (y − s), and differentiating its argument gives −1. The pseudo-residual is therefore the target minus the current prediction. The derivative for a constant prediction γ is nγ − ∑ᵢyᵢ, so the initial prediction is the sample mean ȳ. In a leaf, the same derivative applied to corrections uses residuals as targets. If nⱼₘ is the number of training samples in the leaf, the minimizing correction is their mean residual.

~~~math
\begin{aligned}
\partial_s L(y,s)&=-(y-s),\\
r_{im}&=y_i-F_{m-1}(x_i),\\
Q'_j(\gamma)&=\sum_{i:x_i\in R_{jm}}(\gamma-r_{im}),\\
\gamma_{jm}&=\frac{1}{n_{jm}}\sum_{i:x_i\in R_{jm}}r_{im}.
\end{aligned}
~~~

<figure>
  <img src="/images/ai/boosting-gradient-boosted-trees/stagewise-fit-en.svg" alt="Four plots compare the same sine curve with fitted step functions at rounds 0, 1, 5, and 20. The residual root mean square falls from 1.2649 to 0.1728." width="460" height="500">
  <figcaption>On a noiseless synthetic curve, successive stumps add steps. The residual root mean square falls through rounds 0, 1, 5, and 20.</figcaption>
</figure>

### Binary log-loss gives probability errors

Use labels in {0, 1} here. The raw score s is the log-odds, and p = σ(s) = 1/(1 + e⁻ˢ) is the predicted probability. Binary log-loss is −[y ln p + (1 − y) ln(1 − p)]. Differentiate first with respect to p, then multiply by the sigmoid derivative. The first derivative simplifies to p − y, and differentiating it gives the curvature p(1 − p). The gradient magnitude is at most one per sample.

~~~math
\begin{aligned}
\partial_p L &= -y/p+(1-y)/(1-p),\\
\partial_s p &= p(1-p),\\
\partial_s L &= -y(1-p)+(1-y)p=p-y,\\
\partial_s^2 L &= p(1-p).
\end{aligned}
~~~

For a constant score, the sum of the gradients vanishes when p equals ȳ. The initial score is ln[ȳ/(1 − ȳ)] for 0 < ȳ < 1. An all-one-class sample has no finite optimum for the intercept. For a two-class sample, the regression tree still fits continuous targets rᵢₘ = yᵢ − pᵢ,ₘ₋₁, where pᵢ,ₘ₋₁ is the probability before the update.

Within one leaf, write pᵢ for pᵢ,ₘ₋₁. The first and second derivatives of Qⱼ at zero are sums of the individual derivatives above. One Newton step divides the negative first derivative by the curvature. It minimizes the local quadratic approximation. The exact leaf optimum can differ or be unbounded, for example in a pure leaf. Near probabilities of zero or one, the curvature can be tiny, so implementations may stabilize the denominator or constrain updates. Shrinkage then scales the resulting change in log-odds.

~~~math
\begin{aligned}
Q'_j(0)&=\sum_{i:x_i\in R_{jm}}(p_i-y_i),\\
Q''_j(0)&=\sum_{i:x_i\in R_{jm}}p_i(1-p_i),\\
\gamma_{jm}&\approx-\frac{Q'_j(0)}{Q''_j(0)}
=\frac{\sum_{x_i\in R_{jm}}(y_i-p_i)}
{\sum_{x_i\in R_{jm}}p_i(1-p_i)} .
\end{aligned}
~~~

Gradient boosting can also use a subgradient where the loss has a corner. For absolute error, the pseudo-residual is sign(yᵢ − Fₘ₋₁(xᵢ)), with zero a valid choice at equality. Huber loss uses the ordinary residual near zero and caps its magnitude beyond a threshold. Large errors can dominate a squared-error fit. Both alternatives limit how much a single extreme target contributes to the fitting direction.

## Fit two stumps by hand

Use six synthetic observations with x = (1, 2, 3, 4, 5, 6) and y = (0, 0, 2, 2, 4, 4). Use squared error and ν = 0.5. The starting score F₀ is the target mean, 2. Each stump tries the midpoint between each pair of adjacent x values and chooses the smallest total within-leaf squared error for the current residuals. Break ties at the smaller threshold.

At thresholds 1.5, 2.5, 3.5, 4.5, and 5.5, the first-round split errors are 11.2, 4, 16/3, 4, and 11.2. Choose 2.5, with residual means −2 and 1. Apply half of each correction. The second-round split errors at the same thresholds are 5.8, 4, 17/6, 0.25, and 4.3. Choose 4.5, with residual means −0.75 and 1.5. The table shows each prediction and each residual used in fitting.

<div class="table-scroll" role="region" aria-label="Two rounds of the hand calculation" tabindex="0">

| x | y | F₀ | rᵢ₁ | F₁ | rᵢ₂ | F₂ |
|---|---|---|---|---|---|---|
| 1 | 0 | 2 | −2 | 1 | −1 | 0.625 |
| 2 | 0 | 2 | −2 | 1 | −1 | 0.625 |
| 3 | 2 | 2 | 0 | 2.5 | −0.5 | 2.125 |
| 4 | 2 | 2 | 0 | 2.5 | −0.5 | 2.125 |
| 5 | 4 | 2 | 2 | 2.5 | 1.5 | 3.25 |
| 6 | 4 | 2 | 2 | 2.5 | 1.5 | 3.25 |

</div>

Training MSE divides the sum of squared prediction errors by six. The three sums are 16, 7, and 1.9375, giving MSEs of 2.6667, 1.1667, and 0.3229. The split errors used to choose a stump describe its fit to the residuals before shrinkage. The MSEs describe the ensemble after the scaled update.

## Choose how far to fit

The number of boosting rounds is a capacity control. Training loss can keep falling while validation loss rises after the ensemble starts fitting noise. With bagging or random forests, adding trees primarily makes the average more stable for a fixed tree-growing procedure. In boosting, each additional tree changes the fitted function to address errors in the current ensemble.

- **Shrinkage and rounds.** A smaller ν often needs a larger M. Smaller changes can improve validation loss, at the cost of more stages. Changing ν can change the next tree’s splits, so multiplying the round count by a fixed factor gives only a starting point.
- **Early stopping.** Track loss on a validation split. Choose the round with the lowest observed loss and retain its predictions. In a long run, a patience window allows several consecutive rounds without improvement. Reserve the test set until model choices are fixed.
- **Tree structure.** A depth-d path tests at most d distinct features, which bounds the order of interactions a tree can represent. A sum of stumps represents additive effects. Use `max_depth` or `max_leaf_nodes` to constrain structure, and `min_samples_leaf` to keep individual corrections from relying on too few observations.
- **Stochastic gradient boosting.** Sample rows without replacement at each round with `subsample` below 1. Column sampling separately restricts candidate features. Either can reduce correlation between the trees’ corrections and make split search cheaper. Too little data per stage can weaken the fit, especially for rare patterns.

## Reproduce the validation curves

This illustrative experiment uses Python and NumPy alone. The synthetic feature matrix has shape (1180, 6). Two columns determine the signal through a sine term and an interaction, four are noise features, and independent Gaussian noise with standard deviation 0.8 is added to the targets. Split the draws into 180 training, 400 validation, and 600 test rows. The regression experiment compares four boosting configurations. Each uses three training rows per leaf at minimum. A single depth-six tree and two 100-tree averages at the same depth are baseline models. The forest samples two feature candidates at each split, and both averages share the same bootstrap draws.

Each call to `boost` returns a matrix of raw scores with one row per stage, including stage zero, and one column per evaluation sample. The tree chooses splits on pseudo-residuals. At a leaf, dividing their sum by the sum of curvatures gives either the residual mean or the binary Newton update. The binary example draws separate labels from the sigmoid of the noiseless signal. The script also fits a one-dimensional noiseless slice for the earlier figure.

~~~python
import numpy as np


def fit_tree(x, target, curvature, depth, rng=None, max_features=None):
    # Search CART splits by squared error on the supplied targets.
    leaf = (target.sum() / curvature.sum(),)
    if depth == 0 or len(target) < 6:
        return leaf
    features = range(x.shape[1])
    if max_features is not None:
        features = rng.choice(x.shape[1], max_features, replace=False)
    best_gain = 0.0
    split = None
    for feature in features:
        order = np.argsort(x[:, feature], kind="stable")
        values = x[order, feature]
        counts = np.arange(1, len(target))
        sums = np.cumsum(target[order])
        # Subtract the parent score to get the reduction in squared error.
        gain = (
            sums[:-1] ** 2 / counts
            + (sums[-1] - sums[:-1]) ** 2 / (len(target) - counts)
            - sums[-1] ** 2 / len(target)
        )
        valid = (values[:-1] < values[1:]) & (counts >= 3)
        valid &= len(target) - counts >= 3
        gain[~valid] = -np.inf
        cut = gain.argmax()
        if gain[cut] > best_gain:
            best_gain = gain[cut]
            split = feature, (values[cut] + values[cut + 1]) / 2
    if split is None:
        return leaf
    feature, threshold = split
    left = x[:, feature] <= threshold
    children = [
        fit_tree(x[mask], target[mask], curvature[mask], depth - 1, rng, max_features)
        for mask in (left, ~left)
    ]
    return feature, threshold, *children


def predict(tree, x):
    if len(tree) == 1:
        return np.full(len(x), tree[0])
    feature, threshold, left, right = tree
    mask = x[:, feature] <= threshold
    result = np.empty(len(x))
    result[mask] = predict(left, x[mask])
    result[~mask] = predict(right, x[~mask])
    return result


def sigmoid(score):
    return np.exp(-np.logaddexp(0, -score))


def boost(x, y, evaluation, rate, depth, rounds, binary=False):
    # Store raw predictions at every round, including the initial constant.
    mean = y.mean()
    initial = np.log(mean / (1 - mean)) if binary else mean
    train = np.full(len(y), initial)
    history = np.empty((rounds + 1, len(evaluation)))
    history[0] = initial
    for m in range(1, rounds + 1):
        probability = sigmoid(train) if binary else train
        curvature = probability * (1 - probability) if binary else np.ones(len(y))
        # Floor near-zero binary curvature for this teaching implementation.
        tree = fit_tree(x, y - probability, np.maximum(curvature, 1e-8), depth)
        train += rate * predict(tree, x)
        history[m] = history[m - 1] + rate * predict(tree, evaluation)
    return history


def signal(x):
    return 1.7 * np.sin(2.8 * x[:, 0]) + 1.3 * x[:, 0] * x[:, 1]


def mse(y, prediction):
    return np.mean((prediction - y) ** 2, axis=-1)


rng = np.random.default_rng(23)
x = rng.uniform(-1, 1, (1180, 6))
y = signal(x) + rng.normal(0, 0.8, len(x))
train_x, val_x, test_x = np.split(x, [180, 580])
train_y, val_y, test_y = np.split(y, [180, 580])
evaluation = np.concatenate([train_x, val_x, test_x])
curves = {}
print("rate depth round train_MSE val_MSE final_val_MSE test_MSE")
for rate in (0.5, 0.1):
    for depth in (1, 3):
        history = boost(train_x, train_y, evaluation, rate, depth, 300)
        train, val, test = np.split(history, [180, 580], axis=1)
        train_error, val_error = mse(train_y, train), mse(val_y, val)
        best = val_error.argmin()
        curves[rate, depth] = train_error, val_error
        print(f"{rate:.1f} {depth} {best:3d} {train_error[best]:.4f} "
              f"{val_error[best]:.4f} {val_error[-1]:.4f} {mse(test_y, test[best]):.4f}")

unit = np.ones(len(train_y))
single = fit_tree(train_x, train_y, unit, depth=6)
print(f"single tree test MSE {mse(test_y, predict(single, test_x)):.4f}")
draws = rng.integers(len(train_y), size=(100, len(train_y)))
for name, features in (("bagging", None), ("random forest", 2)):
    trees = [fit_tree(train_x[i], train_y[i], unit, 6, rng, features) for i in draws]
    average = np.mean([predict(tree, test_x) for tree in trees], axis=0)
    print(f"{name} test MSE {mse(test_y, average):.4f}")

# Fit a noiseless one-dimensional slice for the stage-by-stage figure.
grid = np.linspace(-1, 1, 161)[:, None]
truth = 1.7 * np.sin(2.8 * grid[:, 0])
stages = boost(grid, truth, grid, rate=0.5, depth=1, rounds=20)
print("slice round residual_RMS")
for m in (0, 1, 5, 20):
    print(f"{m:2d} {np.sqrt(mse(truth, stages[m])):.4f}")

# Use the same feature split with independently sampled binary labels.
labels = rng.binomial(1, sigmoid(signal(x)))
label_train, label_val, _ = np.split(labels, [180, 580])
scores = boost(train_x, label_train, val_x, 0.1, 2, 25, binary=True)
log_loss = np.mean(np.logaddexp(0, scores) - label_val * scores, axis=1)
print(f"binary validation log-loss at rounds 0 and 25: {log_loss[0]:.4f} {log_loss[25]:.4f}")
~~~

The table reports the minimum validation MSE over rounds 0 through 300 for each configuration, the validation MSE at round 300, and the test MSE at the selected round. Choose a configuration using only validation MSE. The held-out scores compare the fixed configurations and baselines after this selection.

<div class="table-scroll" role="region" aria-label="Measured regression errors on synthetic data" tabindex="0">

| Model | Selected round | Train MSE | Validation MSE | Validation MSE at 300 | Test MSE |
|---|---:|---:|---:|---:|---:|
| Boosting, ν = 0.5, depth 1 | 9 | 0.7844 | 0.8665 | 1.1277 | 0.9413 |
| Boosting, ν = 0.5, depth 3 | 5 | 0.3477 | 0.7448 | 0.9732 | 0.8196 |
| Boosting, ν = 0.1, depth 1 | 82 | 0.7176 | 0.8605 | 0.9083 | 0.9239 |
| Boosting, ν = 0.1, depth 3 | 27 | 0.3563 | 0.7280 | 0.9104 | 0.8003 |
| Single tree | — | — | — | — | 1.0659 |
| Bagging | — | — | — | — | 0.8144 |
| Random forest | — | — | — | — | 0.9664 |

</div>

<figure>
  <img src="/images/ai/boosting-gradient-boosted-trees/validation-curves-en.svg" alt="Measured training and validation mean squared errors by boosting round for depth-three trees. Validation MSE bottoms out at round 5 for learning rate 0.5 and at round 27 for 0.1, then rises while training MSE continues to fall." width="460" height="500">
  <figcaption>Depth-three trees on synthetic data. Each dot marks the validation minimum, where the dashed curve changes from a net decrease to a net increase.</figcaption>
</figure>

With depth three, reducing ν from 0.5 to 0.1 moves the validation minimum from round 5 to round 27 and lowers its value from 0.7448 to 0.7280. The depth-one models have higher validation error at either rate. The interaction in the synthetic signal gives deeper trees a useful split structure. Bagging is close to the selected boosting model on the test split. At each forest split, sampling two candidates from six can leave out both signal features. These measurements come from one draw and one set of baseline settings. In the separate binary example, validation log-loss falls from 0.6926 at round zero to 0.6422 at round 25.

## Match the ensemble to the data

<div class="table-scroll" role="region" aria-label="Comparison of three ensemble methods" tabindex="0">

| Consideration | Bagging and random forests | AdaBoost | Gradient boosted trees |
|---|---|---|---|
| Fitting target and schedule | Original labels on independent bootstrap samples | Weighted classification error, in sequence | Negative loss gradients, in sequence |
| Main effect with these base trees | Lower variance of deep trees | Lower bias of weak classifiers | Lower bias of shallow trees, with variance controlled by regularization |
| Increasing the number of trees | Stabilizes the average for fixed tree settings | Can concentrate weight on label errors | Can fit noise after validation loss bottoms out |
| Settings that matter | Tree depth and feature sampling | Base tree strength and number of rounds | Shrinkage, stopping round, depth, and sampling |
| Sensitivity to extreme observations | Depends on split and leaf criteria | Exponential loss amplifies large negative margins | Depends on the loss and the leaf updates |
| When to try it | Deep trees are unstable and training can be parallelized | Binary labels are clean and weak classifiers can beat chance | Structured data with systematic errors that shallow trees can correct |

</div>

Successive boosting rounds depend on one another, so they cannot train independently as trees in a forest can. On a noisy or small dataset, inspect whether the selected round and validation loss are stable across splits. Also inspect predictions near the edge of the training inputs. A tree sum may produce a value outside the observed target range, but once an input passes every learned threshold along a feature, further changes in that feature leave the score constant. The sum cannot continue a rising or falling trend there.

For high-risk decisions, use a time-ordered split when predictions will be made on future cases, and keep a final test set separate from early stopping and calibration. Check probability calibration on held-out observations and report errors for relevant subgroups, including their sample counts. Route cases requiring judgment to a qualified reviewer and monitor subgroup errors after deployment.

### Takeaways

- AdaBoost reweights examples through exponential loss. Gradient boosting fits a tree to the current negative loss gradients.
- Gradient boosting uses regression trees for binary log-loss because the pseudo-residuals are continuous. The leaf correction changes the log-odds.
- Squared error gives ordinary residuals and mean leaf corrections. Huber and absolute error limit the influence of extreme residuals on the fitting direction.
- Select the learning rate, tree structure, and stopping round using validation data. Evaluate the chosen setup on a separate test set.

### Exercises

1. In the hand example, change the learning rate to 1 and keep the first threshold at 2.5. Compute F₁, the second-round residuals, the second threshold, and F₂.
2. In a binary leaf, the current probabilities are (0.2, 0.4, 0.7) and the labels are (1, 0, 1). Compute its pseudo-residuals and one Newton leaf correction before shrinkage.
3. With ν = 0.1, your run ends at 20 rounds while validation loss is still falling. A run with ν = 0.5 bottoms out at round 8 and then rises. Describe how to compare the two without using the test set.

### Answer guidance

1. The first update gives F₁ = (0, 0, 3, 3, 3, 3). The residuals are (0, 0, −1, −1, 1, 1). Reevaluate all five thresholds. At 4.5 the within-leaf squared error is 1, the smallest. The two corrections are −0.5 and 1, giving F₂ = (−0.5, −0.5, 2.5, 2.5, 4, 4).
2. The pseudo-residuals are (0.8, −0.4, 0.3). Their sum is 0.7 and the curvature sum is 0.16 + 0.24 + 0.21 = 0.61. The raw log-odds correction is 0.7/0.61 ≈ 1.1475.
3. Extend the smaller-rate run under the same validation protocol, allowing for a later minimum. Compare the best observed validation losses and the training budget. Use the independent test set after selecting the configuration.

### References

Consulted sources

- Freund and Schapire (1997), [A Decision-Theoretic Generalization of On-Line Learning and an Application to Boosting](https://doi.org/10.1006/jcss.1997.1504).
- Friedman (2001), [Greedy Function Approximation: A Gradient Boosting Machine](https://doi.org/10.1214/aos/1013203451).
- Friedman (2002), [Stochastic Gradient Boosting](https://doi.org/10.1016/S0167-9473(01)00065-2).

Further reading

- Hastie, Tibshirani, and Friedman (2009), [The Elements of Statistical Learning](https://link.springer.com/book/10.1007/978-0-387-84858-7), Chapter 10, “Boosting and Additive Trees.”

The next section, **Core Ideas Behind Modern Gradient Boosting Frameworks**, builds on these updates to explain how libraries score splits and grow trees efficiently on larger datasets.
