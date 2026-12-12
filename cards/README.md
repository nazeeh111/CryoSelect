# DC model cards

These are three-terminal, isothermal **ngspice behavioral subcircuits**. Instantiate `X1 drain gate source CELL`. Body and source are tied. Currents are from drain to source, positive for nMOS and negative for pMOS at the supported signed biases. Each include defines the same local name. Include one card per deck or give independently generated cards distinct names with `cryoselect.spice.card`. All voltages in a circuit are volts and currents amperes.

| Includes | Study folder | Physical scope | Evidence and intended use |
|---|---|---|---|
| `weak.inc`, `strong.inc` | U01 | 77 K LVT nMOS, W/L = 1.6/0.15 µm | Competing completions of three transfer summaries. Only strong survives the 370 mV test. Neither is claimed to fit the remaining archive. |
| `U09_lower.inc`, `U09_upper.inc` | U09 | 77 K LVT pMOS, W/L label 1.6/0.35 µm | Extremal fits to six transfer summaries at the three specified gates. The gate sweeps cannot certify the decision. |
| `U13_lower.inc`, `U13_upper.inc` | U13 | 77 K LVT pMOS, W/L = 5/0.35 µm | Same dense ambiguity experiment on the wider pMOS. |
| `../results/details/early.inc`, `late.inc` | U01 | As above | Alternative completions through the same six drain knots with an extra point at 0.55 V. Only for the separate 1 mA test. |

## Fit definition and limits

At each gate knot, a piecewise-linear current function is evaluated on the drain axis. Linear gate weights blend these functions. Each card imposes zero current at zero drain and clamps input magnitudes at 1.85 V, with a linear gate extension down to zero. The extensions stabilize DC evaluation. Evidence covers the three gate magnitudes 1.11, 1.48 and 1.85 V and only the characterized drain knots. Interior slopes, extrapolation, local derivatives, the off state, subthreshold leakage and reverse operation are unvalidated. No body effect, geometry scaling, temperature law, transient charge, capacitance, noise, self-heating or process corners. Use them only for the specified DC task. Process sign-off requires a separate validated model.

The nominal replay model takes the midpoint of the **projected feasible intervals at measured knots**, interpolates along drain from zero, and holds the last point flat. One convenient completion can give a definite load voltage even when the interval forces refusal. The planner always uses both extremal capacities. A full-menu check at U01 gate 1.11 V and drain 1.85 V excludes the strong example's flat continuation (356.1 µA versus a lower bound of 358.185 µA). This does not affect its consistency with the documented partial observations and one reveal.

## Circuit test

Each deck contains three independent resistive loads and three clamped probes. Rail magnitude is 1.85 V. The standard load resistances are 14.8, 14.8 and 14.8 kΩ. For each gate, the compliance drain is the largest permitted output magnitude. The resistor supplies exactly the required current there. With a monotone device the load line has a unique crossing. A lower output magnitude means the cell can provide at least the requested current. A negative rail and gate biases implement the pMOS sign convention.

Run `ngspice -n -b weak.cir` in a scratch copy of this directory. It writes `op.dat`. The first column is the scale. Each successive pair is an output voltage and a voltage-source probe current, opposite the transistor current. The automated harness checks finite values, rail bounds, all three clamped currents within 0.0002 µA, each loaded KCL residual within 0.002 µA and load decisions for nonrefusing runs. The reported convergence count is the number of successful full decks. A circuit simulation is never a measured circuit outcome.

The machine-readable parameters and comparison are in [witness.json](witness.json). The study-specific acquisition summaries and raw-data derivation are documented in [data](../data/README.md).

## NIST full-sweep counterexample

The [4 K pair](../results/limits/limits.json) uses ETest nfet_01v8 at site 8392_11_12, 0.42/0.15 µm. Check the exact identifier in [the inventory](../data/nist/devices.csv). Both models use a 1.8 V rail and 16 kΩ loads. Their gate curves at 0.1 and 1.8 V drain are shared at every 10 mV reading. The complete fit anchors are in [anchors.json](../data/nist/anchors.json). Zero gate is anchored at zero after a band check. At positive gates, project all endpoint readings onto order intervals, then use their midpoint. Blend the two common curves at drain magnitudes 100, 200, 600, 1400 and 1800 mV using nondecreasing fractions (0, .02, .15, .65, 1) or (0, .60, .85, .97, 1). Interpolate linearly between them.

The resulting 81.09428 and 187.7644 µA capacities give opposite choices. Both models pass an ngspice sweep over every gate point on each endpoint. The sealed output reference gives 135.45 µA. Neither full transfer acquisition nor remeasuring those same model endpoints exactly identifies the shape between them. The [diagnostic](../results/limits/post_lock_proxies.csv) takes three currents at an intermediate bias from already sealed output curves to test possible new probes. These are outcome-derived proxies. The planner never uses them for acquisition or scoring. The proposed 200 mV transfer and optional 1400 mV pMOS follow-up require new lab data.
