# When can we prove further measurements are futile?

A budget may expire with an interval that straddles the design demand. A stronger reason to stop is **every feasible completion of the remaining menu would still straddle the demand**. This is a theorem about the three specified gates, a fixed sweep menu and the stated error model. It cannot rule out an unseen model violation or an informative sweep outside the menu.

## The task with three possible verdicts

A full transcript assigns a report to each purchased node. Restrict attention to feasible transcripts. A policy must return the same verdict as applying the [order certificate](bound.md) to the full menu, for **every** feasible transcript. Its possible outputs are single, fallback and ambiguous. A budget refusal on its own does not meet this requirement. A mismatch is reported separately when detected.

Assume that each sign-corrected report belongs to the ordered grid of multiples of 0.1 µA between $-M$ and $M$, including both endpoints, and that $M$ is a multiple of 0.1 µA. At value $y$ the band clipped to $[0,M]$ has lower and upper endpoints $a(y), b(y)$. They are both nondecreasing for relative error below one. With absolute allowance at least 0.05 µA every latent value has some report. The admissible error model allows any combination of reports whose bands contain a common monotone surface, including correlated errors.

## Two extreme completions suffice

At a feasible prefix take the sharp order envelopes $L,U$. At each unbought node $x$ form the two reports

$$
 y^+(x) = \max \{y : a(y) \le U(x)\},\qquad
 y^-(x) = \min \{y : b(y) \ge L(x)\}.
$$

Each maximum and minimum is over the finite grid. Keep every existing report fixed.

**Proof.** Some report covers $U(x)$. Since $b$ is nondecreasing, the largest report with $a(y)\le U(x)$ also covers it. Thus all high reports together are feasible with surface $U$. The analogous low reports have witness $L$. In any feasible completion a missing value has a true current between $L(x)$ and $U(x)$. Its report is therefore between $y^-(x)$ and $y^+(x)$. As reports rise both order envelopes rise pointwise. Consequently some completion certifies a single cell exactly when the high completion does, and some completion certifies fallback exactly when the low completion does. An ambiguous prefix is a proof of full-menu ambiguity exactly when neither test succeeds.

If a prefix remains ambiguous and a passing completion exists, the lower envelope of the prefix fails at least one mode. Complete the reports around this envelope to produce a different verdict. The dual argument applies to a failing completion. Thus an early positive or negative verdict also requires the ordinary sign certificate. There is no claim about the probability of these completions. They are constructive tests of distinguishability.

**Skipping a column.** A remaining column is active if either of these conditions holds.

1. A passing completion exists and this column's high reports can certify at least one mode still missing from the prefix.
2. A failing completion exists and this column's low reports can certify a shortfall.

In any feasible completion a missing part of a passing certificate must appear in the high reports of at least one active column. This follows from the maximum over individual predecessors in the lower envelope. A failing witness must appear in the low reports of some active column, by the dual minimum. In particular an inactive column can never supply a missing witness. Recompute the two completions after each acquisition. If a completion can decide there is always an active column. Querying only active columns and stopping when none remains therefore identifies the full-menu verdict after finitely many measurements. Feasibility of the unobserved columns is an assumption. Skipping them can hide contradictions.

## Instance cost, including the cost of establishing ambiguity

For a realized feasible transcript, enumerate subsets of whole columns by nondecreasing positive total cost. A subset identifying the full verdict is sufficient with hindsight. Necessity follows because a universally correct policy seeing only those values has the same history on every feasible completion. If the complete record is ambiguous, the first subset with no possible certificate is optimal. For each strictly cheaper subset the implementation saves a full alternative completing the same observations to a sign certificate. For a positive or negative verdict the ordinary certificate bound applies. Sum these minima across records when each record must be classified separately and the model places no cross-record constraints. The sum is a lower bound on the realized workload. There need not be a common online policy that attains all hindsight minima.

## Results under the declared reporting model

| Track | Single or fallback | Ambiguous | Decision minimum | Refusal minimum | Total minimum | Screened order | Polarity order |
|---|---:|---:|---:|---:|---:|---:|---:|
| ETest, 4 K | 19 | 6 | 19 | 12 | 31 | 32 | 32 |
| MPW-5, 4 K | 183 | 63 | 183 | 126 | 309 | 333 | 333 |
| Independent 77 K | 20 | 2 | 20 | 8 | 28 | 31 | 28 |

The screened order keeps the donor-trained request when active. Otherwise it buys the active bias nearest an unresolved mode's compliance voltage, breaking ties toward lower bias. The polarity comparator is retrospective. At 77 K it tries 370 then 1480 mV for nMOS and the reverse for pMOS, using the nearest active bias thereafter. At 4 K it starts low for nMOS and high for pMOS. Both orders match every original 4 K request. The two supplemental 77 K orders have 44 separate ngspice checks.

For U09 and U13, the four columns at 370, 1110, 1480 and 1850 mV prove ambiguity. On both records, 370 mV certifies modes two and three. The first mode needs 25 µA at 1480 mV. Its band there straddles 25. The 1110 mV successor of the unbought lower-drain points caps their possible contributions below 25. The 1850 mV observations leave no unbought successor to prove a shortfall. There are $1+6+15+20=42$ subsets with at most three columns. Each admits a contrary verdict on both records. A two-sweep cap on the direct grid buys 27 sweeps and happens to classify the same 20 records. Its two refusals lack this guarantee.

See [all subsets and contrary reports](../results/identification/certificates.json), [actual request histories](../results/identification/replays.json), [cost and error metrics](../results/identification/summary.csv) and [checks of 44 supplemental circuits](../results/identification/simulations.json). All alternative reports are mathematical constructions. They are never acquired currents or training inputs.
