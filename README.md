# CryoSelect

**How many cryogenic transistor sweeps justify a DC design decision?** A single MOSFET must meet three resistive load requirements. The planner requests one transfer sweep at a time. It certifies the device, selects a fallback, or reports why it must abstain.

[Paper](paper/measurement-planning.pdf) · [LaTeX submission bundle](paper/arxiv-source.tar.gz) · [Measurement inventory](data/nist/README.md) · [Model cards](cards/README.md) · [Blind test](blind/PROTOCOL.md)

## How few sweeps?

For each **decidable** record in these archives, one sweep suffices in hindsight. The difficult part is choosing that sweep in advance and knowing when more sweeps cannot help. The following comparison charges the planner for proving a refusal would persist even after every permitted sweep. The lower bound applies to policies required to reproduce that full verdict on every consistent record.

| Separate cohort | Records | Decisions | Refusals | Lower bound | Screened planner | Dense | Capacity covered |
|---|---:|---:|---:|---:|---:|---:|---:|
| NIST ETest, nominal 4 K | 25 | 19 | 6 | 31 | 32 | 50 | 23/25 |
| NIST MPW-5, nominal 4 K | 246 | 183 | 63 | 309 | 333 | 492 | 246/246 |
| Beall et al., 77 K | 22 | 20 | 2 | 28 | 31 | 132 | 22/22 |

The last three cost columns count complete gate sweeps. The decisions had zero disagreement with output curves recorded separately on the same devices. **Prospective reliability is unknown.** The error bands are assumptions. The planner declined every reference-qualifying pMOS. A simulated 20% loss of gain caused two wrong choices at 77 K, even with dense measurements.

- **4 K.** Either 100 or 1800 mV drain magnitude can be requested. Both are needed to prove each of the 69 refusals. The result persists when all 181 gate readings per sweep are used. A family-trained fixed order matched the planner. See the [NIST comparisons](results/nist/summary.csv).
- **77 K.** The original trained order spent 34 sweeps. Screening out columns that cannot contribute a certificate reduced this to 31. A retrospective polarity order reached 28, one per decision plus four per refusal. The fixed direct grid with a two-sweep cap spent only 27, leaving its two refusals unproved. The archive provides no evidence of a general advantage for adaptivity. See [all eight original methods](results/uta/summary.csv) and [the stronger test](results/identification/summary.csv).
- **Model scope.** The planner retains the three design-gate readings and charges every acquired point. Imposing monotonicity over every gate reading causes five 77 K records to have no joint fit. [Full-trace checks](results/fulltrace/summary.csv) and [coverage checks](results/details/coverage.json) distinguish the decision from curve accuracy.

## Replay the competing fits

Run in the repository root with Python 3.11 or newer. The core and offline replays use the standard library. The optional live simulations use ngspice, tested with version 47.

```sh
python3 -m cryoselect.limits
python3 -m cryoselect witness
python3 -m cryoselect replay etest-nfet_01v8-8392_11_12 --method screened
python3 -m cryoselect replay U09 --method polarity --budget 2
python3 -m cryoselect replay U09 --method polarity
python3 -m cryoselect replay U01 --method screened --card .work/cell.inc
```

At [4 K](results/limits/limits.json), two monotone surfaces fit the same 362 readings within the bands. Their limiting capacities are 81.09 and 187.76 µA, on opposite sides of the 100 µA demand. At [77 K](cards/witness.json), a withheld 370 mV sweep eliminates the 73.425 µA fit and retains the 922.35 µA fit on that prefix. On U09, two sweeps merely hit the budget. At four, `proved_full_menu_refusal` becomes true. The remaining interval is 99.7–112.3 µA. Both designs are possible.

The [order proof](docs/bound.md) gives a three-sweep worst case for three independently observable crossings. The [completion proof](docs/full-verdict.md) and [witness file](results/identification/certificates.json) show the minimum cost of identifying both decisions and unavoidable refusals. Every cheaper subset on an ambiguous record has a compatible continuation giving a different verdict.

## Plan a new measurement

`plan` reads a JSON object on stdin. Use positive voltage magnitudes in mV and three sign-normalized drain currents per column in µA. For pMOS negate the measured signed current. Keep the order of the specified gates. An empty specification uses the 77 K example. The [NIST specification](data/nist/spec.json) restricts the available drain biases. Omit `spec.available` for the full menu or give a nonempty, strictly increasing array of integer drain knots. Use `"budget": 0` to request no columns on an empty job. With no training pool the planner tries unresolved direct tests first.

```sh
echo '{"spec":{},"seen":{"370":[276.2,630.1,884.0]},"budget":3}' | python3 -m cryoselect plan --method screened
```

The default simultaneous allowance is ±(0.25 µA + 5% of the reported magnitude). Capacity is the minimum of the three boundary currents divided by their required fractions of 0.25, 0.75 and 1. Every feasible surface must agree before a choice is certified. The result reports a capacity interval, worst losses, and an action of `measure`, `single`, `fallback` or `abstain`. A contradiction is a `mismatch`. The screened method uses reports on the signed 0.1 µA grid. A different error model can change the answer. See [loss and evaluation](docs/evaluation.md).

For the archived U01 example above, expect `action` to be `single` and
`interval_ua_exact` to be `["119669/150", "18569/20"]`. The exact
limits and `target_ua_exact` are strings in µA. The numeric
`interval_ua` is a display enclosure. JSON numbers are read as written,
including scientific notation. Keep the original tokens when passing a
job between programs.

A synthetic boundary example shows why this matters. With zero error,
an exact tie at 100 qualifies. A value just below 100 fails. With a
positive allowance on both sides and no remaining budget, the correct
action can instead be `abstain`.

```sh
echo '{"spec":{"absolute":1e-15,"relative":0},"seen":{"370":[25,75,100]},"budget":1}' | python3 -m cryoselect plan
```

Here the interval straddles 100 and the budget is exhausted. The tiny
allowance demonstrates arithmetic only. It says nothing about instrument
resolution. See [decimal inputs and the refusal rule](docs/evaluation.md#decimal-inputs).

## Reproduce and test

```sh
python3 -m unittest discover -s tests -v
python3 scripts/verify_minimum.py
python3 scripts/reproduce.py
python3 scripts/reproduce.py --spice
```

The integer checker independently verifies the 293 minima and 291 contrary completions. The offline runner replays the acquisition logs, scores, stress tests, model cards and stopping decisions. Adding `--spice` simulates the ten counterexample cards. For the complete comparison, obtain the two [hash-verified distributions](data/README.md) and run

```sh
python3 scripts/reproduce.py --all-spice --nist raw/nist --uta raw/uta
```

This rebuilds the inventories, output-curve errors, full-trace tests and archival blind replays. It simulates 2,376 original and 44 additional DC decks. Loaded voltages are circuit simulations. Counts of 181 or 186 points per sweep are acquisition proxies. The archive supplies no measured durations. The behavioral cards cover isothermal DC operation only.

The [lab procedure](blind/PROTOCOL.md) holds final curves with a custodian and rejects unrequested replies. Its optional 4 K arm tests 200 mV after an endpoint refusal and, for still unresolved pMOS, 1400 mV. The [motivation](results/sensitivity/extra_probe.csv) uses already scored output currents. Neither extra transfer has been collected. Original measurement files, third-party models, private transcripts and credentials are excluded.
