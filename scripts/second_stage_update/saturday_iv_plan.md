# Saturday-only instrument analysis plan

Recorded 2026-11-30 before fitting any Saturday-only outcome model. This user-directed extension adds the Saturday-only instrument beside the existing weekend benchmark; it does not replace or select away the weekend results.

- Analyze MLB and NBA separately, using the same calendar years (2001–2019), regular-season samples, decisive outcomes, valid attendance, and pregame controls as the existing weekend models.
- Define the new instrument as Saturday = 1 for games with a stored calendar date on Saturday and 0 for games on every other day, including Sunday. Do not infer local arena time or adjust time zones because the source does not identify its date/time zone.
- Re-estimate the weekend benchmark and Saturday-only model from the same data and code in a new output directory. Each pair uses identical games, outcomes, treatment, controls, fixed effects, clustering, covariance correction, and reference degrees of freedom; only the excluded instrument changes.
- Keep the existing specifications: year-month fixed effects for main, pooled-month, ISO calendar-year-by-week, recorded-hour sensitivity, and MLB-only omission of identified doubleheaders. OLS, first stage, reduced form, and 2SLS use identical observations and controls within a specification.
- Treatment is recorded attendance in thousands; outcome is a decisive binary current-game home win. Report 2SLS in percentage points per 1,000 attendees. Report first-stage shifts and confidence intervals in fans, with both classical partial F and two-way home-team/date clustered Wald F.
- Cluster by current home team and stored game date. Preserve the existing finite-sample CR1 correction and t reference df = min(home-team clusters, date clusters) - 1. The limited home-team cluster counts and unmodeled away-team dependence remain limitations.
- Summarize source-file row counts, 2001–2019 source rows, estimation counts, and main-sample summary statistics. Preserve source-row identifiers in manifests.
- Do not select an instrument or specification based on a high first-stage statistic or current-game outcome coefficient. The Saturday model answers the user’s stated specification question; first-stage relevance does not establish exclusion.

Identifying assumption for the report: conditional on home-team-by-season and away-team-by-season effects, year-month effects, both teams’ rest, and their previous-game results and signed margins, the stored-date Saturday indicator affects the current home-win outcome only through its effect on recorded attendance.
