# How many cryogenic MOSFET sweeps certify a DC design decision?

[Read the paper](measurement-planning.pdf) · [Download the submission source](arxiv-source.tar.gz) · [Open the LaTeX](main.tex)

The self-contained archive has a single top-level TeX file and two vector PDF figures. The bibliography is embedded in the manuscript. There is no author or affiliation attribution, logo, private path, raw measurement file or network dependency in the source. Before submitting, supply the approved author list, affiliations and submission metadata. No preprint has been submitted.

## Build from the bundle

Run from the root of the checkout with Python 3.11+ and either pdfLaTeX or Tectonic. The release was compiled from an extracted archive using Tectonic with a local resource bundle. The manuscript uses the standard article class, geometry, amsmath, booktabs, graphicx and hyperref. No shell escape or BibTeX run is needed.

```sh
python3 scripts/build_paper.py --check
python3 scripts/build_paper.py --check --engine tectonic --render .work/paper-pages
```

The second command uses Poppler's `pdftoppm` to render the release PDF for visual review. A local Tectonic resource directory can be specified with `--bundle DIR`. For manual compilation, unpack the tarball into a clean folder and run `pdflatex -no-shell-escape -halt-on-error main.tex` three times. Different engines and fonts can change the PDF bytes. The release build used the extracted files and checked all 14 rendered pages.

For a revision, optionally regenerate the two figures with `python3 scripts/figures.py` using Matplotlib 3.11.2, then run `python3 scripts/build_paper.py --render .work/paper-pages`. The build bundles only `main.tex`, `ambiguity.pdf` and `crossings.pdf`, checks their exact bytes after unpacking, compiles in a new folder and rejects unresolved citations, missing characters and overfull boxes.

## Evidence for the paper

| Question | Reproducible evidence |
|---|---|
| Which records and biases are eligible? | [NIST inventory](../data/nist/README.md), [77 K source locks](../data/README.md) |
| Why is the decision sometimes impossible? | [Endpoint fits](../results/limits/limits.json), [77 K competing models](../cards/witness.json) |
| How many measurements establish the answer or an unavoidable refusal? | [Proof](../docs/full-verdict.md), [minimum subsets and alternatives](../results/identification/certificates.json), [independent integer verification](../scripts/verify_minimum.py) |
| What did the different policies cost? | [4 K and separate RT records](../results/nist/summary.csv), [77 K](../results/uta/summary.csv), [screened methods](../results/identification/summary.csv) |
| Which assumptions failed? | [Full gate sweeps](../results/fulltrace/summary.csv), [selection](../results/sensitivity/selection.csv), [NIST stress](../results/sensitivity/stress.csv), [77 K stress](../results/uta/stress.csv) |
| What still needs a laboratory? | [Custodian protocol](../blind/PROTOCOL.md) and [archival rehearsals](../results/blind/) |

## Reference checks

The measurements come from [Akturk et al. at NIST](https://doi.org/10.18434/mds2-2997), the [77 K journal article](https://doi.org/10.1088/1748-0221/21/11/P11014), its [full-text preprint](https://arxiv.org/abs/2604.21625) and the [authors' pinned CSV files](https://github.com/UTA-Advanced-Detector-Technologies/Skywater-130nm-77K-Cryogenic-Models/tree/851edf82a17546a305cb54ca60dbb813879fad27/cryo_data). The 100 nA floor belongs to the 77 K study. The wider simultaneous bands are explicit modeling choices.

The mathematical context includes [Chow on rejection](https://doi.org/10.1109/TIT.1970.1054406), [Kaufmann et al. on sample complexity](https://jmlr.org/papers/v17/kaufman16a.html), [Golovin et al.](https://proceedings.neurips.cc/paper_files/paper/2010/hash/1e6e0a04d20f50967c64dac2d639a577-Abstract.html) and [Javdani et al.](https://proceedings.mlr.press/v33/javdani14.html) on sequential decisions, [Dovgoshey on isotone extensions](https://arxiv.org/abs/1306.1209) and [Deshpande et al. on testing cost](https://arxiv.org/abs/1303.0726). The manuscript gives the derivations for this specific observation model.

The baseline follows the maximum-slope linear extrapolation approach in the [threshold extraction review](https://doi.org/10.1016/S0026-2714(02)00027-6). The [ngspice manual](https://ngspice.sourceforge.io/docs/ngspice-46-manual.pdf) documents behavioral sources. The live runs used ngspice 47.
