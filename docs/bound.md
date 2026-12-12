# What a sweep can certify

A column is a transfer sweep at a fixed drain magnitude. It costs one by default. Its useful outputs are signed-normalized currents at each specified gate. Other samples within the sweep count toward cost. The order model imposes no constraints at those other gate voltages. Within this menu there is no option to call an individual point a sweep, acquire the final output curves, change temperature or repeat a column.

For gate magnitudes $g_i$, drain magnitudes $d_j$, and current cap $M$, let $F_{ij}\in[0,M]$ be nondecreasing in each index. The data set $S$ gives a band $[a_x,b_x]$ at each measured lattice node. Bands include noise, quantization and a study-specific discrepancy allowance. The scalar capacity is

$$C(F)=\min_i F_{i,j_i}/w_i,\qquad w_i>0.$$

Use one device for $C\ge T$, otherwise take the fallback. The fallback is an engineering route for an inadequate cell. Its performance is outside the data. A wrong decision costs $\min(1,|C/T-1|)$, a correct one zero and a refusal 0.05. This is a declared engineering loss scale. The planner requires sign agreement even at small regret. Its ordering rule minimizes expected sweep count on the restricted donor tree described below. The refusal price enters the reported loss.

## Sharp bounds and impossibility

Use the product order on lattice nodes. Define

$$L(z)=\max(\{0\}\cup\{a_x:x\in S,x\le z\}),\qquad
  U(z)=\min(\{M\}\cup\{b_x:x\in S,x\ge z\}).$$

Every feasible model lies between $L$ and $U$. Both surfaces are monotone because the predecessor set expands and the successor set shrinks. If $L\le U$ everywhere, both obey every measured band, including at points away from the decision. Otherwise there is no fit. Thus $[C(L),C(U)]$ has attainable endpoints. Continuity along convex combinations gives every intermediate value. Decide single if $C(L)\ge T$, fallback if $C(U)<T$ and abstain otherwise. A contradiction is reported separately as a mismatch. None of these bands is a probabilistic confidence interval.

The result survives adaptive stopping whenever all applicable bands contain the same monotone surface simultaneously. An adversarial common gain error larger than the allowance can be undetectable. The model concerns grid values only. Between knots, shape-preserving interpolation is one choice for simulation. The proof gives no universal claim about a circuit at an unqueried intermediate bias.

For the stronger task of proving that a refusal would persist after all remaining sweeps, see [the two extreme completions](full-verdict.md). A proof of persistent ambiguity can have positive cost even though a policy is free to stop early when a budget expires.

## Instance cost

For a consistent complete archive, a sweep certifies each mode for which a predecessor's lower endpoint exceeds or equals the required current. A successor's upper endpoint strictly below a requirement certifies fallback immediately. A single-device certificate is exactly a set cover of all modes by passing witnesses. A fallback certificate is exactly one failing witness. Necessity follows by taking $L$ or $U$ if such witnesses are missing. Sufficiency follows from monotonicity. With positive costs, the cheapest such subset is a lower bound on the price of any reliable decision on that transcript. The evaluator enumerates the subsets, including for nonuniform costs. This is an oracle with hindsight. It never informs the next request. If the full table is ambiguous every subset is ambiguous. A misspecified full table has no such comparator.

## A worst-case bound for adaptive policies

Consider $k$ distinct target columns with strictly increasing gates and strictly decreasing compliance voltages. The targets form an antichain. Choose any $0<\eta<1$ with $(1+\eta)T\max_i w_i<M$. Construct an all-good surface by taking the maximum of zero and the values $(1+\eta)Tw_i$ over all target predecessors of each node, including equality. At any target, independently replace its value by $(1-\eta)Tw_i$. Each strict predecessor has zero current. Each strict successor retains at least the original good value. Every resulting surface remains admissible. Only the target column reveals that bit, even with extra common samples appended to the sweep.

On the all-good instance, a zero-error nonrefusing method must buy each target column. Otherwise an alternative with that bit low has the identical transcript. For costs $c_i$ the lower bound is $\sum_i c_i$. Querying all unresolved targets until a failure or success attains it with exact observations. The bound also applies when exact readings are one allowed noise realization. The matching upper bound under bounded errors requires that every direct band lies on the correct side of its requirement. Without that separation more queries or abstention may be necessary.

For a randomized policy with uniform wrong-choice probability at most $\alpha$ and refusal probability at most $\rho$, couple its random seed across the all-good instance and each single flip. On the all-good instance, accepting while skipping $i$ has probability at most $\alpha$ since the same path is wrong on the flip. Acceptance itself has probability at least $1-\alpha-\rho$. Therefore

$$\mathbb E_{+}[\mathrm{cost}]\ge(1-2\alpha-\rho)_+\sum_i c_i.$$

Allowing unlimited refusals destroys any positive uniform lower bound. This statement concerns the constructed class. It says nothing about the prevalence of these surfaces in silicon.

## How the policy selects a column

A column's symbol is either failure or a bit mask of certified modes. For a finite catalogue of training devices, a state contains the covered mask, unused columns and rows with matching observed symbols. For each candidate, add its unit cost to the empirical probability-weighted optimal continuation cost of its nonterminal outcomes. Take the minimum, with smaller voltage breaking ties. Terminal cost is zero when the modes are covered, failure is proven or the budget of available columns is exhausted. This recursion is optimal on the empirical symbol distribution for the restricted direct-first action set and a full menu budget, by induction on remaining columns. The direct-first policy tries unresolved target columns before other probes. For an unseen history it uses the first unresolved mode in specification order and then nearest remaining bias. A smaller user budget truncates this full-budget policy. Contradictions always stop. The training distribution affects order only, never the certificate.

Run `python3 -m cryoselect bound` for the eight hard-family transcripts. The tests independently enumerate a small integral lattice and check the attainable endpoints, the effect of flipping each hidden bit, and the weighted certificate cost.
