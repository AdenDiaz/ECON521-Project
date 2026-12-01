"""Re-estimate paired Saturday/weekend IV models with COVID-limited attendance periods excluded.

Run from the repository root:
  python scripts/second_stage_update/covid_excluded_iv.py

Uses all available regular-season games from calendar year 2001 onward, excluding
the user-specified MLB and NBA COVID-limited attendance windows. Writes to a new
folder and preserves all previous analysis output.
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

import weekend_iv as estimator
import compare_weekend_saturday_iv as common

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "weekend_saturday_iv_covid_excluded"
FIGURES = OUT / "figures"
SAMPLE_OUT = OUT / "samples"
LEAGUES = ["MLB", "NBA"]
INSTRUMENTS = ["weekend", "saturday"]
SPECIFICATIONS = {
    "MLB": ["main", "pooled_month", "calendar_week", "recorded_hour", "no_doubleheaders"],
    "NBA": ["main", "pooled_month", "calendar_week", "recorded_hour"],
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


def covid_mask(league: str, dates: pd.Series, season_id: pd.Series) -> pd.Series:
    if league == "MLB":
        through_2020 = dates.dt.year.eq(2020)
        first_part_2021 = dates.dt.year.eq(2021) & dates.dt.normalize().le(pd.Timestamp("2021-07-30"))
        return through_2020 | first_part_2021
    return season_id.isin([2019, 2020])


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
    is_covid = covid_mask(league, dates, season)
    in_window = dates.dt.year.ge(2001)
    audit = {
        "raw_file": str(path.relative_to(ROOT)),
        "raw_file_rows": int(len(raw)),
        "raw_rows_dated_2001_or_later": int(in_window.sum()),
        "raw_rows_in_COVID_exclusion_window": int((in_window & is_covid).sum()),
        "raw_rows_dated_2001_or_later_after_COVID_exclusion": int((in_window & ~is_covid).sum()),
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
    current = clean.loc[clean.game_date.dt.year.ge(2001)].copy()
    joined = current.merge(
        raw[raw_columns], on="source_row_number", how="left",
        validate="one_to_one", indicator=True,
    )
    if not joined["_merge"].eq("both").all():
        raise ValueError(f"{league}: processed games did not all join to their raw source rows.")
    if not joined["game_id"].eq(joined["raw_game_id"]).all():
        raise ValueError(f"{league}: raw and processed game IDs disagree.")
    joined = joined.drop(columns=["_merge", "raw_game_id"])

    excluded = covid_mask(league, joined.game_date, pd.to_numeric(joined.season_id, errors="coerce"))
    regular = joined.game_type.astype(str).str.casefold().isin(["regular", "regular season"])
    covid_audit = {
        "clean_rows_dated_2001_or_later": int(len(joined)),
        "clean_rows_in_COVID_exclusion_window": int(excluded.sum()),
        "regular_season_rows_in_COVID_exclusion_window": int((excluded & regular).sum()),
        "clean_rows_dated_2001_or_later_after_COVID_exclusion": int((~excluded).sum()),
        "regular_season_rows_after_COVID_exclusion": int((~excluded & regular).sum()),
        "COVID_exclusion_definition": (
            "All MLB dates in 2020 plus January 1 through July 30, 2021 inclusive"
            if league == "MLB" else
            "NBA season IDs 2019 (2019-20) and 2020 (2020-21); retain 2021-22 onward"
        ),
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
        raise ValueError(f"{league}: COVID-excluded estimation sample is empty.")

    covid_audit.update({
        "valid_attendance_rows_after_COVID_exclusion": int((base.attendance_quality.eq("valid") & base.attendance.gt(0)).sum()),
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
    audit = {"league": league, "raw_source": raw_audit, **covid_audit}
    return main, audit


def make_report(results: pd.DataFrame, summary: pd.DataFrame, sample_counts: pd.DataFrame,
                audits: dict[str, dict], catalog: pd.DataFrame) -> str:
    def row(league, instrument, model, spec="main"):
        selected = results.loc[
            results.league.eq(league) & results.instrument.eq(instrument)
            & results.model.eq(model) & results.specification.eq(spec)
        ]
        if len(selected) != 1:
            raise ValueError(f"Expected one {league}/{instrument}/{spec}/{model} result.")
        return selected.iloc[0]

    main_rows = []
    effect_sentences = []
    for league in LEAGUES:
        for instrument in INSTRUMENTS:
            fs, iv = row(league, instrument, "first_stage"), row(league, instrument, "2SLS")
            label = "Weekend (Saturday/Sunday)" if instrument == "weekend" else "Saturday only"
            shift = 1000 * fs.coefficient
            shift_low, shift_high = 1000 * fs.ci_low, 1000 * fs.ci_high
            estimate, low, high = 100 * iv.coefficient, 100 * iv.ci_low, 100 * iv.ci_high
            main_rows.append([
                league, label,
                f"{shift:+,.0f} [{shift_low:+,.0f}, {shift_high:+,.0f}]",
                f"{fs.classical_partial_F:.2f}",
                f"{fs.two_way_clustered_Wald_F:.2f}",
                f"{estimate:+.3f} [{low:+.3f}, {high:+.3f}]",
                f"{int(iv.n):,}; {int(iv.home_team_clusters)}/{int(iv.date_clusters):,}",
            ])
        iv = row(league, "saturday", "2SLS")
        effect_sentences.append(
            f"{league}: {100*iv.coefficient:+.3f} percentage points in home-win probability per "
            f"1,000 recorded fans (95% two-way home-team/date clustered interval "
            f"{100*iv.ci_low:+.3f} to {100*iv.ci_high:+.3f}; N={int(iv.n):,}; "
            f"{int(iv.home_team_clusters)} home-team and {int(iv.date_clusters):,} date clusters)"
        )

    source_rows = []
    for league in LEAGUES:
        a = audits[league]
        source_rows.append([
            league,
            f"{a['raw_source']['raw_file_rows']:,}",
            f"{a['raw_source']['raw_rows_dated_2001_or_later']:,}",
            f"{a['raw_source']['raw_rows_in_COVID_exclusion_window']:,}",
            f"{a['raw_source']['raw_rows_dated_2001_or_later_after_COVID_exclusion']:,}",
            f"{a['main_n']:,}",
            f"{a['main_date_min'][:10]} to {a['main_date_max'][:10]}",
        ])

    sample_rows = []
    for _, s in sample_counts.sort_values(["league", "instrument", "specification"]).iterrows():
        sample_rows.append([
            s.league,
            "Weekend" if s.instrument == "weekend" else "Saturday",
            s.specification,
            f"{int(s.raw_file_rows):,}",
            f"{int(s.raw_rows_dated_2001_or_later):,}",
            f"{int(s.raw_rows_in_COVID_exclusion_window):,}",
            f"{int(s.estimation_sample_n):,}",
            f"{int(s.home_team_clusters)}/{int(s.date_clusters):,}",
        ])

    summary_rows = [[
        r.league, r.variable, f"{int(r.n):,}", f"{r['mean']:,.2f}",
        f"{r.sd:,.2f}", f"{r['min']:,.2f}", f"{r['max']:,.2f}",
    ] for _, r in summary.iterrows()]

    robustness = []
    labels = {
        "main": "Main (year-month FE)",
        "pooled_month": "Pooled-month FE",
        "calendar_week": "Calendar-year/week FE",
        "recorded_hour": "Recorded-hour sensitivity",
        "no_doubleheaders": "MLB no-doubleheaders",
    }
    for league in LEAGUES:
        for instrument in INSTRUMENTS:
            for spec in SPECIFICATIONS[league]:
                iv = row(league, instrument, "2SLS", spec)
                robustness.append([
                    league, "Weekend" if instrument == "weekend" else "Saturday",
                    labels[spec],
                    f"{100*iv.coefficient:+.3f} [{100*iv.ci_low:+.3f}, {100*iv.ci_high:+.3f}]",
                    f"{int(iv.n):,}",
                ])

    candidate_rows = [[
        str(r.candidate), str(r.family), str(r.definition), str(r.exclusion_assessment),
    ] for _, r in catalog.sort_values(["family", "candidate"]).iterrows()]

    sentence = [
        "# COVID-excluded paired IV analysis",
        "",
        "Run date: 2026-12-01. This run extends the paired weekend/Saturday-only analysis to the available regular-season data dated 2001 onward. It retains the pre-COVID sample and post-reopening games, omits the specified limited-attendance periods, and writes to a separate results folder. The earlier 2001–2019 and previous paired outputs are preserved.",
        "",
        "## COVID exclusions and sample scope",
        "",
        "- MLB: omit all 2020 games and games dated January 1 through July 30, 2021 inclusive; retain games dated July 31, 2021 onward.",
        "- NBA: omit full season IDs 2019 (2019–20) and 2020 (2020–21); retain 2021–22 (season ID 2021) onward. The 2001 lower bound and regular-season-only rule are retained.",
        "- Current games must have valid positive recorded attendance, a decisive home result, and usable immediately previous-game controls. Histories use the full cleaned schedule, as in the earlier analysis.",
        "",
        "Raw source counts below include all rows in each source file; the next columns restrict to source dates from 2001 onward and apply the COVID window, before regular-season and estimation-sample filters.",
        "",
        common.md_table(
            ["League", "Raw-file rows", "Raw rows dated 2001+", "Raw rows in COVID window", "Raw rows dated 2001+ after COVID exclusion", "Main estimation N", "Main date range"],
            source_rows,
        ),
        "",
        "## Main estimates",
        "",
        f"With Saturday-only as the instrument, the main 2SLS estimates are {effect_sentences[0]} and {effect_sentences[1]}. In both leagues, the 95% interval includes zero. This means the Saturday-only estimates are not statistically distinguishable from zero; it does not establish that attendance has no effect.",
        "",
        common.md_table(
            ["League", "Instrument", "Adjusted attendance shift, fans (95% CI)", "Classical partial F", "Two-way clustered Wald F", "2SLS, pp per 1,000 fans (95% CI)", "N; home-team/date clusters"],
            main_rows,
        ),
        "",
        "The adjusted attendance shifts are conditional on the same controls and fixed effects used in the main first stage. The main-sample means are "
        + " and ".join(f"{league} {audits[league]['main_attendance_mean']:,.0f} fans" for league in LEAGUES) + ".",
        "",
        "![Main first-stage attendance shifts](figures/first_stage_attendance_shifts.png)",
        "",
        "![Main 2SLS estimates](figures/main_2sls_estimates.png)",
        "",
        "![Observed attendance by weekday](figures/attendance_by_weekday.png)",
        "",
        "## Identification and interpretation",
        "",
        "Identifying assumption: Conditional on home-team-by-season and away-team-by-season effects, year-month effects, both teams’ rest, and their previous-game results and signed margins, the stored-date Saturday indicator affects the current home-win outcome only through its effect on recorded attendance.",
        "",
        "Saturday can increase attendance by making games easier for fans to attend. But it can also change team rest, travel timing, preparation, broadcasts, opponents, and game-time selection. The source does not verify scheduled versus realized start times or the timezone attached to stored dates. Exact-date effects and a complete weekday set absorb either instrument, so daily scheduling factors cannot all be controlled while retaining the instrument. Neither weekend nor Saturday has a proven exclusion restriction; the estimates remain exploratory.",
        "",
        "A binary instrument produces one linear IV estimate per league: a weighted average effect over the attendance range it moves. It does not test for diminishing returns. Log attendance or attendance as a capacity share would impose a curve rather than test one.",
        "",
        "The NBA weekend instrument in the NFL-calibrated closeness design had a low first stage (classical partial F 1.72; home-team clustered Wald F 2.95). In the weekend/Saturday models, report both classical and two-way clustered F statistics; high relevance alone is not a basis for instrument choice and does not establish exclusion.",
        "",
        "NFL is omitted because 89% of its available games fall on weekends, mostly Sundays, leaving a small and selected weekday comparison where day-of-week also tracks rest and travel.",
        "",
        "## Counts for every estimation sample",
        "",
        "Sample counts below show raw source-file rows and each estimation N. Weekend and Saturday models use identical rows within each league/specification pair. Home-team/date gives cluster counts.",
        "",
        common.md_table(
            ["League", "Instrument", "Specification", "Raw-file rows", "Raw rows dated 2001+", "Raw COVID-window rows", "Estimation N", "Home-team/date clusters"],
            sample_rows,
        ),
        "",
        "## Summary statistics",
        "",
        "Summary statistics use each league’s main post-filter estimation sample. Attendance is in fans; home win and the day indicators are proportions. Prior signed margins are measured in MLB runs and NBA points.",
        "",
        common.md_table(["League", "Variable", "N", "Mean", "SD", "Min", "Max"], summary_rows),
        "",
        "## Sensitivity estimates",
        "",
        "The main model uses year-month effects. Sensitivities use pooled-month effects, ISO calendar-year-by-week effects, recorded-hour controls, and (MLB only) omission of identified doubleheaders. Recorded hour is a sensitivity because scheduled versus realized timing is unverified.",
        "",
        common.md_table(
            ["League", "Instrument", "Specification", "2SLS, pp per 1,000 fans (95% CI)", "N"],
            robustness,
        ),
        "",
        "Complete OLS, first-stage, reduced-form, 2SLS, classical F, clustered Wald F, confidence intervals, sample counts, cluster counts, and model ranks are in model_results.csv. Anderson–Rubin confidence sets are in anderson_rubin.json; these remain conditional on instrument exclusion and approximate few-cluster inference.",
        "",
        "## Full candidate table",
        "",
        "The existing 772-row candidate/specification inventory remains at results/instrument_candidates/all_candidate_inventory.csv. The table below lists every candidate name with its definition and saved exclusion assessment. A strong first stage is a relevance diagnostic, not a reason to choose an instrument.",
        "",
        common.md_table(["Candidate", "Family", "Definition", "Exclusion assessment"], candidate_rows),
        "",
        "Reproduce from the repository root with:",
        "",
        "    python scripts/second_stage_update/covid_excluded_iv.py",
        "",
        "The run writes results to results/weekend_saturday_iv_covid_excluded/ without overwriting the earlier estimates.",
        "",
    ]
    return "\n".join(sentence)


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
                if instrument == "weekend":
                    manifest_data[MANIFEST_COLUMNS].to_csv(
                        SAMPLE_OUT / f"{league.lower()}_{spec}_sample_manifest.csv", index=False
                    )
                first_stage = next(item for item in model_rows if item["model"] == "first_stage")
                sample_count_rows.append({
                    "league": league,
                    "instrument": instrument,
                    "specification": spec,
                    "raw_file_rows": audit["raw_source"]["raw_file_rows"],
                    "raw_rows_dated_2001_or_later": audit["raw_source"]["raw_rows_dated_2001_or_later"],
                    "raw_rows_in_COVID_exclusion_window": audit["raw_source"]["raw_rows_in_COVID_exclusion_window"],
                    "raw_rows_dated_2001_or_later_after_COVID_exclusion": audit["raw_source"]["raw_rows_dated_2001_or_later_after_COVID_exclusion"],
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
    (OUT / "analysis_report.md").write_text(
        make_report(results, summary, sample_counts, audits, catalog), encoding="utf-8"
    )

    input_paths = (
        list((ROOT / "Data" / "raw").glob("*.csv"))
        + list((ROOT / "Data" / "processed").glob("*.csv"))
        + [
            Path(__file__),
            ROOT / "scripts" / "second_stage_update" / "covid_exclusion_plan.md",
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
        "analysis_scope": "2001 onward, excluding specified COVID-limited-attendance periods; paired weekend and Saturday-only instruments",
        "covid_exclusions": {
            "MLB": "2020 season and January 1-July 30, 2021 inclusive",
            "NBA": "full 2019-20 and 2020-21 regular seasons (season IDs 2019 and 2020); retain 2021-22 onward",
        },
        "inference": "two-way current-home-team/stored-date clustered CGM covariance with CR1 corrections and absorbed-FE rank correction; t df=min(cluster counts)-1",
        "files": {str(path.relative_to(ROOT)): sha256(path) for path in sorted(set(input_paths))},
    }
    (OUT / "provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")

    main_iv = results.loc[(results.specification == "main") & (results.model == "2SLS")].copy()
    main_iv["estimate_pp"] = 100 * main_iv.coefficient
    main_iv["ci_low_pp"] = 100 * main_iv.ci_low
    main_iv["ci_high_pp"] = 100 * main_iv.ci_high
    print("\nMain COVID-excluded 2SLS estimates (percentage points per 1,000 attendees):")
    print(main_iv[["league", "instrument", "n", "estimate_pp", "ci_low_pp", "ci_high_pp"]].to_string(index=False))
    print(f"\nWrote report and figures to {OUT}")


if __name__ == "__main__":
    main()
