---
title: "Missing Values, Outliers, and Data Cleaning"
description: "Trace why values are missing, flag unusual measurements, and fit cleaning rules without leaking held-out data."
date: 2026-12-31T15:07:00Z
topic: "Unsupervised Learning and Feature Engineering"
order: 38
lang: en
socialTitle: "Missing Values, Outliers, and Data Cleaning"
socialDescription: "Read missingness patterns and use training data to fit an imputer and outlier fences."
socialImage:
  src: /images/ai/missing-values-outliers-and-data-cleaning/social-en.png
  alt: "Missing Values, Outliers, and Data Cleaning, with a diagram of parcel masses and their fitted outlier fences."
  width: 1200
  height: 630
tags: [artificial-intelligence, machine-learning, feature-engineering, data-cleaning]
draft: false
---

A warehouse predicts how long a sealed parcel will take to reach the dispatch dock. At routing time, some parcels have no recorded mass. One record says `4000`, with no unit, and another says `12 kg`, heavier than most parcels on that line. A median would give each blank a number, and an upper cutoff could remove both large readings. That would hide three different situations. The scale may have failed to report, the value without a unit may be unusable, and the 12 kg parcel may be a valid shipment whose delay the model still needs to predict.

By the end of this section, you should be able to do four things.

- Use missingness patterns and collection records to investigate why a value is absent.
- Compute a median fill value and interquartile-range fences from training rows.
- Distinguish statistical flags from data errors and choose an action for each.
- Apply the same fitted cleaning rules at evaluation and prediction time.

## What the table can tell you

Start with the meaning of a row, the units for each field, and the point in time when each value becomes available. Here a row represents one parcel at its routing decision. A blank mass could mean the parcel bypassed the scale or the scale failed. A blank second-scan timestamp can mean that the parcel followed a route with only one scan. In that case the field is structurally inapplicable. Preserve that distinction when it matters to the task, for example by retaining a reason code alongside a missing value.

Record missingness before filling any values. For an eligible field, count its blanks and divide by the number of eligible rows. Also compute that fraction by routing line, shift, or device, and inspect which fields go blank together. A single percentage combines very different patterns. If the mass and scale identifier disappear together for one device after a software update, check the device logs and data join. A rate grouped by line can suggest where to look, while the collection history can explain what happened.

For one potentially missing measurement, with the other relevant fields recorded, three mechanisms organize the investigation.

- **Missing completely at random (MCAR).** A logging failure drops readings with a fixed probability independent of parcel mass and the recorded fields. The remaining masses then represent the population in expectation, although the sample is smaller.
- **Missing at random (MAR).** Gaps are more common on line B, but within each line the chance of a gap is independent of the true mass. Here the recorded line accounts for the difference in missingness. Because the mix of lines can change among observed parcels, the pooled observed masses can still misrepresent the warehouse.
- **Missing not at random (MNAR).** A scale can fail to report above its measurement range even after accounting for the recorded line and device. The chance of a gap still depends on the mass that would have been measured.

The same observed rates can fit either of the latter two explanations. The blank cells contain no masses with which to test whether the heaviest parcels vanished. Compare the scale specifications and logs with a sample reweighed on a separate scale. If you cannot verify the mechanism, compare how the downstream decision changes under plausible assumptions about the absent values.

## From a diagnosis to a cleaning rule

Check validity before measuring rarity. A documented unit can justify converting a 4,000 g reading to 4 kg. Without the unit or a reliable source record, retain the raw entry and set it aside for investigation. Likewise, two records with the same tracking ID could be distinct scan events. For a model that needs one row per routing decision, use the event identity and timestamps to resolve repeats. Verify that a join has preserved the expected number of rows per parcel. Joining to multiple scans can silently change the weight a parcel receives in training.

For gaps that remain after these checks, **imputation** supplies a value for the model to use. A median puts each blank at a central observed value. A few extreme magnitudes affect the mean directly, whereas the median depends on rank. The median also minimizes the sum of absolute deviations from a constant. For a constant between two sorted observations, moving it upward increases the distance to each point below it and decreases the distance to each point above it by the same amount. The sum bottoms out where each side has at most half the observations.

For one numeric column, let `x` and `m` be length-`n` vectors of recorded values and missing indicators for `n` rows. Set `mᵢ = 1` for a missing value and `mᵢ = 0` for an observed value. The scalar `c` is the median of valid, observed training masses, and each output `x̃ᵢ` has the same unit as `c` and the observed input.

