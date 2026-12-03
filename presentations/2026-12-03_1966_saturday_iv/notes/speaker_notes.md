# Speaker notes (about 10 minutes)

The main talk is slides 1–13. Slides 14 onward are appendix material for questions.

| Slide | Time | Speaking point |
|---|---:|---|
| 1. Title | 0:10 | State the question, outcome, leagues, sample window, and Saturday IV. |
| 2. Why study fan attendance? | 0:50 | The Clippers built a purpose-designed cheering section into a nearly $2 billion arena; their rewards program explicitly incentivizes cheering. The Mets reward ticket purchase, attendance, and in-ballpark spending. These investments show the practical stakes, not causal proof. The research question is whether additional attendance itself changes home results. |
| 3. Start date and stoppages | 1:05 | Explain the 1966 start as 20 years after the NBA's inaugural season. Each omitted labor-stoppage season had lower per-game attendance than the preceding season. |
| 4. COVID and reopening | 0:35 | Distinguish pandemic restrictions from potential return-season novelty. State the league-specific exclusions shown on the slide. |
| 5. League and instrument scope | 0:45 | The project began with four leagues, but comparable historical game-level data narrowed it to MLB and NBA. Weekend was narrowed to Saturday because NBA Sunday games are typically evening games. Emphasize that Saturday can still affect performance through scheduling channels. |
| 6. Literature | 0:45 | Ganz and Allsop use pandemic capacity limits as an IV and report a positive point-margin estimate. This project differs in outcome, sample, and source of variation. |
| 7. Data | 0:50 | Give the raw-to-estimation counts, sources, coverage, and selected sample means. Mention that the appendix includes every summary-statistics variable. |
| 8. Strategy | 0:55 | State the identifying assumption in one sentence. Saturday plausibly shifts attendance, but exclusion is not established and schedule channels remain. |
| 9. Estimation | 0:50 | Define the win indicator, attendance in thousands, Saturday indicator, fixed effects, controls, and two-way clustering. The coefficient is a linear weighted average, not a test of diminishing returns. |
| 10. First stage | 0:55 | Saturday shifts attendance by about 5,600 in MLB and 1,200 in the NBA. Classical partial F and clustered Wald F are both large. These support relevance only. |
| 11. Main results | 1:00 | State the two 2SLS estimates and their clustered intervals in plain language. Both include zero, and NBA is less precise. |
| 12. Robustness | 0:50 | The pooled-month, recorded-hour, and MLB no-doubleheader estimates remain near zero with intervals covering zero. Weekly fixed effects were not feasible in this large sample. |
| 13. Conclusions | 0:45 | Conclude that these data do not show a detectable effect on home-win probability. Distinguish this from Ganz and Allsop's margin outcome; do not claim the current results prove their exclusion restriction failed. Note that Saturday exclusion is also a limitation. |

## If asked about the exclusion restriction

The first stage is strong under both classical and two-way clustered diagnostics, but neither statistic validates the instrument. The identifying assumption is that conditional on team-season effects, year-month effects, and the listed pregame controls, Saturday affects the current win only through attendance. Possible direct schedule paths include travel, rest, start time, preparation, broadcast exposure, and opponent selection. The source does not distinguish scheduled from realized start times.

## If asked about nonlinearity

A single binary instrument produces one linear estimate: a weighted-average effect over the attendance range shifted by Saturday games. It cannot trace diminishing returns. Logs or capacity shares would impose a functional form rather than test a curve.
