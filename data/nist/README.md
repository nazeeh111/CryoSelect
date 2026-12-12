# NIST SKY130 inventory

[Akturk et al., CMOS Sky130 Primitives measured at cryogenic temperatures, NIST, 2023](https://doi.org/10.18434/mds2-2997). This analysis uses the public distribution with the SHA-256 digests in [inventory.json](inventory.json). The file map, role labels, bias index, compact observations and summaries were derived in December 2026. They are not a new NIST release or an endorsement. [Terms and attribution](https://www.nist.gov/open/license). The original archives remain with the provider. The web catalogue's **Download all** also works as a source for the three files, after unzipping its outer container.

## Auditable inputs

- [files.csv](files.csv) indexes all 1,110 regular archive members, including 298 other records. No raw spreadsheet, archive, lab notes, slide deck, circuit waveform or article is redistributed.
- [devices.csv](devices.csv) maps every DC I–V member to a tile, site, family, geometry, temperature designation, curve type and eligibility. [families.csv](families.csv) lists every compatible family and W×L set in micrometres.
- [bias.csv](bias.csv) gives the signed fixed voltages, body conditions, endpoints, steps and counts per family and axis. Inspect [sweeps.csv](sweeps.csv) for exact combinations, with a block number within each input. The 812 DC files have 406 paired device keys, 9,346 blocks and 1,400,298 rows. The parser reads the ID column by header. Its position changes across files.
- [layout.csv](layout.csv) covers 288 positions of interest in the MPW-5 FETModules worksheet. The column label plus the printed section offset establishes the module. The common B and G terminals and adjacent S and D pins establish the ordinal. Join the filename's module and ordinal, check the family against the directory, and read width and length from column B of the indexed row. The reader accepts the doubled slash in several W/L strings and never infers a dimension from current. Site 17_6 has a disconnected gate and no measurement pair. The archive flags 23_4 and the replay excludes it. No multiplicity is imputed where unavailable.
- The 4 K tag describes the documented chuck environment. Ring-oscillator data, including other temperatures, and passive, diode and capacitance data cannot serve as transistor DC curves. MPW-5's five RT reference pairs remain separate. No unlabeled temperature is converted to 300 K.

| Tile | Date | FET pairs | Evaluation |
|---|---|---:|---|
| ETest | March 2022 | 114 | 25 at 4 K across the five 1.8 V families |
| MPW-5 | November 2023 | 287 | 246 at 4 K across four 1.8 V families after excluding 23_4 |
| MPW-5 reference folder | RT label | 5 | 4 corresponding 1.8 V references, descriptive only |

The commercial and custom dies differ in layout, date and test grid. Treat all positions on a die as related observations. No independent population sample size is inferred. The 3.3 V native and higher-voltage families remain in the inventory, including those whose voltage grid happens to match.

## 4 K rail qualification

Use zero source/body bias only. In voltage magnitudes, qualify a 1.8 V rail with a 16 kΩ load at gates 1.20, 1.50 and 1.80 V. The largest allowed output voltages are 1.40, 0.60 and 0.20 V. Each load draws 25, 75 or 100 µA at that boundary. Transfer acquisition consists of 181 readings from zero to 1.8 V in 10 mV steps at either 100 or 1,800 mV drain bias. The planner consumes only the three relevant gate knots for each bounded test and charges every reading. The extraction baseline consumes the low-drain curve. The sealed output sweeps are independent files on the same device, with 25 mV steps for ETest or 20 mV steps for MPW-5. All three compliance points are sampled exactly. There is no interpolation of the reference label.

At every mode the 100 mV column supplies a lower bound and the 1,800 mV column an upper bound. This makes the discrimination problem particularly transparent. A feasible single-device certificate must come from the low column, a fallback certificate from the high column. Both can be insufficient when the threshold is between them. A continuous line between the two columns is only a simulation choice. The feedback from these two possible actions can change whether to stop. After the first action there is no remaining ordering decision. On an initial interval-width tie the uncertainty baseline takes the lower bias, so its equality with low-first is expected.

The error allowance is a scenario shared with the 77 K replay. It is not a specification of the Agilent 4156B. The studies do not share training data or thresholds derived from a fitted model. RT-internal comparisons have one record per family and hence no donors. The additional [temperature holdout](../../results/nist/temperature_holdout.json) learns an order only from the 4 K MPW-5 family, omitting the matching W/L. No RT current is available for training. The stand-alone RT decision run takes eight sweeps and the cold-trained order takes six. Both yield two reference-matching fallbacks and two refusals.

The [complete-trace audit](../../results/fulltrace/summary.csv) repeats the order check on all gate readings. The [follow-up comparison](../../results/sensitivity/extra_probe.csv) projects already scored output samples onto prospective transfer coordinates. These projections are never treated as observed transfer responses. The [paired endpoint models](../../cards/README.md) reproduce the full-sweep ambiguity on one nMOS site.

## Reproduction

```sh
python3 -m cryoselect fetch nist raw/nist
python3 -m cryoselect.tiles --raw raw/nist --spice --out .work/tiles
```

Without raw files, `python3 -m cryoselect.tiles` replays the committed summaries. With `--raw` the tool first checks all source hashes, regenerates the inventory and summaries, compares them to the distributed copies, then includes curve errors. For rebuilding the distributed copies from an authorized input directory use `--build --data .work/rebuilt-nist`. Never point a planner at sealed lab files.
