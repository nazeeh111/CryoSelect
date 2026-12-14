# Evaluation and reproduction

## Decision

All current values are sign-corrected µA. At 100 µA demand the three modes must supply 25, 75 and 100 µA at their respective limiting drain voltages. Choose a single cell only if all three requirements hold. Otherwise choose the fallback design route. The cost convention and the attainable interval are in [the bound](bound.md). The fallback has no simulated performance claim. The margin is the limiting normalized current minus 100 µA. Equality chooses the single cell.

| Cohort | Rail | Pull resistance | Gate magnitudes | Drain limits | Transfer columns |
|---|---:|---:|---|---|---|
| NIST 4 K and separate RT references | 1.80 V | 16 kΩ | 1.20, 1.50, 1.80 V | 1.40, 0.60, 0.20 V | 0.10, 1.80 V |
| Beall et al., 77 K | 1.85 V | 14.8 kΩ | 1.11, 1.48, 1.85 V | 1.48, 0.74, 0.37 V | 0.01, 0.37, 0.74, 1.11, 1.48, 1.85 V |

The labels use zero-body output sweeps, acquired along the other axis on the same device. Each gate's actual drain-current reading at its specified limit is divided by its required fraction. The minimum of the three is the scalar reference. There is no interpolation, train/test row split or averaging across studies. Acquisition is simulated by revealing whole archive columns once. The bounded methods retain the three gate readings, rounded to 0.1 µA, in the order model. Other values do not constrain it. Every point delivered by the archive sweep is charged. Full transfer data additionally supply the extraction baseline. A shorter three-reading laboratory sweep is a separate, untested protocol.

## Decimal inputs

