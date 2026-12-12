# Sealed evaluation at 4 K and 77 K

**The primary procedure was rehearsed on archived devices. No prospective devices have been scored.** No lab has been contacted. A custodian and a planner must run on separate machines or accounts. Keep all private data and transcripts outside the public checkout. The tools exchange JSON files and do not drive instruments.

## Before collecting anything

1. The custodian freezes a sampling frame of previously unseen SKY130 1.8 V MOSFETs from the declared family and temperature cohort. For each cohort, select one device per independent die from a fixed mixture of polarities and dimensions. Exclude every public study specimen. Plan 100 independent draws, no interim success looks, no replacement after seeing currents. Record lot, wafer, die, package, anonymous ID, geometry, temperature, wiring, sweep direction, instrument ranges, compliance and settling protocol in the lab ledger. If only clustered samples exist, report die/wafer clusters and descriptive results only.
2. The lab must independently approve the 0–1.85 V magnitude envelope, temperature tolerance, current limit, sweep rate, order constraints, self-heating checks and return-to-baseline procedure for the actual structures. The archival voltage range is not a safe operating rating. Do not run this protocol on hardware without that review. Characterize instrument repeatability and systematic uncertainty on separate calibration standards before unblinding. Freeze or reject the proposed error budget. A changed range, calibration, temperature or decision needs its own version and cohort.
3. For the 77 K arm, freeze a separate comparator chosen after archive analysis using 370 mV magnitude first for nMOS and 1480 mV first for pMOS, followed by remaining menu values in ascending order. Also fix the direct order to 370, 1480, 740, 10, 1110 and 1850 mV, with a two-sweep comparison. Evaluate the one-sweep cap separately. Freeze the source commit, Python version, checksum of the relevant `data/uta_inputs.json`, `data/nist/etest_inputs.json` or `data/nist/mpw_inputs.json`, exact initial job, study plan, eligibility, loss, threshold, and all competing orders. The example uses the six-sweep maximum, 100 µA normalized demand, 0.25 µA + 5% simultaneous bands, and refusal cost 0.05. The historical ordering catalogue excludes the same polarity/geometry. The planner receives anonymous ID, geometry, polarity, temperature and the menu only. The custodian holds the identity key, measured values and all final curves. Reconcile the initial job against the freeze for every trial.
4. Primary estimands are wrong among decided, refusal among enrolled, overall charged loss, sweeps per enrolled device and coverage of the scalar capacity. Report invalid trials separately and as failures of operational completion. A missing reference prevents a success claim. Secondary outcomes are loaded model convergence, actual seconds and full-curve prediction error. Archive prospective results separately. No optional stopping or re-tuning on the blind cohort.
5. In every cohort report the above outcomes separately for nMOS and pMOS. Also report how many reference-qualifying devices are selected and how many are refused. At 4 K compare a fixed 100 mV start for nMOS and 1800 mV start for pMOS, then the other endpoint if needed. This choice matched every learned first action at 4 K in the archive. All 11 reference-qualifying 4 K pMOS were refused. Freeze any additional probes before taking the first measurement.

## Which decision rule is being tested?

Use one frozen ordering policy per prospective arm. For the main screened planner, include `--order screened` in the initial command and keep the full menu budget. It filters requests that cannot contribute a certificate. The original `--order decision` uses the same historical training data and exhausts the menu on an unresolved record. The additional retrospective comparator `--order polarity` tries 370 then 1480 mV for nMOS, reversed for pMOS, followed by the nearest remaining informative bias at 77 K. At 4 K it uses the polarity rule above. Both screened orders can stop early with `proved_full_menu_refusal`. That result assumes any unrequested observations are consistent with the bands and order model. If `--budget` truncates a search without a proof, record the budget refusal separately. It cannot demonstrate that all remaining sweeps would be futile.

The primary analysis counts all stopped ambiguities and detected mismatches as refusals. An unresolved interval never licenses a choice under this rule. Check the complete transfer set on the custodian side after locking all results to discover hidden conflicts and verify the stronger refusal claims. A hidden consistency violation must be reported. No full-menu proof applies on that specimen. To assess another ordering on the same device use the custodian's separate post-lock acquisition, with its additional cost recorded.

