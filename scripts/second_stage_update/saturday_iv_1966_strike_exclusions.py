"""Re-estimate Saturday-only IV models from 1966 with pandemic and strike exclusions.

Run from the repository root:
  python scripts/second_stage_update/saturday_iv_1966_strike_exclusions.py

Uses regular-season games dated 1966 onward. Omits MLB seasons 1972, 1981, 1995,
2020, and 2021; and NBA seasons 1998-99, 2011-12, 2020-21, and 2021-22. The
NBA COVID exclusion begins March 13, 2020. Writes to a new folder and preserves
all previous analysis output.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import weekend_iv as estimator
import compare_weekend_saturday_iv as common

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "saturday_iv_1966_strike_covid_excluded"
FIGURES = OUT / "figures"
SAMPLE_OUT = OUT / "samples"
LEAGUES = ["MLB", "NBA"]
INSTRUMENTS = ["saturday"]
START_YEAR = 1966
NBA_COVID_START = pd.Timestamp("2020-03-13")
NBA_COVID_END = pd.Timestamp("2021-07-01")
NBA_NOVELTY_SEASONS = {2021}  # season_id 2021 is the 2021-22 NBA season
SPECIFICATIONS = {
    "MLB": ["main", "pooled_month", "recorded_hour", "no_doubleheaders"],
    "NBA": ["main", "pooled_month", "recorded_hour"],
}
MANIFEST_COLUMNS = [
    "game_id", "source_row_number", "date_key", "season_id",
    "home_team_id", "away_team_id", "attendance", "home_win", "weekend", "saturday",
]
BASE_CONTROLS = ["home_rest_days", "away_rest_days", "home_prev_win", "away_prev_win",
                 "home_prev_margin_signed", "away_prev_margin_signed"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def make_paper_figures(results: pd.DataFrame, samples: dict[str, pd.DataFrame]) -> None:
    """Export publication-ready vector figures plus PNG previews and TeX snippets."""
    plt.rcParams.update({
        "font.family": "serif", "font.size": 9, "axes.labelsize": 9,
        "axes.titlesize": 10, "xtick.labelsize": 8, "ytick.labelsize": 8,
        "axes.spines.top": False, "axes.spines.right": False,
        "figure.facecolor": "white", "axes.facecolor": "white",
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
    })
    navy, orange, grey, grid = "#24476B", "#C46A2B", "#64717D", "#D8DEE5"

    def save(fig: plt.Figure, stem: str) -> None:
        for suffix, kwargs in [("pdf", {}), ("svg", {}), ("png", {"dpi": 320})]:
            fig.savefig(FIGURES / f"{stem}.{suffix}", bbox_inches="tight", **kwargs)
        plt.close(fig)

    # Adjusted attendance shift from the Saturday first stage.
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.65), constrained_layout=True)
    for i, (ax, league) in enumerate(zip(axes, LEAGUES)):
        row = results.loc[
            results.league.eq(league) & results.specification.eq("main")
            & results.model.eq("first_stage")
        ].iloc[0]
        point, lo, hi = (1000 * row[k] for k in ["coefficient", "ci_low", "ci_high"])
        ax.errorbar(point, 0, xerr=[[point-lo], [hi-point]], fmt="o", color=navy,
                    markersize=5.5, capsize=3.5, linewidth=1.5, zorder=3)
        ax.axvline(0, color=grey, linewidth=0.9, linestyle=(0, (3, 2)))
        ax.set_yticks([0], ["Saturday"])
        ax.set_title(f"{chr(65+i)}  {league}", loc="left", fontweight="bold")
        ax.set_xlabel("Adjusted attendance change (fans)")
        ax.grid(axis="x", color=grid, linewidth=0.6)
        ax.set_axisbelow(True)
        ax.annotate(f"{point:+,.0f}", (point, 0), xytext=(0, 10), textcoords="offset points",
                    ha="center", va="bottom", color=navy, fontsize=8)
    save(fig, "paper_first_stage_shift")

    # 2SLS estimates in percentage points per 1,000 attendees.
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.65), constrained_layout=True)
    for i, (ax, league) in enumerate(zip(axes, LEAGUES)):
        row = results.loc[
            results.league.eq(league) & results.specification.eq("main")
            & results.model.eq("2SLS")
        ].iloc[0]
        point, lo, hi = (100 * row[k] for k in ["coefficient", "ci_low", "ci_high"])
        ax.errorbar(point, 0, xerr=[[point-lo], [hi-point]], fmt="o", color=navy,
                    markersize=5.5, capsize=3.5, linewidth=1.5, zorder=3)
        ax.axvline(0, color=grey, linewidth=0.9, linestyle=(0, (3, 2)))
        ax.set_yticks([0], ["Saturday IV"])
        ax.set_title(f"{chr(65+i)}  {league}", loc="left", fontweight="bold")
        ax.set_xlabel("Percentage points per 1,000 attendees")
        ax.grid(axis="x", color=grid, linewidth=0.6)
        ax.set_axisbelow(True)
        ax.annotate(f"{point:+.2f}", (point, 0), xytext=(0, 10), textcoords="offset points",
                    ha="center", va="bottom", color=navy, fontsize=8)
    save(fig, "paper_2sls_estimates")

    # Descriptive raw gate means by stored weekday, with Saturday highlighted.
    day_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.85), constrained_layout=True)
    for i, (ax, league) in enumerate(zip(axes, LEAGUES)):
        d = samples[league].copy()
        means = d.groupby(d.game_date.dt.day_of_week).attendance.mean().reindex(range(7)) / 1000
        ax.bar(np.arange(7), means, width=0.72,
               color=[orange if j == 5 else "#B8C2CC" for j in range(7)], edgecolor="none")
        ax.set_xticks(np.arange(7), day_labels)
        ax.set_ylabel("Mean recorded attendance (thousands)")
        ax.set_title(f"{chr(65+i)}  {league}", loc="left", fontweight="bold")
        ax.grid(axis="y", color=grid, linewidth=0.6)
        ax.set_axisbelow(True)
    save(fig, "paper_attendance_by_weekday")

    snippets = r"""% Vector figures for Overleaf: upload the PDF files from this folder.
