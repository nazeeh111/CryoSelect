# Sealed evaluation at 77 K

**Status — prepared and tested by retrospective replay. Prospective devices scored: 0.** No lab has been contacted. A custodian and a planner must run on separate machines or accounts. Keep all private data and transcripts outside the public checkout. The tools exchange JSON files and do not drive instruments.

## Before collecting anything

1. The custodian freezes a sampling frame of previously unseen SKY130 1.8 V LVT MOSFETs. Select one device per independent die from a fixed mixture of polarities and dimensions. Exclude every public study specimen. Plan 100 independent draws, no interim success looks, no replacement after seeing currents. Record lot, wafer, die, package, anonymous ID, geometry, temperature, wiring, sweep direction, instrument ranges, compliance and settling protocol in the lab ledger. If only clustered samples exist, report die/wafer clusters and descriptive results only.
2. The lab must independently approve the 0–1.85 V magnitude envelope, temperature tolerance, current limit, sweep rate, order constraints, self-heating checks and return-to-baseline procedure for the actual structures. The archival voltage range is not a safe operating rating. Do not run this protocol on hardware without that review. Characterize instrument repeatability and systematic uncertainty on separate calibration standards before unblinding. Freeze or reject the proposed error budget. A changed range, calibration, temperature or decision needs its own version and cohort.
3. Freeze a separate post hoc comparator using 370 mV magnitude first for nMOS and 1480 mV first for pMOS, followed by remaining menu values in ascending order. Also fix the direct order to 370, 1480, 740, 10, 1110 and 1850 mV, with a two-sweep comparison. Evaluate the one-sweep cap separately. Freeze the source commit, Python version, checksum of `data/uta_inputs.json`, exact initial job, study plan, eligibility, loss, threshold, and all competing orders. The example uses the six-sweep maximum, 100 µA normalized demand, 0.25 µA + 5% simultaneous bands, and refusal cost 0.05. The historical ordering catalogue excludes the same polarity/geometry. The planner receives anonymous ID, geometry, polarity, temperature and the menu only. The custodian holds the identity key, measured values and all final curves. Reconcile the initial job against the freeze for every trial.
4. Primary estimands are wrong among decided, refusal among enrolled, overall charged loss, sweeps per enrolled device and coverage of the scalar capacity. Report invalid trials separately and as failures of operational completion. A missing reference prevents a success claim. Secondary outcomes are loaded model convergence, actual seconds and full-curve prediction error. Archive prospective results separately. No optional stopping or re-tuning on the blind cohort.

## Request and response

From the checkout, use `python3` version 3.11 or later. Example public job for an anonymous nMOS with width 1.6 µm and length 0.15 µm:

```sh
mkdir -p private
python3 -m cryoselect.blind start lotA001 n 1.6 0.15 > private/job0.json
python3 -m cryoselect.blind next private/job0.json > private/request1.json
```

The request contains either a stop or one signed fixed drain voltage, source and body at zero, and one 186-reading gate sweep at 10 mV increments in the indicated direction. The custodian checks the request against the frozen planner and their append-only ledger. Refuse forks, reused state identifiers, duplicate sweeps, over-budget requests and anything after stop. Each permitted request costs one sweep even though only three readings are returned. A repeat or interrupted sweep is logged as additional physical cost and a protocol deviation. Do not substitute an interpolated point.

The lab returns **exactly** these four fields, with a copy of the request digest and signed drain mV. Return drain currents in µA, in the order of `report_vg_mv`. For pMOS, report the actual negative current signs. Time each complete sweep using the lab clock from first command through the last settled reading, excluding initial cooldown. If timing is unavailable return JSON null. A synthetic example, with the digest abbreviated for display, is

```json
{"state":"<request state>","vd_mv":370,"id_ua":[60.0,95.0,116.0],"elapsed_s":null}
```

```sh
python3 -m cryoselect.blind record private/job0.json < private/reply1.json > private/job1.json
python3 -m cryoselect.blind next private/job1.json > private/request2.json
```

Continue with new, uniquely numbered files until `kind` is `stop`. Preserve the exact final job and stop as `private/final.json` and `private/stop.json` in the custodian ledger before any scoring. The state digest links each reply to the entire prior transcript. It does not authenticate a sender or protect against a party rewriting the entire history. The separately administered, timestamped ledger and access controls are essential.

Any range flag, saturation, malformed record, out-of-tolerance temperature or inability to reset bias stops the trial as invalid. Keep every attempted trial in the accounting. Classify a valid empty model class as mismatch and abstain. A straddling interval at budget exhaustion is an ambiguity and a refusal.

## Custodian-only score

After all calls are locked, independently acquire the final output sweeps. At each of the three signed gates 1.11, 1.48 and 1.85 V in magnitude, sweep the drain from zero to 1.85 V in signed 10 mV steps. Preserve original signed volts and amperes in the four-column `Vd_src,Vg_src,Id,Ig` format. The gate current field is ignored. Use names such as `idvd_Vg1p11.csv` or `idvd_Vg-1p11.csv`. Use a distinct sealed folder per anonymous ID. Check file-to-ID binding in the ledger. Archive raw values, repeats, timing, calibration and deviations in the lab only.

```sh
python3 -m cryoselect.blind score private/final.json private/stop.json private/sealed/lotA001
```

The scorer verifies stop before opening a curve. It reads the separate drain sweeps at 1.48, 0.74 and 0.37 V respectively, computes the limiting normalized current and emits a score, without returning curves. The custodian retains individual scores until cohort close. The exact archived reference comparison is primary. Flag references near threshold and give a second analysis including calibration uncertainty. Never certify absolute device truth from a noisy label.

Finish any missing transfer columns on the lab side, for blinded offline replays of every baseline. Neither unrequested columns nor final curves go to the planner. Log costs of these validation sweeps separately. Order effects or drift require an independent randomized acquisition study before comparing prospective wall time across methods.

For a reliability claim, require complete reference ascertainment, at least 80 decisions among 100 eligible trials, no protocol violations and zero wrong choices among decisions. Under independent, identically distributed draws and a frozen policy, conditional on the number of decisions \(n\), zero errors give the exact one-sided 95% binomial upper limit \(1-0.05^{1/n}\), at most 3.68% for \(n\ge80\). This is a proposed criterion. Report the raw numerator, denominator, refusal and failures even if the criterion is missed. Do not apply it to retrospective folders or repeated sweeps on a die.

## Rehearsal

`python3 -m cryoselect.dryrun PATH_TO_UTA --out .work/rehearsal` uses only archived files, tests every message transition, and scores after the stop. The public `results/blind/` contains three example conversations and the 22 retrospective scores. Their timestamps are unavailable. This test exercises software, not the independent custodian, temperature control, lab clocks or prospective performance.