## Request and response

Run Python 3.11 or later from the checkout. Set `LAB` to a fresh restricted directory outside all repositories on the appropriate machine. The example below creates a sibling directory. Use separate storage for each subject and never put sealed curves or the identity key on the planner's machine. The example job is for an anonymous 77 K nMOS with width 1.6 µm and length 0.15 µm.

```sh
umask 077
LAB="../cryoselect-lab-lotA001"
mkdir "$LAB"
python3 -m cryoselect.blind start lotA001 n 1.6 0.15 --order screened > "$LAB/job0.json"
python3 -m cryoselect.blind next "$LAB/job0.json" > "$LAB/request1.json"
```

For the 77 K track the request contains either a stop or one signed fixed drain voltage, source and body at zero, and one 186-reading gate sweep at 10 mV increments in the indicated direction. The custodian checks the request against the frozen planner and their append-only ledger. Refuse forks, reused state identifiers, duplicate sweeps, over-budget requests and anything after stop. Each permitted request costs one sweep even though only three readings are returned. A repeat or interrupted sweep is logged as additional physical cost and a protocol deviation. Do not substitute an interpolated point.

The lab returns **exactly** these four fields, with a copy of the request digest and signed drain mV. Return drain currents in µA, in the order of `report_vg_mv`. For pMOS, report the actual negative current signs. Time each complete sweep using the lab clock from first command through the last settled reading, excluding initial cooldown. If timing is unavailable return JSON null. A synthetic example, with the digest abbreviated for display, is

```json
{"state":"<request state>","vd_mv":370,"id_ua":[60.0,95.0,116.0],"elapsed_s":null}
```

```sh
python3 -m cryoselect.blind record "$LAB/job0.json" < "$LAB/reply1.json" > "$LAB/job1.json"
python3 -m cryoselect.blind next "$LAB/job1.json" > "$LAB/request2.json"
```

Continue with new, uniquely numbered files until `kind` is `stop`. Preserve the exact final job and stop as `"$LAB/final.json"` and `"$LAB/stop.json"` in the custodian ledger before any scoring. The state digest links each reply to the entire prior transcript. It does not authenticate a sender or protect against a party rewriting the entire history. The separately administered, timestamped ledger and access controls are essential.

Any range flag, saturation, malformed record, out-of-tolerance temperature or inability to reset bias stops the trial as invalid. Keep every attempted trial in the accounting. Classify a valid empty model class as mismatch and abstain. A straddling interval at budget exhaustion is an ambiguity and a refusal.

## NIST-compatible 4 K arms

Make a separate pre-enrollment commitment for ETest-like and MPW-5-like structures. Do not use results from one as validation of the other. Freeze a 1.80 V rail, 16 kΩ loads and 25, 75, 100 µA requirements at the appropriate gates. Select the family explicitly. The two standard types and the two LVT types are supported in both cohorts. Only the ETest ordering table includes high-threshold pMOS. The lab retains the signed-off hardware limits. These example commands prepare messages only.

```sh
umask 077
LAB="../cryoselect-lab-cold01"
mkdir "$LAB"
python3 -m cryoselect.blind start cold01 n 0.42 0.15 --order screened --track etest --family nfet_01v8 --probe-200 > "$LAB/cold0.json"
python3 -m cryoselect.blind next "$LAB/cold0.json" > "$LAB/cold-request1.json"
```

The base menu has only 100 and 1800 mV drain magnitudes. Return signed drain currents at gate magnitudes 1200, 1500 and 1800 mV from the requested 181-point sweep, following the same reply format. The optional `--probe-200` precommits the extension. It requires a full endpoint budget. Only if the two original sweeps leave a nonempty straddling interval may the custodian record the primary refusal and then acquire a new 200 mV transfer. The separate `additional` request embeds the primary result and digest of its history. The custodian must preserve that request unchanged. A successful primary certificate, a mismatch, or an endpoint-only job cannot request the extension. The 77 K menu never uses this flag. Analyze the extension as a separate outcome with primary refusals as its denominator. A real transfer must be measured. Never use points from the final output sweeps to answer a request.