\begin{figure}[htbp]
  \centering
  \includegraphics[width=0.82\linewidth]{paper_first_stage_shift.pdf}
  \caption{Adjusted attendance shift associated with Saturday games. Bars show 95\% two-way home-team/date clustered confidence intervals.}
  \label{fig:first-stage-saturday}
\end{figure}

\begin{figure}[htbp]
  \centering
  \includegraphics[width=0.82\linewidth]{paper_2sls_estimates.pdf}
  \caption{Saturday-instrument 2SLS estimates for the effect of 1,000 additional recorded attendees on home-win probability. Points are percentage points; intervals are 95\% two-way home-team/date clustered confidence intervals.}
  \label{fig:saturday-2sls}
\end{figure}

\begin{figure}[htbp]
  \centering
  \includegraphics[width=0.82\linewidth]{paper_attendance_by_weekday.pdf}
  \caption{Mean recorded attendance by stored game-date weekday in each main estimation sample. Saturday is highlighted.}
  \label{fig:attendance-weekday}
\end{figure}
"""
    (FIGURES / "overleaf_figure_snippets.tex").write_text(snippets, encoding="utf-8")


def exclusion_masks(league: str, dates: pd.Series, season_id: pd.Series) -> dict[str, pd.Series]:
    season = pd.to_numeric(season_id, errors="coerce")
    if league == "MLB":
        return {
            "MLB 1972 work-stoppage season": season.eq(1972),
            "MLB 1981 work-stoppage season": season.eq(1981),
            "MLB 1995 work-stoppage season": season.eq(1995),
            "MLB 2020 COVID season": season.eq(2020),
            "MLB 2021 novelty season": season.eq(2021),
        }
    normalized = dates.dt.normalize()
    return {
        "NBA COVID disruption window (2020-03-13 through 2021-06-30)":
            normalized.ge(NBA_COVID_START) & normalized.lt(NBA_COVID_END),
        "NBA 1998-99 work-stoppage season": season.eq(1998),
        "NBA 2011-12 work-stoppage season": season.eq(2011),
        "NBA 2021-22 novelty season": season.isin(NBA_NOVELTY_SEASONS),
    }


def raw_source_audit(league: str) -> tuple[pd.DataFrame, dict]:
    path = ROOT / "Data" / "raw" / f"{league} Data.csv"
    raw = pd.read_csv(path, low_memory=False)
    raw["source_row_number"] = np.arange(1, len(raw) + 1, dtype=np.int64)
    if league == "MLB":
        raw["raw_game_id"] = estimator.canon_id(raw["gid"])
        raw_dates_text = pd.to_numeric(raw["date"], errors="coerce").astype("Int64").astype("string")
        dates = pd.to_datetime(raw_dates_text, format="%Y%m%d", errors="coerce")
        season = pd.to_numeric(raw["season"], errors="coerce")
    else:
        raw["raw_game_id"] = estimator.canon_id(raw["gameId"])
        dates = pd.to_datetime(raw["gameDate"], errors="coerce")
        season = dates.dt.year.where(dates.dt.month.ge(7), dates.dt.year - 1)
    raw["raw_date"] = dates
    masks = exclusion_masks(league, dates, season)
    excluded = pd.Series(False, index=raw.index)
    for mask in masks.values():
        excluded |= mask.fillna(False)
    in_window = dates.dt.year.ge(START_YEAR)
    audit = {
        "raw_file": str(path.relative_to(ROOT)),
        "raw_file_rows": int(len(raw)),
        "raw_rows_dated_from_start_year": int(in_window.sum()),
        "raw_rows_excluded_by_reason_since_start_year": {
            name: int((in_window & mask.fillna(False)).sum()) for name, mask in masks.items()
        },
        "raw_rows_excluded_since_start_year": int((in_window & excluded).sum()),
        "raw_rows_dated_from_start_year_after_all_exclusions": int((in_window & ~excluded).sum()),
        "raw_rows_with_missing_or_unparsed_date": int(dates.isna().sum()),
    }
    return raw, audit


def load_full_league(league: str) -> tuple[pd.DataFrame, dict]:
    clean_path = ROOT / "Data" / "processed" / f"{league.lower()}_games_clean.csv"
    clean = pd.read_csv(clean_path, low_memory=False)
    clean["game_date"] = pd.to_datetime(clean["game_date"])
    clean["game_id"] = estimator.canon_id(clean["game_id"])
    clean["home_team_id"] = clean["home_team_id"].astype("string")
    clean["away_team_id"] = clean["away_team_id"].astype("string")
    if clean["game_id"].duplicated().any() or clean["source_row_number"].duplicated().any():
        raise ValueError(f"{league}: cleaned game IDs or source row numbers are not unique.")

    raw, raw_audit = raw_source_audit(league)
    raw_columns = ["source_row_number", "raw_game_id"]
    raw_columns += ["starttime", "number"] if league == "MLB" else ["gameDate"]
    current = clean.loc[clean.game_date.dt.year.ge(START_YEAR)].copy()
    joined = current.merge(
        raw[raw_columns], on="source_row_number", how="left",
        validate="one_to_one", indicator=True,
    )
    if not joined["_merge"].eq("both").all():
        raise ValueError(f"{league}: processed games did not all join to their raw source rows.")
    if not joined["game_id"].eq(joined["raw_game_id"]).all():
        raise ValueError(f"{league}: raw and processed game IDs disagree.")
    joined = joined.drop(columns=["_merge", "raw_game_id"])

    masks = exclusion_masks(league, joined.game_date, joined.season_id)
    excluded = pd.Series(False, index=joined.index)
    for mask in masks.values():
        excluded |= mask.fillna(False)
    regular = joined.game_type.astype(str).str.casefold().isin(["regular", "regular season"])
    exclusion_audit = {
        "clean_rows_dated_from_start_year": int(len(joined)),
        "clean_rows_excluded_by_reason": {
            name: int(mask.fillna(False).sum()) for name, mask in masks.items()
        },
        "clean_rows_excluded_total": int(excluded.sum()),
        "regular_season_rows_excluded_total": int((excluded & regular).sum()),
        "clean_rows_dated_from_start_year_after_all_exclusions": int((~excluded).sum()),
        "regular_season_rows_after_all_exclusions": int((~excluded & regular).sum()),
        "exclusion_definitions": {"start_year": START_YEAR, "reasons": list(masks)},
    }
    base = joined.loc[~excluded].copy().reset_index(drop=True)

    history = clean.set_index("game_id", drop=False)
    bad_prior = {}
    for side in ["home", "away"]:
        prior_id = estimator.canon_id(base[f"{side}_prev_game_id"])
        present = prior_id.notna()
        if not prior_id.loc[present].isin(history.index).all():
            raise ValueError(f"{league}: {side} previous-game ID is missing from the clean history.")
        prior_team_home = prior_id.map(history.home_team_id.astype("string"))
        prior_team_away = prior_id.map(history.away_team_id.astype("string"))
        current_team = base[f"{side}_team_id"].astype("string")
        if not (current_team.loc[present].eq(prior_team_home.loc[present]) |
                current_team.loc[present].eq(prior_team_away.loc[present])).all():
            raise ValueError(f"{league}: previous game does not belong to the current team.")
        if not prior_id.map(history.season_id).loc[present].eq(base.season_id.loc[present]).all():
            raise ValueError(f"{league}: a prior-game link crosses seasons.")
        prior_date = prior_id.map(history.game_date)
        if not prior_date.loc[present].le(base.loc[present, "game_date"]).all():
            raise ValueError(f"{league}: a prior-game link is not chronological.")
        prior_result = prior_id.map(history.home_win).astype(float)
        prior_margin = prior_id.map(history.score_margin).astype(float)
        invalid_tie = prior_result.eq(0.5) if league == "NBA" else pd.Series(False, index=base.index)
        bad_prior[side] = int(invalid_tie.sum())
        prior_result.loc[invalid_tie] = np.nan
        prior_margin.loc[invalid_tie] = np.nan
        previous_home_side = current_team.eq(prior_team_home).fillna(False)
        base[f"{side}_prev_win"] = np.where(previous_home_side, prior_result, 1 - prior_result)
        base[f"{side}_prev_margin_signed"] = np.where(previous_home_side, prior_margin, -prior_margin)
        gap = (base.game_date.dt.normalize() - prior_date.dt.normalize()).dt.days
        base[f"{side}_rest_days"] = (gap - 1).clip(lower=0)

    if league == "MLB":
        minute = base.starttime.map(estimator.parse_clock)
        base["doubleheader"] = pd.to_numeric(base.number, errors="coerce").gt(0)
    else:
        source_time = pd.to_datetime(base.gameDate)
        if not source_time.eq(base.game_date).all():
            raise ValueError("NBA processed and raw game datetimes disagree.")
        minute = source_time.dt.hour * 60 + source_time.dt.minute
        base["doubleheader"] = False
    base["game_hour"] = minute.floordiv(60).astype("Int64").astype("string").fillna("Unknown").astype(str)
    base["date_key"] = base.game_date.dt.strftime("%Y-%m-%d")
    base["year_month"] = base.game_date.dt.strftime("%Y-%m")
    base["month"] = base.game_date.dt.month.astype(str)
    iso = base.game_date.dt.isocalendar()
    base["year_week"] = iso.year.astype(str) + "-" + iso.week.astype(str).str.zfill(2)
    base["weekend"] = base.game_date.dt.day_of_week.ge(5).astype(int)
    base["saturday"] = base.game_date.dt.day_of_week.eq(5).astype(int)
    base["attendance_1000"] = pd.to_numeric(base.attendance, errors="coerce") / 1000
    base["home_season"] = base.home_team_id.astype(str) + "|" + base.season_id.astype(str)
    base["away_season"] = base.away_team_id.astype(str) + "|" + base.season_id.astype(str)

    regular = base.game_type.astype(str).str.casefold().isin(["regular", "regular season"])
    decisive = base.home_win.isin([0, 1])
    valid_attendance = base.attendance_quality.eq("valid") & pd.to_numeric(base.attendance, errors="coerce").gt(0)
    controls_ok = base[BASE_CONTROLS].notna().all(axis=1)
    main = base.loc[regular & decisive & valid_attendance & controls_ok].copy().reset_index(drop=True)
    if main.empty:
        raise ValueError(f"{league}: requested-exclusion estimation sample is empty.")

    exclusion_audit.update({
        "valid_attendance_rows_after_all_exclusions": int((base.attendance_quality.eq("valid") & base.attendance.gt(0)).sum()),
        "regular_decisive_rows_missing_lag_controls": int((regular & decisive & valid_attendance & ~controls_ok).sum()),
        "main_n": int(len(main)),
        "main_date_min": str(main.game_date.min()),
        "main_date_max": str(main.game_date.max()),
        "main_season_ids": sorted(int(x) for x in main.season_id.dropna().unique()),
        "main_weekend_n": int(main.weekend.sum()),
        "main_saturday_n": int(main.saturday.sum()),
        "main_attendance_mean": float(main.attendance.mean()),
        "main_attendance_sd": float(main.attendance.std()),
        "main_home_win_mean": float(main.home_win.mean()),
        "main_weekend_raw_mean_attendance": float(main.loc[main.weekend.eq(1), "attendance"].mean()),
        "main_saturday_raw_mean_attendance": float(main.loc[main.saturday.eq(1), "attendance"].mean()),
        "main_non_saturday_raw_mean_attendance": float(main.loc[main.saturday.eq(0), "attendance"].mean()),
        "bad_nba_prior_tied_scores_by_side": bad_prior,
        "main_attendance_units": "recorded fans; no capacity normalization or paid-versus-present validation",
    })
    audit = {"league": league, "raw_source": raw_audit, **exclusion_audit}
    return main, audit


def make_report(results: pd.DataFrame, summary: pd.DataFrame, sample_counts: pd.DataFrame,
                audits: dict[str, dict], catalog: pd.DataFrame) -> str:
    def row(league, model, spec='main'):
        selected = results.loc[
            results.league.eq(league) & results.instrument.eq('saturday')
            & results.model.eq(model) & results.specification.eq(spec)
        ]
        if len(selected) != 1:
            raise ValueError(f'Expected one {league}/{spec}/{model} result.')
        return selected.iloc[0]

    main_rows, effect_sentences = [], []
    for league in LEAGUES:
        fs, iv = row(league, 'first_stage'), row(league, '2SLS')
        main_rows.append([
            league,
            f'{1000*fs.coefficient:+,.0f} [{1000*fs.ci_low:+,.0f}, {1000*fs.ci_high:+,.0f}]',
            f'{fs.classical_partial_F:.2f}', f'{fs.two_way_clustered_Wald_F:.2f}',
            f'{100*iv.coefficient:+.3f} [{100*iv.ci_low:+.3f}, {100*iv.ci_high:+.3f}]',
            f'{int(iv.n):,}; {int(iv.home_team_clusters)}/{int(iv.date_clusters):,}',
        ])
        effect_sentences.append(
            f'{league}: {100*iv.coefficient:+.3f} percentage points per 1,000 recorded fans '
            f'(95% two-way home-team/date clustered interval {100*iv.ci_low:+.3f} to '
            f'{100*iv.ci_high:+.3f}; N={int(iv.n):,})'
        )

    source_rows = []
    for league in LEAGUES:
        a = audits[league]
        raw = a['raw_source']
        source_rows.append([
            league, f'{raw["raw_file_rows"]:,}', f'{raw["raw_rows_dated_from_start_year"]:,}',
            f'{a["clean_rows_dated_from_start_year"]:,}',
            f'{raw["raw_rows_excluded_since_start_year"]:,}',
            f'{raw["raw_rows_dated_from_start_year_after_all_exclusions"]:,}',
            f'{a["clean_rows_dated_from_start_year_after_all_exclusions"]:,}',
            f'{a["main_n"]:,}', f'{a["main_date_min"][:10]} to {a["main_date_max"][:10]}',
        ])

    sample_rows = []
    for _, s in sample_counts.sort_values(['league', 'specification']).iterrows():
        sample_rows.append([
            s.league, 'Saturday only', s.specification,
            f'{int(s.raw_file_rows):,}', f'{int(s.raw_rows_dated_from_start_year):,}',
            f'{int(s.raw_rows_excluded_since_start_year):,}',
            f'{int(s.raw_rows_dated_from_start_year_after_all_exclusions):,}',
            f'{int(s.estimation_sample_n):,}',
            f'{int(s.home_team_clusters)}/{int(s.date_clusters):,}',
        ])

    summary_rows = [[
        r.league, r.variable, f'{int(r.n):,}', f'{r["mean"]:,.2f}',
        f'{r.sd:,.2f}', f'{r["min"]:,.2f}', f'{r["max"]:,.2f}',
    ] for _, r in summary.iterrows()]

    spec_labels = {
        'main': 'Main (year-month FE)',
        'pooled_month': 'Pooled-month FE',
        'recorded_hour': 'Recorded-hour sensitivity',
        'no_doubleheaders': 'MLB no-doubleheaders',
    }
    robustness = []
    for league in LEAGUES:
        for spec in SPECIFICATIONS[league]:
            iv = row(league, '2SLS', spec)
            robustness.append([
                league, spec_labels[spec],
                f'{100*iv.coefficient:+.3f} [{100*iv.ci_low:+.3f}, {100*iv.ci_high:+.3f}]',
                f'{int(iv.n):,}',
            ])

    candidate_rows = [[
        str(r.candidate), str(r.family), str(r.definition), str(r.exclusion_assessment),
    ] for _, r in catalog.sort_values(['family', 'candidate']).iterrows()]

    return '\n'.join([
        '# Saturday-only IV analysis from 1966 with requested exclusions',
        '',
        'Run date: 2026-12-02. This run estimates Saturday-only first stages and 2SLS for MLB and NBA regular-season games dated 1966 onward. It writes to a separate folder and preserves all prior analyses.',
        '',
        '## Sample scope and exclusions',
        '',
        '- Calendar-date lower bound: January 1, 1966 in both leagues. This is the requested 20-year fan-culture buildup from the NBA\'s 1946 inaugural season; it is a sample-design choice rather than a measured maturation effect.',
        '- MLB seasons omitted in full: 1972, 1981, and 1995 (work stoppages); 2020 (COVID); and 2021 (possible return-season novelty).',
        '- NBA seasons omitted in full: 1998-99 and 2011-12 (work stoppages); 2020-21 (COVID); and 2021-22 (possible reopening novelty). The NBA COVID window begins March 13, 2020 and runs through June 30, 2021. In the cleaned data, these NBA seasons are season_id 2020 and 2021, respectively.',
        '- The request repeated MLB as the league for the 2021-22 novelty season. I interpreted that season as NBA 2021-22, consistent with the NBA season-year convention and the capacity-recovery context. Exact row counts by exclusion are in `data_audit.json`.',
        '- The remaining sample consists of regular-season games with positive valid recorded attendance, a decisive home result, and complete controls. Prior-game histories and rest use the full cleaned schedule before current-game exclusions. Prior-game links stay within a season.',
        '',
        'Raw and processed source rows are counted before applying regular-season, attendance-quality, outcome, and control-completeness filters.',
        '',
        common.md_table(
            ['League', 'All raw rows', 'Raw dated 1966+', 'Cleaned dated 1966+', 'Raw rows removed by requested exclusions', 'Raw remaining after exclusions', 'Cleaned remaining after exclusions', 'Main estimation N', 'Main date range'],
            source_rows,
        ),
        '',
        '## Main results',
        '',
        f'The Saturday-only 2SLS estimates are {effect_sentences[0]} and {effect_sentences[1]}. Both 95% intervals include zero; neither is statistically distinguishable from zero in this specification.',
        '',
        common.md_table(
            ['League', 'Adjusted attendance shift, fans (95% CI)', 'Classical partial F', 'Two-way clustered Wald F', '2SLS, pp per 1,000 fans (95% CI)', 'N; home-team/date clusters'],
            main_rows,
        ),
        '',
        'The attendance shifts are conditional on the main controls and fixed effects. The mean attendance in each main sample is '
        + ' and '.join(f'{league} {audits[league]["main_attendance_mean"]:,.0f} fans' for league in LEAGUES) + '.',
        '',
        '## Paper-ready figures',
        '',
        '![Adjusted first-stage Saturday attendance shifts](figures/paper_first_stage_shift.png)',
        '',
        '![Saturday IV 2SLS estimates](figures/paper_2sls_estimates.png)',
        '',
        '![Mean attendance by weekday](figures/paper_attendance_by_weekday.png)',
        '',
        'Vector PDF and editable SVG copies are in `figures/`; `figures/overleaf_figure_snippets.tex` contains copy-ready LaTeX figure blocks.',
        '',
        '## Identification and interpretation',
        '',
        'Identifying assumption: Conditional on home-team-by-season and away-team-by-season effects, year-month effects, both teams\' rest, prior-game results, and signed margins, the stored-date Saturday indicator affects the current home-win outcome only through its effect on recorded attendance.',
        '',
        'Saturday plausibly raises attendance by making games easier to attend. Exclusion remains uncertain because Saturday can also change travel, rest, game timing, preparation, broadcast exposure, opponents, and player routines. The source does not distinguish scheduled from realized tipoff/start times or verify the time zone attached to stored dates. Exact-date effects absorb the instrument, so daily scheduling factors cannot all be controlled while retaining it. The estimates remain exploratory.',
        '',
        'The binary instrument yields one linear estimate: a weighted average effect over the attendance range shifted by Saturdays. It does not test diminishing returns. Logs or attendance as a capacity share would impose a curve rather than test for one.',
        '',
        'The classical partial F and two-way home-team/date clustered Wald F are both reported. They diagnose relevance; neither establishes the exclusion restriction.',
        '',
        '## Counts for every estimation sample',
        '',
        common.md_table(
            ['League', 'Instrument', 'Specification', 'All raw rows', 'Raw dated 1966+', 'Rows excluded', 'Raw remaining', 'Estimation N', 'Home-team/date clusters'],
            sample_rows,
        ),
        '',
        '## Summary statistics',
        '',
        'Statistics use each league\'s main post-filter estimation sample. Attendance is in fans, the outcome and day indicators are proportions, and signed margins are in runs or points.',
        '',
        common.md_table(['League', 'Variable', 'N', 'Mean', 'SD', 'Min', 'Max'], summary_rows),
        '',
        '## Sensitivity estimates',
        '',
        'The main model uses year-month effects. Sensitivities use pooled-month effects, recorded-hour controls, and (MLB only) omission of identified doubleheaders. Calendar-year-by-week effects were not run: thousands of week indicators make the current dense residualization impractical for this expanded historical sample. Recorded hour is a sensitivity because the source does not establish scheduled versus realized timing.',
        '',
        common.md_table(['League', 'Specification', '2SLS, pp per 1,000 fans (95% CI)', 'N'], robustness),
        '',
        'Full OLS, first-stage, reduced-form, and 2SLS estimates, classical partial F, clustered Wald F, sample sizes, cluster counts, and ranks are in `model_results.csv`. Anderson-Rubin sets are in `anderson_rubin.json`; inference remains conditional on instrument exclusion and uses few-cluster t reference degrees of freedom.',
        '',
        '## Candidate inventory',
        '',
        'The complete underlying 772-row screen remains at `results/instrument_candidates/all_candidate_inventory.csv`. The table lists each candidate with its definition and saved exclusion assessment. A strong first stage is not a reason by itself to choose an instrument.',
        '',
        common.md_table(['Candidate', 'Family', 'Definition', 'Exclusion assessment'], candidate_rows),
        '',
        'Reproduce from the repository root with:',
        '',
        '    python scripts/second_stage_update/saturday_iv_1966_strike_exclusions.py',
        '',
        'This run writes to `results/saturday_iv_1966_strike_covid_excluded/` and leaves earlier output folders intact.',
        '',
    ])

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    SAMPLE_OUT.mkdir(parents=True, exist_ok=True)
    common.FIGURES = FIGURES
    common.LEAGUES = LEAGUES
    common.INSTRUMENTS = INSTRUMENTS

    results_by_instrument = {item: [] for item in INSTRUMENTS}
    ar_by_instrument = {item: [] for item in INSTRUMENTS}
    samples = {}
    audits = {}
    sample_count_rows = []

    for league in LEAGUES:
        data, audit = load_full_league(league)
        samples[league] = data
        audits[league] = audit
        for instrument in INSTRUMENTS:
            instrument_dir = OUT / instrument
            instrument_dir.mkdir(parents=True, exist_ok=True)
            estimator.OUT = instrument_dir
            model_data = data.copy()
            if instrument == "saturday":
                model_data["weekend"] = model_data["saturday"]
            for spec in SPECIFICATIONS[league]:
                model_rows, ar = estimator.estimate(model_data, league, spec)
                label = "Saturday-only" if instrument == "saturday" else "Weekend (Sat/Sun)"
                for item in model_rows:
                    item["instrument"] = instrument
                    item["instrument_label"] = label
                    if item["model"] == "first_stage":
                        item["unit"] = f"attendance (1,000s) per {label.lower()} indicator"
                    elif item["model"] == "reduced_form":
                        item["unit"] = f"home-win probability per {label.lower()} indicator"
                    if "residualized_weekend_variance" in item:
                        item["residualized_instrument_variance"] = item.pop("residualized_weekend_variance")
                ar["instrument"] = instrument
                ar["instrument_label"] = label
                results_by_instrument[instrument].extend(model_rows)
                ar_by_instrument[instrument].append(ar)

                # The shared estimator emits a per-instrument manifest. Remove that
                # duplicate immediately; one paired manifest is stored below.
                generated_manifest = instrument_dir / f"{league.lower()}_{spec}_sample_manifest.csv"
                if generated_manifest.exists():
                    generated_manifest.unlink()

                manifest_data = data.loc[~data.doubleheader].copy() if spec == "no_doubleheaders" else data
                if instrument == "saturday":
                    manifest_data[MANIFEST_COLUMNS].to_csv(
                        SAMPLE_OUT / f"{league.lower()}_{spec}_sample_manifest.csv", index=False
                    )
                first_stage = next(item for item in model_rows if item["model"] == "first_stage")
                sample_count_rows.append({
                    "league": league,
                    "instrument": instrument,
                    "specification": spec,
                    "raw_file_rows": audit["raw_source"]["raw_file_rows"],
                    "raw_rows_dated_from_start_year": audit["raw_source"]["raw_rows_dated_from_start_year"],
                    "raw_rows_excluded_since_start_year": audit["raw_source"]["raw_rows_excluded_since_start_year"],
                    "raw_rows_dated_from_start_year_after_all_exclusions": audit["raw_source"]["raw_rows_dated_from_start_year_after_all_exclusions"],
                    "estimation_sample_n": int(first_stage["n"]),
                    "home_team_clusters": int(first_stage["home_team_clusters"]),
                    "date_clusters": int(first_stage["date_clusters"]),
                    "source_rows_in_paired_manifest": int(manifest_data.source_row_number.nunique()),
                })
                print(f"{league} {instrument} {spec} N={first_stage['n']} completed", flush=True)

    result_frames = []
    for instrument in INSTRUMENTS:
        frame = pd.DataFrame(results_by_instrument[instrument])
        frame.to_csv(OUT / instrument / "model_results.csv", index=False)
        (OUT / instrument / "anderson_rubin.json").write_text(
            json.dumps(ar_by_instrument[instrument], indent=2), encoding="utf-8"
        )
        result_frames.append(frame)
    results = pd.concat(result_frames, ignore_index=True)
    results.to_csv(OUT / "model_results.csv", index=False)
    (OUT / "anderson_rubin.json").write_text(
        json.dumps([item for instrument in INSTRUMENTS for item in ar_by_instrument[instrument]], indent=2),
        encoding="utf-8",
    )
    (OUT / "data_audit.json").write_text(json.dumps(audits, indent=2, default=str), encoding="utf-8")
    sample_counts = pd.DataFrame(sample_count_rows)
    sample_counts.to_csv(OUT / "sample_counts.csv", index=False)
    summary = common.make_summary_statistics(samples)
    summary.to_csv(OUT / "summary_statistics.csv", index=False)
    catalog = common.make_candidate_catalog()
    catalog.to_csv(OUT / "candidate_catalog.csv", index=False)
    common.make_figures(results, samples)
    make_paper_figures(results, samples)
    (OUT / "analysis_report.md").write_text(
        make_report(results, summary, sample_counts, audits, catalog), encoding="utf-8"
    )

    input_paths = (
        list((ROOT / "Data" / "raw").glob("*.csv"))
        + list((ROOT / "Data" / "processed").glob("*.csv"))
        + [
            Path(__file__),
            ROOT / "scripts" / "second_stage_update" / "saturday_iv_1966_strike_exclusions_plan.md",
            ROOT / "scripts" / "prepare_data.py",
            ROOT / "results" / "cleaning" / "data_coverage.csv",
            ROOT / "scripts" / "second_stage_update" / "weekend_iv.py",
            ROOT / "scripts" / "second_stage_update" / "compare_weekend_saturday_iv.py",
            ROOT / "scripts" / "second_stage_update" / "requirements.lock.txt",
            ROOT / "results" / "instrument_candidates" / "all_candidate_inventory.csv",
        ]
    )
    source_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    packages = {}
    for name in ["numpy", "pandas", "scipy", "patsy", "pyhdfe", "linearmodels", "matplotlib"]:
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = "not installed"
    provenance = {
        "source_branch": subprocess.run(
            ["git", "branch", "--show-current"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.strip(),
        "source_commit_before_results_commit": source_commit,
        "run_utc": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "packages": packages,
        "analysis_scope": "1966 onward, Saturday-only instrument; excludes requested MLB and NBA work-stoppage, COVID, and novelty seasons",
        "exclusions": {
            "MLB": ["1972", "1981", "1995", "2020", "2021"],
            "NBA": ["1998-99", "2011-12", "2020-21", "2021-22"],
            "NBA_COVID_date_window": "2020-03-13 through 2021-06-30 inclusive",
            "interpretation_note": "The user's 2021-22 novelty sentence repeated MLB; interpreted as NBA 2021-22.",
        },
        "omitted_sensitivity": "calendar-year-by-week fixed effects; dense residualization of thousands of weekly indicators was impractical at this expanded historical sample size",
        "inference": "two-way current-home-team/stored-date clustered CGM covariance with CR1 corrections and absorbed-FE rank correction; t df=min(cluster counts)-1",
        "files": {str(path.relative_to(ROOT)): sha256(path) for path in sorted(set(input_paths))},
    }
    (OUT / "provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")

    main_iv = results.loc[(results.specification == "main") & (results.model == "2SLS")].copy()
    main_iv["estimate_pp"] = 100 * main_iv.coefficient
    main_iv["ci_low_pp"] = 100 * main_iv.ci_low
    main_iv["ci_high_pp"] = 100 * main_iv.ci_high
    print("\nMain 2SLS estimates (percentage points per 1,000 attendees):")
    print(main_iv[["league", "instrument", "n", "estimate_pp", "ci_low_pp", "ci_high_pp"]].to_string(index=False))
    print(f"\nWrote report and figures to {OUT}")


if __name__ == "__main__":
    main()
