# COVID-attendance-exclusion analysis plan

Recorded 2026-12-01 before fitting the COVID-excluded outcome models. This extends the paired Saturday-only/weekend analysis through the latest available source years while retaining the existing 2001 lower bound. It writes to a new results folder and leaves all earlier results intact.

- Keep separate regular-season MLB and NBA analyses. Start from the complete processed game files, not the earlier 2001–2019 first-stage sample, so post-reopening seasons can enter.
- MLB: exclude every game in the 2020 season and every game dated January 1 through July 30, 2021 inclusive. Retain MLB games dated July 31, 2021 onward.
- NBA: exclude the full 2019–20 and 2020–21 regular seasons (season IDs 2019 and 2020), and retain the 2021–22 season (season ID 2021) onward. This follows the user's full-capacity return cutoff and drops the mixed 2019–20 season as a whole.
- Keep all available pre-COVID games dated 2001 or later. Prior-game histories are read from the complete cleaned files, with current-game sample eligibility determined by the rules above.
- Re-estimate weekend (Saturday/Sunday) and Saturday-only instruments side by side using the same observations, controls, fixed effects, cluster definitions, covariance correction, and t reference degrees of freedom within each league/specification pair.
- Keep the main year-month fixed-effects model and the existing pooled-month, ISO calendar-year-by-week, recorded-hour, and MLB no-doubleheaders sensitivities. Outcome is a decisive current home win; treatment is recorded attendance in thousands.
- Report two-way home-team/date clustered confidence intervals and first-stage Wald F separately from the classical partial F. Neither F statistic determines instrument choice or establishes exclusion.
- Report full source-file counts, rows dated 2001 onward, COVID-window exclusions, estimation sample counts, summary statistics, sample manifests, figures, Anderson–Rubin sets, and provenance.

Identifying assumption: Conditional on home-team-by-season and away-team-by-season effects, year-month effects, both teams' rest, and their previous-game results and signed margins, the stored-date Saturday indicator affects the current home-win outcome only through its effect on recorded attendance.
