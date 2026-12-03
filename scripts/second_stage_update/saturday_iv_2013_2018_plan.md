# Saturday-only IV analysis for MLB 2013-2018 and NBA 2013-14 to 2018-19

## Scope and season selection

Estimate separate MLB and NBA Saturday-only first stages, reduced forms, adjusted OLS comparisons, and exactly identified 2SLS models. The included MLB season IDs are 2013 through 2018 inclusive. The included NBA season IDs are also 2013 through 2018, which the cleaning pipeline defines as NBA 2013-14 through 2018-19. Current game observations outside these six season IDs do not enter any estimation sample. No additional COVID, strike, date, or season exclusions are applied within this requested window.

The raw-file audit uses MLB's supplied season field and reconstructs NBA season IDs using the July 1 season boundary already used by the data-cleaning pipeline. Counts report complete raw-file rows, raw rows in the six seasons, cleaned rows in the six seasons, and regular-season estimation observations.

## Sample construction and controls

- Validate selected processed rows against raw files using source-row number and canonical game ID.
- Build within-team, within-season previous-game histories and rest days from the full cleaned schedule; then select current games by the six season IDs.
- Keep regular-season games with positive valid recorded attendance, decisive home outcomes, and complete controls for both teams' rest, previous-game result, and previous-game signed margin. Drop NBA ties from the binary outcome sample.
- Use MLB doubleheader identification in the main sample and include a no-doubleheader sensitivity.

## Model and inference

For each league, define current home win as the outcome, recorded attendance (in thousands) as the endogenous treatment, and the stored-date Saturday indicator as the sole excluded instrument. Include home-team-by-season and away-team-by-season fixed effects, year-month fixed effects, rest days for both teams, prior-game wins, and signed prior-game margins. Estimate OLS, first stage, reduced form, and 2SLS on the same rows within each specification.

The sensitivity set replaces year-month effects with pooled-month effects or calendar-year-by-ISO-week effects, adds recorded start hour, and (MLB only) drops identified doubleheaders. This six-season window is small enough to estimate calendar-week effects with the existing dense residualization.

Report classical partial F and two-way current-home-team/date clustered Wald F together. Use the existing two-way CGM covariance with CR1 and absorbed-fixed-effect rank corrections; t reference degrees of freedom are the smaller cluster count minus one. Retain trusted linearmodels 2SLS/covariance comparisons and Anderson-Rubin confidence sets.

## Deliverables

Write to `results/saturday_iv_2013_2018/`, preserving every earlier run. Include model results, per-specification sample counts and manifests, raw/processed season counts, main-sample summary statistics, figures, candidate catalog, exclusion/selection audit, trusted-library checks, Anderson-Rubin results, and input provenance. Export adjusted first-stage attendance shifts, main 2SLS estimates, and weekday attendance figures as vector PDF and SVG plus high-resolution PNG previews and Overleaf-ready TeX blocks.
