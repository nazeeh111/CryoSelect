# Input provenance and separation

## NIST first

[Akturk et al., DOI 10.18434/mds2-2997](https://doi.org/10.18434/mds2-2997) is the starting record. [Public catalogue](https://data.nist.gov/pdr/lps/ark%3A/88434/mds2-2997) and [distribution README](https://data.nist.gov/od/ds/mds2-2997/2997_README_v4.txt). The top-level README describes two dies and different collection dates. The ETest measurements are from March 2022 and MPW-5 from November 2023. It describes a 4 K chuck and an Agilent 4156B, with exceptions for reference and other temperatures. Do not turn a nominal chuck condition into a per-device thermometer reading. File checksums, rather than conflicting version strings, pin the three downloads in [sources.py](../cryoselect/sources.py).

```sh
python3 -m cryoselect fetch nist raw/nist
python3 -m cryoselect inventory nist raw/nist --out .work/nist
```

If direct download is unavailable, use **Download all** on the catalogue and run `python3 -m cryoselect fetch nist raw/nist --archive PATH_TO_OUTER_ZIP`. This imports only the three expected, hash-verified members. The verified archive reader processes in place. It separates DC from nontransistor files, matches names to device keys, checks the actual IC-CAP header and data columns, and records fixed and swept biases, signed direction, body and source, points and a digest for each source. Do not impute dimensions from MPW-5 position numbers. Preserve nominal reference files separately. See [NIST status](nist/README.md) for verification limits.

## 77 K study

[F. Beall et al., JINST 21 (2026) P11014](https://doi.org/10.1088/1748-0221/21/11/P11014) and [the authors' measurement repository](https://github.com/UTA-Advanced-Detector-Technologies/Skywater-130nm-77K-Cryogenic-Models/tree/851edf82a17546a305cb54ca60dbb813879fad27/cryo_data). Each entry in [uta_blobs.txt](uta_blobs.txt) is a Git blob ID under the pinned commit. Fetching verifies the content, including line endings, before writing a new input. No raw CSV files, third-party PDK, BSIM4 model files or private transcripts are included here.

```sh
python3 -m cryoselect fetch uta raw/uta
python3 -m cryoselect inventory uta raw/uta --out .work/rebuilt
python3 -m cryoselect benchmark --raw raw/uta --spice --sensitivity
python3 -m cryoselect.diagnostics raw/uta --spice
python3 -m cryoselect.dryrun raw/uta
```

An existing checkout at the specified Git revision works in place of `raw/uta`. A ZIP of that exact commit is accepted by the fetch command with `--archive PATH_TO_ZIP`. The loader checks all 242 CSV blobs and every signed axis and finite reading. Each of the 22 folders has six transfer sweeps at fixed drain magnitude 10, 370, 740, 1110, 1480 and 1850 mV and five output sweeps at gate magnitude 370, 740, 1110, 1480 and 1850 mV. Each has 186 rows from 0 through 1850 mV by 10 mV, for 45,012 measured rows. Source and body are grounded. The nMOS sign is positive and pMOS negative. The current is multiplied by that sign, preserving small offsets of either sign. Gate current is ignored. The files contain no usable acquisition times.

Use [uta_sweeps.csv](uta_sweeps.csv) to map folder, dimensions, sweep axis, role and blob to a record. The eight nMOS and fourteen pMOS folders are records, not verified independent dies. There are 21 polarity/geometry groups. Both `pmos_FET_len_0.35_wid_1.6` and `pmos_FET_len_0.35_wid_1p6` normalize to W/L = 1.6/0.35 µm. Keep the distinct currents, hold the folders out together and do not guess why they differ. U01 and U08 have an identical 370 mV gate output blob. That file does not enter the design score or training. The pinned tree exposes the cryogenic CSV directories only. No 300 K transfer or cross-temperature test is inferred from the article.

[uta_inputs.json](uta_inputs.json) contains derived, 0.1 µA quantized three-current summaries per gate sweep and two extracted low-field parameters. [uta_scores.json](uta_scores.json) holds only limiting reference values and mode indices from the separate output family. The planner never needs the score file. The raw-data benchmark additionally scores curve prediction across all 186 output samples at each of the three design gates. Those curve errors do not train the planner. Hardware durations are unknown. The 186× multiplier counts acquired readings including discarded points.

The design and numerical margins were chosen with knowledge of this archive. Group holdout prevents train/test mixing during replay, but cannot remove retrospective design selection. The same geometry across studies is not evidence of common device type, die, temperature, body bias or sweep menu. No cross-study pooling is performed.

## Complete comparison

Use `python3 scripts/reproduce.py --nist raw/nist --uta raw/uta --all-spice` to rebuild the full comparison and simulate every comparison deck. A unique directory under `.work/` receives the outputs. The command compares the rederived acquisition summaries, references, geometry partitions, trajectories, scalar and curve scores, counterexamples, lower bounds, post-scoring probes, and lab replays to the published results. `python3 scripts/reproduce.py --spice` only simulates the ten counterexample cards and checks the remaining offline evidence. Removing both simulator flags permits analysis without ngspice.

## Distribution

This repository contains original analysis, model examples, indices and derived statistics prepared in December 2026. Use upstream terms when reusing source material. The NIST catalogue points to [NIST data-use terms](https://www.nist.gov/open/license). Acknowledge the named authors and NIST, retain provenance, and identify changes. The study data and all analyses are supplied as-is, without endorsement. The article's publication licence is not assumed to relicense an entire GitHub repository.