`python3 -m cryoselect plan` reads the supplied JSON numbers as exact
decimal values, using the [JSON decoder's numeric hooks](https://docs.python.org/3/library/json.html)
and [rational arithmetic](https://docs.python.org/3/library/fractions.html).
It compares the lower bound to the inclusive target and the upper bound
to the strict shortfall condition **before** formatting either endpoint.
No epsilon is added. A client that already rounded a number before
sending it cannot recover discarded digits.

- `interval_ua_exact` and `target_ua_exact` contain integers or fractions
  written as strings. The two endpoints are null for inconsistent data.
- `interval_ua` keeps numeric endpoints, rounded outward for display.
  The displayed interval can include a boundary that the exact interval
  misses. Use the exact fields and status for comparisons.
- `screened` and `polarity` require reports on the signed 0.1 µA grid.
  An off-grid number is rejected even when it would round to a valid tenth.
  An expired budget does not prove a full-menu refusal. Check
  `proved_full_menu_refusal` to distinguish the two cases.

For screening, write the absolute and relative allowances as $a$ and $r$.
At a feasible current $x$, the highest compatible signed reading is
$(x+a)/(1-r)$ rounded down to a tenth. The lowest is $(x-a)/(1+r)$
rounded up when $x\ge a$, and $(x-a)/(1-r)$ rounded up otherwise.
Clip both to the signed cap. These are the two end reports in the
[completion argument](full-verdict.md). The packaged custom planner
checks their feasibility using the original order propagation.

For a custom job, omit `spec.available` to use all drain knots. A restriction
must be a nonempty, strictly increasing list of integer knots. Empty arrays,
nulls, booleans and numeric placeholders are rejected. Use the budget to
limit requests to the existing transcript. Earlier custom inputs with
`"available": []` can omit that field to retain the old full-menu behavior.

The uncertainty order compares squared widths as fractions, including
widths measured from zero. Only an exact tie uses the central-index and
lower-bias preferences.

This path is specific to custom JSON jobs. The eight files hashed by
the historical blind protocol and the released cohort replays remain
unchanged. The independent integer checker uses a finer internal grid of
1/200 µA for the original bands.

## Instrument and model assumptions

The absolute allowance of 0.25 µA covers a chosen 0.10 µA instrument term, 0.05 µA rounding and 0.10 µA mismatch allowance. The relative term is 0.05 of reported magnitude, partitioned as 0.01 gain and 0.04 discrepancy. These decompositions are scenarios. The 77 K study reports a noise floor of 100 nA. That does not establish a simultaneous bound for either study. No trace is treated as Gaussian or independent. Correlated offsets are permitted within the bands. Current is bounded by 10 mA. Reverse-biased polarity, body effects, geometry extrapolation, temperature drift, self-heating and sweep hysteresis require separate data. A violation can trigger an empty set or remain undetected. No confidence coefficient is assigned to these bounds.

## Orders and stopping

All robust comparisons use the same certificate and budget. The only mandatory full-menu acquisition is dense. Extraction alone is an explicitly unguarded point baseline. Training consists exclusively of transfer summaries from the same tile, family and temperature with the held geometry removed. At 77 K this is one study and one family per polarity. The RT holdout in the NIST track uses 4 K training and omits matching geometry. Geometry and family are known design metadata. No policy receives the reference label or any held-out future column as a feature.

| Key | Rule |
|---|---|
| grid | Low and high endpoints, then the unused column farthest from those already chosen. |
| direct | At 77 K, 370, 1480, 740 mV, then other columns in ascending order. |
| high-first | At NIST, 1800 mV then 100 mV. |
| fixed-trained | Minimize the training total by exhaustive search over fixed permutations, breaking ties lexicographically. |
| elr | Fit an 11-sample OLS line about each eligible gate point on the lowest-drain transfer, take the largest positive slope and correct its voltage intercept by minus half the drain voltage. Extrapolate via a square-law current capped at 10 mA. One sweep, no interval. |
| elr-guarded | Same extraction first. Query the directly available, unresolved mode with lowest predicted normalized current next. Use the fixed grid if none is available. All decisions need the regular order certificate. |
| uncertainty | Maximize the sum of squared feasible current widths at the candidate column. Ties favor central lattice indices and then lower bias. |
| decision | Optimize expected stopping cost over empirical certificate outcomes, with directly accessible unresolved modes first. For two actions the only scheduling choice is the first column. |
| dense | Force all available transfer sweeps. All output curves remain withheld. |

For ELR the slope divided by the low drain voltage is beta. With overdrive u = max(gate minus threshold, 0) and x = min(u, drain), predict beta times x times (u minus x/2). This is a deliberately simple textbook baseline. It does not reimplement the 77 K BSIM4 extraction paper. The standard and guarded variants expose the difference between ordering by a fit and trusting that fit.

## Cost of a justified refusal

[The stronger criterion](full-verdict.md) requires the same single, fallback or ambiguous verdict that a full consistent transcript would give. The two additional orders `screened` and `polarity` discard biases with no possible remaining witness. The polarity-specific first biases were chosen after seeing the archive. The `decision` order above is the original trained policy. The stronger comparison has a separate [set of traces](../results/identification/replays.json), [cost summaries](../results/identification/summary.csv) and [proofs](../results/identification/certificates.json). The 44 additional 77 K circuit tests are distinct from the original 2,376. Both screened orders follow exactly the tested decision paths at 4 K.

In every feasible result, `worst_loss` reports the largest loss of each action over the final capacity interval. A separate [price analysis](../results/sensitivity/prices.csv) holds the acquisition paths fixed and allows a terminal action when its worst regret is strictly below the refusal charge. At charge 0.05, this yields four extra choices in MPW-5 and two at 77 K. The extra choices carry positive worst-case regret. The default rule continues to require sign agreement.

## Reading the outputs

- Error among decisions divides wrong nonrefusals by the number decided. Refusals include infeasibility. Mean design regret excludes refusals. Mean charged loss adds a fixed 0.05 per refusal and divides by all cases. A threshold is never moved after an individual reveal.
- Scalar coverage is the fraction of independent-file reference capacities contained in the returned intervals, counting mismatches as uncovered. ELR supplies only a point estimate. Its interval coverage is undefined. The two ETest misses are near-zero pMOS readings with reversed sign after normalization. Their normalized reference capacities are −1.48 and −0.12 pA. The nonnegative feasible set cannot cover negative values. Both designs are far below demand. Signed readings were retained.
- Curve NMAE sums absolute errors over all points of the three sealed output curves, divides by their summed absolute measured current and reports the median across records. The simulator uses a representative completion. Its interpolation error and convergence are separate from certification.
- The oracle sees all transfer columns only after replay. An absent certificate is reported as null. The per-case bound applies to robust decisions. There is no positive lower bound on the price of always refusing. The average excess excludes ambiguous outcomes and the point estimator.
- `sweeps` is a count. `points` charges 181 readings per NIST sweep and 186 per 77 K sweep. Duration is null. Simulator execution and downloads are not device acquisition time. No wall-clock gain is inferred.
- `results/uta/stress.csv` separates frozen historical data with a shifted test device from rescaling and retraining on the entire archive. The independent-file reference is fixed in both scenarios. Threshold and budget sensitivity analyses reuse the same records. No additional sample size is claimed.
- [Selection by polarity](../results/sensitivity/selection.csv) compares qualifying devices with those actually selected. Every qualifying pMOS in the three cryogenic cohorts is refused. The [extra-probe analysis](../results/sensitivity/extra_probe.csv) reuses sealed outcomes after scoring to propose candidate drain biases. It gives no independent estimate of actual transfer yield.
- The [full-trace audit](../results/fulltrace/records.csv) uses every signed gate reading, including zero gate, to recompute order bounds and joint feasibility with the same bands. It is a diagnostic of a stricter model. All NIST verdicts agree. The five conflicts at 77 K occur on the 10 mV column.
- The choices of class, bias points, tolerances and design threshold are retrospective. The comparisons pair archived records. The [blind protocol](../blind/PROTOCOL.md) fixes proposed new-cohort criteria.
