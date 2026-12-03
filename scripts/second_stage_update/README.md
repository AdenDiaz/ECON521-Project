# Estimator and inference notes

The weekend analysis in this folder was added for the 2026-11-19 progress update. The source repository at main commit 51c94a98731180e5be3415892c6846a0590f0250 contained first stages only. Those estimates were exploratory, not previously established causal results. On 2026-11-30, a user-authorized paired weekend/Saturday-only extension was added; see compare_weekend_saturday_iv.py and the dated saturday_iv_plan.md. Its new outputs are isolated under results/weekend_saturday_iv/ and do not overwrite the original results/second_stage_update/ files.

## Reproduce

From the repository root, in an isolated Python >=3.10 environment:

```text
python -m pip install -r scripts/second_stage_update/requirements.lock.txt
python scripts/second_stage_update/weekend_iv.py
```

To reproduce only the saved trusted-library main-model checks, without changing saved estimation outputs:

```text
python scripts/second_stage_update/validate_main.py
```

This writes only the MLB/NBA `*_trusted_library_check.json` files. It independently reconstructs the main 2SLS coefficient and structural-residual covariance, compares every element with `linearmodels` after the absorbed-FE degrees-of-freedom correction, verifies the saved main point estimates and standard errors, and checks that estimation-output hashes remain unchanged.

For the separately reported MLB franchise-code inference sensitivity:

```text
python scripts/second_stage_update/franchise_cluster_sensitivity.py
```

This reads existing raw and processed files, validates their joins, and writes only results/second_stage_update/. No historical search or weather download runs. The saved data_audit.json records filtering and provenance.json hashes all raw/processed CSVs. Sample manifests identify the exact games for each model. model_results.csv holds all coefficients, standard errors, confidence intervals, diagnostics, counts, and model ranks. anderson_rubin.json holds confidence sets and their underlying quadratic coefficients.

## Chosen models

Read analysis_plan.md for the decision record. The final main specification excludes recorded start hour because its pregame timing is unverified. The recorded_hour sensitivity adds this imperfect proxy; its purpose is to compare with the earlier strongest first-stage specification, not to choose by significance.

For each league separately, let Y be the binary current home win, D recorded attendance in thousands, Z Saturday/Sunday on the stored game date, and X the identical exogenous controls in all equations. Estimate:

```text
OLS: Y = beta_OLS D + X gamma + home_team*season FE + away_team*season FE + error
FS:  D = pi Z       + X eta   + home_team*season FE + away_team*season FE + v
RF:  Y = rho Z      + X theta + home_team*season FE + away_team*season FE + e
IV:  Y = beta_IV D  + X gamma + home_team*season FE + away_team*season FE + u; instrument D by Z
```

The main X includes year-month FE, both teams' rest days, prior-game result and signed score margin. Prior quantities use the immediately previous game in the same season. MLB prior ties use result=.5; NBA anomalous tied-score games are unusable as current outcomes or direct prior-result/margin controls. Current tied scores are excluded in both leagues. No current-game performance control enters any equation. Start hour is excluded from main because it may be realized timing. Exact date FE and full weekday controls are deliberately excluded as they absorb Z; this prevents controlling all daily/common weekday scheduling factors.

Predetermined sensitivities replace year-month with pooled month FE or calendar-year-week FE, add recorded start hour, or (MLB only) omit identified doubleheaders. Calendar-week FE still leave within-week weekend variation. A Sunday-specific or Friday-inclusive instrument is not substituted after outcome inspection.

## Inference

All four equations use the same sample for a given specification. Absorb home-team-by-season and away-team-by-season effects by alternating projections, then remove exactly dependent exogenous columns by pivoted QR. The exact rank of the two FE sets is their total category count minus the number of connected components in the bipartite category graph. The full model parameter count adds the rank of residualized X and one treatment/instrument coefficient.

OLS/FS/RF use regression-residual clustered scores. IV uses the 2SLS projection of the complete regressor matrix onto instruments and exogenous controls, and the STRUCTURAL residual Y-X*gamma-D*beta. Its sandwich therefore is not the invalid fitted-attendance OLS variance. A linearmodels IV2SLS comparison verifies all main-model coefficients and covariance elements after matching the absorbed-FE degrees-of-freedom correction.

For each dimension g (home team; date; home-team/date intersection), the score meat has CR1 multiplier G_g/(G_g-1) * (N-1)/(N-K_full). Two-way covariance is home-team meat + date meat - intersection meat, sandwiched by the OLS or IV bread. This accounts for absorbed fixed effects in the finite sample correction. Confidence intervals use t with min(home-team clusters,date clusters)-1 degrees of freedom. Home-team IDs include historical franchise codes/relocations, so the number of clusters can exceed 30; identities are not silently collapsed. There are relatively few home-team clusters. This reference distribution is an approximation; it does not solve few-cluster inference or arbitrary away-team dependence. No wild bootstrap was performed.