The optional 4 K pMOS arm uses both `--probe-200` and `--pmos-1400` at initialization. If the 200 mV test still leaves ambiguity, the next request has phase `pmos_followup` and signed bias −1400 mV. Preserve both embedded earlier results. Report this follow-up only among pMOS with an unresolved 200 mV test, with a cumulative count from enrollment as well. Reject any unplanned follow-up. Each phase logs cumulative seconds when available. Use consecutive differences to report its incremental time. The extra tests have only synthetic interface checks. Their motivation comes from [post-scoring projections](../results/sensitivity/extra_probe.csv), which cannot measure transfer yield.

Seal source/body-zero output sweeps from 0 to 1.8 V in magnitude in 25 mV increments for ETest or 20 mV increments for MPW-5. At gates 1.20, 1.50, 1.80 V the score uses drain limits 1.40, 0.60, 0.20 V. Files follow the same four-column CSV convention below, e.g. `idvd_Vg1p20.csv` for nMOS. For an IC-CAP archive provide a single `IDVD.mdm` in the sealed folder instead. The reader selects only zero source and body. Run the same score command with the correct initial, final, stop and sealed files for this ID. Top-level error, refusal, loss and coverage always compare the primary endpoint outcome against the sealed label. Nested `additional` and `pmos_followup` scores apply to the precommitted extensions, when acquired.

## Custodian-only score

After all calls are locked, independently acquire the final output sweeps. The following voltages apply to 77 K. At each of the three signed gates 1.11, 1.48 and 1.85 V in magnitude, sweep the drain from zero to 1.85 V in signed 10 mV steps. Preserve original signed volts and amperes in the four-column `Vd_src,Vg_src,Id,Ig` format. The gate current field is ignored. Use names such as `idvd_Vg1p11.csv` or `idvd_Vg-1p11.csv`. Use a distinct sealed folder per anonymous ID. Check file-to-ID binding in the ledger. Archive raw values, repeats, timing, calibration and deviations in the lab only.

```sh
python3 -m cryoselect.blind score "$LAB/final.json" "$LAB/stop.json" "$LAB/sealed/lotA001" --initial "$LAB/job0.json"
```

Set `LAB` on the custodian machine to the same subject's private folder. Use the custodian's original `job0.json`, the committed terminal files and the corresponding sealed output directory. The scorer checks the initial job and stop before opening a curve. It reads the separate drain sweeps at 1.48, 0.74 and 0.37 V respectively, computes the limiting normalized current and emits a score, without returning curves. The custodian retains individual scores until cohort close. The exact archived reference comparison is primary. Flag references near threshold and give a second analysis including calibration uncertainty. Never certify absolute device truth from a noisy label.

Finish any missing transfer columns on the lab side, for blinded offline replays of every baseline. Neither unrequested columns nor final curves go to the planner. Log costs of these validation sweeps separately. Order effects or drift require an independent randomized acquisition study before comparing prospective wall time across methods.

For a reliability claim, require complete reference ascertainment, at least 80 decisions among 100 eligible trials, no protocol violations and zero wrong choices among decisions. Under independent, identically distributed draws and a frozen policy, conditional on the number of decisions \(n\), zero errors give the exact one-sided 95% binomial upper limit \(1-0.05^{1/n}\), at most 3.68% for \(n\ge80\). This is a proposed criterion. Report the raw numerator, denominator, refusal and failures even if the criterion is missed. Do not apply it to retrospective folders or repeated sweeps on a die.

## Rehearsal

`python3 -m cryoselect.dryrun PATH_TO_UTA --out .work/rehearsal` uses only archived files, tests every message transition, and scores after the stop. The public `results/blind/` contains three example conversations per 77 K ordering, scores for the same 22 records under those orders and 271 separate 4 K scores. Add `--order screened` or `--order polarity` and choose a different output directory for the other 77 K orders. Their timestamps are unavailable. This test exercises the software. Independent custody, temperature control, lab clocks and prospective performance remain untested.

For NIST, `python3 -m cryoselect.rehearse PATH_TO_NIST --out .work/rehearsal` checks the two primary endpoint menus using the original file pairs. Neither extra transfer is present in this archive. Its three-current projections from the withheld output axis are excluded from the rehearsal.
