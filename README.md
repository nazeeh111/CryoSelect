# CryoSelect

**Which sweep would change the device choice?** CryoSelect plans fixed-temperature DC tests for one engineering decision. Can one transistor meet three load requirements, or should the designer take a fallback route? If admissible current surfaces still give opposite answers it reports the interval and refuses to choose.

## Try the experiment

Python 3.11+ suffices for offline replay. Run from the repository root. No account, network, PDK or numerical fitting package is needed. The simulator checks use ngspice, tested with version 47.

```sh
python3 -m unittest discover -s tests -v
python3 -m cryoselect bound
python3 -m cryoselect witness
python3 -m cryoselect.limits
python3 -m cryoselect replay U01 --budget 1
python3 -m cryoselect replay U09
python3 -m cryoselect.tiles
python3 -m cryoselect benchmark --sensitivity
```

Add `--spice` to `cryoselect.limits`, `witness`, `benchmark` or `cryoselect.tiles` for actual loaded operating-point and current-probe checks. Commands write to `.work/` by default. For a model include, use `python3 -m cryoselect replay U01 --card .work/cell.inc`. A representative card can simulate successfully even when an alternative admissible card reverses the choice. Respect the separate decision status.

## How many sweeps?

The answer depends on the load line, admissible physics and the menu. The starting point is the [NIST SKY130 inventory](data/nist/README.md). It separates the ETest and MPW-5 dies and distinguishes 4 K measurements from room-temperature references. Only two zero-body transfer sweeps are available for the 4 K rail test. The [77 K study](data/README.md) has a different rail, bias grid and die. Each track is retrospective.

- [4 K replay](results/nist/summary.csv) evaluates 25 ETest and 246 MPW-5 records separately. The decision policy uses 32 and 333 sweeps respectively, with 19 and 183 choices matching the independent-file references and 6 and 63 refusals. A family-trained fixed order matches these totals. An endpoint can prove a choice by itself. If both endpoints still straddle the demand, the archive lacks an intermediate transfer test that could settle it.
- [77 K replay](results/uta/summary.csv) uses 34 sweeps for 22 records. Nineteen decisions take one sweep, one takes three, and two remain ambiguous after six. None of the 20 choices disagrees with the separately recorded output-curve reference. Dense acquisition uses 132 sweeps. A fixed direct order uses 35. A two-sweep cap on that fixed order reaches the same 20 decisions in 27 sweeps.
- [In hindsight](results/details/posthoc.json), taking 370 mV first for nMOS and 1,480 mV first for pMOS settles all 20 decidable cases in one sweep each. At a one-sweep cap, the two refusals bring the total to 22. That rule needs a new cohort. These data do not establish a general advantage for adaptivity.
- [Cost theorem](docs/bound.md) gives sharp certificates, a weighted instance lower bound, and a matching worst case of three sweeps for three independent, directly accessible crossing tests. Unlimited refusals admit a zero-cost policy.
- [Stress tests](results/uta/stress.csv) show how a gain error outside the assumed bands can produce wrong decisions. [Coverage](results/details/coverage.json) distinguishes the scalar decision from fidelity everywhere else. No population confidence level or measured time saving follows from the replays.

## The model and its failure modes

The lattice current is nonnegative and nondecreasing in both voltage magnitudes. The default simultaneous band at a reading y is ±(0.25 µA + 5% of |y|). The returned interval bounds the minimum current divided by its required fraction across the three modes. The default threshold is 100 µA. The answer is `single` if the lower bound meets it and `fallback` if the upper bound is below it. `ambiguous` at the limit and `mismatch` both mean abstain. A mismatch means there is no jointly feasible surface. The limits and 0.05 refusal loss are design assumptions.

At 4 K, [two full-sweep fits](results/limits/limits.json) match all 362 permitted readings within their error bands and give opposite choices. A proposed 200 mV transfer merits testing. At 77 K, the [example cards](cards/README.md) exhibit two fits to identical partial summaries. Their capacities are 73.425 and 922.35 µA. A 370 mV drain-bias transfer sweep eliminates the weak fit and certifies the single device. The two dense counterexamples survive every allowed acquisition. A [third example](results/details/offgrid.json) shows exact agreement on all measured lattice knots can still leave an intermediate design point unidentified. The models are behavioral DC subcircuits. Simulated loaded voltages are never counted as measured hardware.

## Use a different specification

`plan` reads JSON from stdin and returns one requested bias or a stop. Input voltages are positive magnitudes in mV. For pMOS negate the measured signed drain current before forming columns. Arrays follow increasing gate order. Unspecified fields have the [77 K defaults](cryoselect/core.py). A nonempty `available` restricts which drain knots may be queried. A custom plan without donors follows a deterministic unresolved-mode order.

```sh
echo '{"spec":{"target":100},"seen":{"370":[276.2,630.1,884.0]},"budget":3}' | python3 -m cryoselect plan
```

## Evidence and handoff

- [Source locks, units and full raw replay](data/README.md)
- [Theorem and policy](docs/bound.md) and [evaluation methods](docs/evaluation.md)
- [Sealed lab protocol](blind/PROTOCOL.md) and [archive-only rehearsal](results/blind/dry_run.json)
- [Explicit limitations and model cards](cards/README.md)

No prospective lab validation has been completed. Original inputs, PDKs, credentials and private lab records are excluded.
