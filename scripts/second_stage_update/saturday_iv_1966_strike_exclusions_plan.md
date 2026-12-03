# Saturday-only IV analysis from 1966 with requested season exclusions

## Scope

Estimate the first stage, reduced form, OLS comparison, and exactly identified 2SLS separately for MLB and NBA. The sample starts at January 1, 1966 by game date in both leagues, marking the requested 20-year fan-culture buildup from the NBA's 1946 inaugural season. This is a sample-design rationale, not a measured effect. Use the stored-date Saturday indicator as the sole excluded instrument for recorded attendance, measured in thousands.

## Exclusions applied to current games

- MLB: omit all games in seasons 1972, 1981, and 1995 (work stoppages), the full 2020 COVID season, and the full 2021 return/novelty season.
- NBA: omit all games in seasons 1998-99 and 2011-12 (work stoppages), the 2020-21 COVID season, and the 2021-22 possible reopening/novelty season.
- The NBA COVID date window begins March 13, 2020 and ends June 30, 2021 inclusive. In the processed source, 2020-21 has season_id 2020 and 2021-22 has season_id 2021. The user prompt repeated MLB for the 2021-22 novelty season; the analysis interprets this as NBA 2021-22, given the NBA season naming and context.
- This interpretation excludes the full MLB 2021 season and NBA 2021-22 season. It does not exclude MLB 2022.

## Data and sample construction

- Use the tracked raw and processed MLB/NBA files. Verify every selected processed row joins one-to-one to its raw source row by source row number and that canonical game IDs agree.
- Apply start-date and season/date exclusions to current-game observations. Build prior-game histories and rest days from the full cleaned schedule before selecting current observations. Stored prior-game links remain within the same team-season.
- Keep regular-season games with positive valid recorded attendance, a decisive home result, and nonmissing controls for both teams' rest, previous-game win, and signed previous-game margin.
- Omit NBA tie outcomes from the binary home-win estimation sample. MLB no-doubleheader sensitivity excludes identified doubleheaders.

## Model

For each league, regress the current home-win indicator on attendance (thousands), instrumenting attendance with Saturday. Include home-team-by-season and away-team-by-season fixed effects, year-month fixed effects, each team's rest days, previous-game win, and previous-game signed margin. The main model omits recorded start hour; one sensitivity adds it because the raw data do not distinguish scheduled from realized times. Also report pooled-month fixed effects and (MLB only) the no-doubleheader sample.

Report classical partial F and two-way current-home-team/date clustered Wald F for the first stage. Use the established 2SLS estimator and two-way clustered CGM standard errors with CR1 and absorbed-fixed-effect rank corrections; use t reference degrees of freedom equal to the smaller cluster count minus one. Retain the trusted linearmodels covariance cross-check and Anderson-Rubin confidence set.

Calendar-year-by-week fixed effects are omitted because the current dense residualization over thousands of week indicators is impractical for this expanded sample. This is recorded as a computation limit, not a result-based exclusion.

## Figures and outputs

Write all output to results/saturday_iv_1966_strike_covid_excluded/, preserving previous folders. Save model results, sample counts, main-sample summary statistics, row-level sample manifests, exclusion audit, candidate inventory snapshot, Anderson-Rubin output, trusted-library checks, and provenance. Export three publication figures in vector PDF and SVG plus high-resolution PNG previews: adjusted first-stage attendance shifts, 2SLS estimates with clustered 95% intervals, and mean recorded attendance by weekday. Include an Overleaf-ready TeX snippet file.