The classical partial F uses the homoskedastic residual variance with N-K_full degrees of freedom; it is separately labeled from the squared two-way clustered coefficient t statistic (clustered Wald F, one excluded instrument). Partial R-squared residualizes D and Z on the exogenous controls and FEs. None of these proves instrument validity, and the conventional F>10 heuristic does not directly validate clustered-IV inference.

The 95% Anderson-Rubin set inverts the clustered single-instrument test of the weekend coefficient in Y-b*D on X and Z. Since its coefficient is rho-b*pi, use the joint cluster covariance of RF/FS slopes to solve (rho-b*pi)^2 <= tcrit^2 Var(rho-b*pi). This is weak-instrument robust conditional on instrument validity and the cluster approximation; exclusion violations remain unaddressed.

## Interpretation and limits

A coefficient of .01 means 1 percentage point higher home-win probability per 1,000 attendees. OLS remains an adjusted association; the IV slope is preliminary and conditional on exclusion, independence, relevance, and a defensible continuous-treatment response interpretation. It is not an effect on a season-level aggregate win percentage. The design uses recorded attendance; whether this measures paid admissions or persons actually present is not verified. No capacity correction or fan-composition measure is available.

Weekend games can directly alter rest, travel, clock time, broadcast assignment, opponent selection and player usage. Rest/prior-form controls and finer calendar FE cannot establish exclusion. A positive average attendance response does not prove monotonicity. The instrument search involved multiple candidates and closeness thresholds, making relevance findings exploratory. No inference here corrects for instrument-search selection.

NFL has valid recorded attendance and 4,798 decisive outcomes, but 4,275/4,808 games fall on weekends (mostly Sunday). The retained role is calibration. This is a design/support limitation requiring new league-specific work, not a claim that NFL outcomes are absent.

## December 1 COVID-excluded extension

The paired weekend/Saturday-only models now also use the available MLB and NBA regular-season data dated 2001 onward. They retain pre-COVID games and post-reopening games while excluding the specified limited-attendance periods. This is a separate extension; it does not overwrite results/second_stage_update/ or results/weekend_saturday_iv/.

- MLB omits all of 2020 and dates through July 30, 2021; it retains July 31, 2021 onward.
- NBA omits full 2019-20 and 2020-21 seasons and retains 2021-22 onward.
- Model construction uses the complete cleaned game history for prior-game controls, but only games outside the excluded current-game periods enter estimation.
- The report includes source-file counts, each estimation-sample N, summary statistics, model results, weak-IV-robust Anderson-Rubin sets, sample manifests, figures, and input hashes.

Reproduce from the repository root with:

```text
python scripts/second_stage_update/covid_excluded_iv.py
```

Outputs are isolated under results/weekend_saturday_iv_covid_excluded/.


## December 2 1966-start strike/COVID/novelty extension

`saturday_iv_1966_strike_exclusions.py` estimates MLB/NBA Saturday-only first stages, reduced forms, OLS comparisons, and 2SLS from calendar dates in 1966 onward. The run applies the user's MLB and NBA work-stoppage and COVID exclusions, plus MLB 2021 and NBA 2021-22 novelty exclusions. The prompt said MLB twice for the 2021-22 season; the run interprets that as NBA 2021-22, as described in its report. See `saturday_iv_1966_strike_exclusions_plan.md` for the complete rule set.

The 2SLS uses home-team-by-season and away-team-by-season effects, year-month effects, rest and lagged form controls, and two-way home-team/date clustered inference. It reports classical partial F alongside clustered Wald F. Calendar-year-by-week effects were omitted because dense residualization of thousands of weekly indicators is impractical for the expanded sample. Results and paper-ready PDF/SVG/PNG figures are isolated in `results/saturday_iv_1966_strike_covid_excluded/`.

Reproduce from the repository root with:

```text
python scripts/second_stage_update/saturday_iv_1966_strike_exclusions.py
```


## December 3 2013-2018 season-window analysis

`saturday_iv_2013_2018.py` estimates Saturday-only first stages, reduced forms, OLS comparisons, and 2SLS for MLB 2013-2018 and NBA 2013-14 through 2018-19. NBA season IDs 2013-2018 denote seasons beginning in those years. No other current-game date or season exclusions are applied.

The model retains home-team-by-season and away-team-by-season effects, year-month effects, and the established rest/prior-form controls. Sensitivities include pooled month, calendar-year/week, recorded hour, and (MLB only) dropping identified doubleheaders. Both classical partial F and two-way home-team/date clustered Wald F are reported. Paper-ready vector figures and all run artifacts are isolated under `results/saturday_iv_2013_2018/`.

Reproduce from the repository root with:

```text
python scripts/second_stage_update/saturday_iv_2013_2018.py
```