~~~math
\tilde x_i = \begin{cases}
x_i & m_i=0,\\
c & m_i=1.
\end{cases}
~~~

The completed column has length `n`. It concentrates the missing entries at a single value and can alter the spread and relationships with other columns. Keeping the indicator allows the model to distinguish an imputed 4 from a measured 4. If enough observations are available per line and missingness is plausibly independent of mass within line, a line-specific median can better reflect typical differences. It still assigns a single value within each line and can underestimate masses lost to scale overload. An entirely missing training column supplies no median. At that point, a documented fallback requires evidence from another source, or the workflow needs to proceed without that feature.

For unusual observed masses, the **interquartile range (IQR)** measures the span of the central half of the observed training distribution. Write `Q₁` for the 25th percentile and `Q₃` for the 75th. Subtracting gives the central span, then extending each side by 1.5 of those spans gives the lower and upper fences `L` and `U`.

~~~math
\begin{aligned}
\mathrm{IQR} &= Q_3-Q_1,\\
L &= Q_1-1.5\,\mathrm{IQR},\\
U &= Q_3+1.5\,\mathrm{IQR}.
\end{aligned}
~~~

The quartiles, span, and fences are scalars measured in kilograms. Flag an observed value strictly below `L` or above `U`. The false-alarm rate of this screening convention depends on the distribution. Use the flags to prompt review against a relevant reference population. Small samples give unstable quartiles, and an IQR of zero collapses the fences. Heavy tails or a mixture of routes with different parcel sizes can produce many valid flags. A one-column rule can also miss an unusual combination, such as a common mass paired with a box volume rarely observed at that mass.

## A parcel-by-parcel example

In the synthetic training data, line A records `[2, 3, 4]` kg and line B records `[5, 6, missing, missing]`. The missing fractions are 0/3 for A and 2/4 for B. Dropping the incomplete rows would reduce B's share from 4/7 to 2/5. The pooled observed median is 4 kg. Filling both blanks with 4 kg creates two masses below every measured B parcel, illustrating why a pooled baseline can distort a subgroup.

With the five measured masses sorted, use a linear percentile convention. On a zero-based index, a percentile at fraction `p` is evaluated at position `(5 − 1)p`, with linear interpolation if that position falls between observations. At fractions 0.25 and 0.75 the positions are 1 and 3, giving quartiles of 3 and 5 kg. The IQR is 2 kg, so the fences are `3 − 1.5 × 2 = 0` and `5 + 1.5 × 2 = 8` kg. Apply those fixed numbers to four synthetic held-out records.

<div class="table-scroll" role="region" aria-label="Cleaning four held-out parcel records" tabindex="0">

| Recorded mass | Model input (kg) | Missing indicator | Outside the fences |
| --- | ---: | ---: | ---: |
| Missing | 4 | 1 | 0 |
| 3 kg | 3 | 0 | 0 |
| 12 kg | 12 | 0 | 1 |
| 8 kg | 8 | 0 | 0 |

</div>

<figure>
  <img src="/images/ai/missing-values-outliers-and-data-cleaning/parcel-mass-en.svg" alt="Line A reports three masses. Line B reports two masses and leaves two blank. Among the held-out masses, 8 kg touches the upper fence and 12 kg lies beyond it." width="460" height="350" loading="lazy" decoding="async">
  <figcaption>The synthetic training records supply the missingness counts and the fences. The 12 kg record is flagged against the frozen training reference and retains its measured value.</figcaption>
</figure>

The following example requires Python and NumPy. The two input arrays are one-dimensional, with seven training rows and four validation rows. They represent already validated masses or `NaN` for a missing reading. The transform returns a length-`n` float array and two length-`n` Boolean arrays. Computing flags on the original values keeps the mass supplied by imputation from being mistaken for a measurement.

~~~python
import numpy as np

train = np.array([2, 3, 4, 5, 6, np.nan, np.nan])
validation = np.array([np.nan, 3, 12, 8])

observed = train[~np.isnan(train)]
if observed.size == 0:
    raise ValueError("A training median requires an observed mass.")

fill = np.median(observed)
q1, q3 = np.quantile(observed, [0.25, 0.75], method="linear")
iqr = q3 - q1
if iqr == 0:
    raise ValueError("Review the reference data before using zero-width fences.")
lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr

def transform(values):
    missing = np.isnan(values)
    outside = ~missing & ((values < lower) | (values > upper))
    filled = np.where(missing, fill, values)
    return filled, missing, outside

filled, missing, outside = transform(validation)
print(f"median={fill:g} kg, fences=[{lower:g}, {upper:g}] kg")
print(filled.tolist(), missing.astype(int).tolist(), outside.astype(int).tolist())
~~~

The run gives a median of 4 kg and fences of 0 and 8 kg. It returns masses `[4.0, 3.0, 12.0, 8.0]`, missing indicators `[1, 0, 0, 0]`, and outside flags `[0, 0, 1, 0]`. The lower fence of zero describes this sample's distribution. The separate validity rule for sealed parcels still requires a positive mass.

## How the rule holds up in use

If dispatch records confirm the 12 kg measurement, keep it and check prediction errors on heavy parcels. An incorrect reading with a verifiable source can be corrected. An unresolved reading may need to be quarantined or treated as missing, with the reason recorded. Clipping replaces values above or below chosen limits with those limits. It can limit an extreme input's influence, but it erases differences among values beyond the cutoff. Test clipping against a version that retains valid extremes, especially when delays on heavy parcels matter to the operation.

Split for the intended prediction setting before estimating any fill value, fence, or other data-dependent rule. A model for future shifts should be validated on later shifts. Keep multiple records from a parcel together whenever those records could otherwise appear on both sides. Refit the cleaner in each training fold and apply its frozen parameters to that fold's validation rows. A confirmatory weight recorded at the dock also comes too late for a routing-time prediction, even if it is present in the training export.

Use median filling with an indicator as a baseline. To see whether a line-specific fill helps, run the same model on the same splits with only the fill strategy changed. Compare held-out prediction errors and row coverage overall and by line and missingness status. If a policy abstains on some records, report the affected fraction alongside its error on the records it covers. Once deployed, track missingness and flag rates by line, checking for a device or workflow change before attributing a shift to a change in parcels. For high-stakes uses, require qualified human review before acting on unresolved records that could affect safety or access to a service.

## Takeaways

- Separate missing, inapplicable, invalid, and unusual values using the collection process and the field definition.
- Median imputation gives the model a usable input. Keep an indicator when absence may carry information.
- IQR fences flag departures from a reference distribution. Verify flagged records before deciding how to handle them.
- Learn cleaning parameters within each training split and evaluate their impact on the same held-out population.

## Exercises

1. Synthetic training masses are `[3, 4, 5, 6, 7, missing]` kg. Using the same percentile convention, compute the fill value and fences. Transform validation masses `[missing, 10]` kg and give both flags for each row.
2. Within one line and device, a separate scale finds heavier parcels among blank records than among recorded ones. Identify the missingness mechanism this supports and explain what could happen if training uses complete records only.
3. A colleague computes one median and one set of fences before splitting data by shift. Their features also use the mass later confirmed at the dock. Identify the two leaks and describe how to fix them.

## Answer guidance

1. The median is 5 kg. The quartiles are 4 and 6 kg, so the IQR is 2 kg and the fences are 1 and 9 kg. The first row becomes 5 kg with flags (missing 1, outside 0). The second retains 10 kg with flags (missing 0, outside 1).
2. This supports MNAR relative to the recorded line and device, provided the reweighed sample is representative. Complete records would underrepresent heavier parcels and could give misleading validation results if the same selection is applied there.
3. Fit statistics on the training shifts for each split and reuse them on the later shifts. Construct the inputs from records available by the routing decision, excluding the dock confirmation from model inputs.

## References consulted

- Donald B. Rubin (1976), [Inference and Missing Data](https://people.csail.mit.edu/jrennie/trg/papers/rubin-missing-76.pdf), for the relationship between observed values and the missing-data process.
- NIST/SEMATECH e-Handbook of Statistical Methods, [What are outliers in the data?](https://itl.nist.gov/div898/handbook/prc/section1/prc16.htm), for box-plot fences and the investigation of flagged observations.
- scikit-learn, [Common pitfalls and recommended practices](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage), for fitting preprocessing within training splits.

With these records prepared, the next step is to decide how to represent numeric and categorical features and when to model interactions between them.
