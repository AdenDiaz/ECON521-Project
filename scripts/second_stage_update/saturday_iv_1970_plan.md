# Saturday-only IV analysis from 1970

This prespecified extension reruns the MLB and NBA first-stage, reduced-form, and 2SLS analyses with the Saturday-only instrument on games dated 1970 onward. It writes to `results/saturday_iv_1970_covid_excluded/` and preserves all earlier outputs.

## Sample and exclusions

- Include current regular-season games dated January 1, 1970 onward in both leagues.
- Exclude current games dated March 10, 2020 through August 1, 2021, inclusive, in both leagues.
- Require positive valid recorded attendance, a decisive current home result, and complete controls for both teams' rest and immediately preceding same-season results and signed score margins.
- Construct previous-game histories from the full cleaned same-season schedule before applying the current-game sample restrictions. Thus games inside the excluded date interval are not estimation observations but may supply prior-game or rest information to a later eligible game.

## Model

- Estimate MLB and NBA separately.
- Use the stored-date Saturday indicator as the sole excluded instrument; Sunday and all weekdays are the comparison group.
- Treatment is recorded attendance in thousands. The outcome is a binary current-game home win.
- Include home-team-by-season and away-team-by-season fixed effects, year-month fixed effects, and both teams' rest days, prior-game win indicators, and prior-game signed score margins.
- Main model omits recorded start hour because the source does not distinguish scheduled from actual time. Sensitivities use pooled-month effects, recorded-hour controls, and (MLB only) omission of identified doubleheaders. The calendar-year-by-ISO-week sensitivity is omitted for this expanded sample because residualizing thousands of weekly indicators in the current dense implementation requires impractical memory and compute; this omission is unrelated to outcome estimates.
- OLS, first stage, reduced form, and 2SLS use the same observations and controls within each specification. Report the classical partial F and two-way home-team/date clustered Wald F side by side.
- Calculate 2SLS uncertainty from structural residuals with two-way home-team/date CGM covariance, CR1 and absorbed-FE rank corrections, and t reference degrees of freedom equal to the smaller cluster count minus one. A trusted `linearmodels` IV2SLS comparison remains part of the saved audit.

First-stage statistics are instrument-relevance diagnostics and do not establish exclusion. The Saturday exclusion restriction remains a substantive identifying assumption, not a testable implication of the first stage.
