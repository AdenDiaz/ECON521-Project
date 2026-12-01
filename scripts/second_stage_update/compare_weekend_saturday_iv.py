"""Re-estimate weekend and Saturday-only IV models side by side.

Run from the repository root:
  python scripts/second_stage_update/compare_weekend_saturday_iv.py

Writes a new results/weekend_saturday_iv directory and leaves every earlier
analysis output untouched. The estimator and inference code are shared with
weekend_iv.py; each paired model differs only in the binary instrument.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import weekend_iv as estimator

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "weekend_saturday_iv"
FIGURES = OUT / "figures"
SAMPLE_OUT = OUT / "samples"
LEAGUES = ["MLB", "NBA"]
SPECIFICATIONS = {
    "MLB": ["main", "pooled_month", "calendar_week", "recorded_hour", "no_doubleheaders"],
    "NBA": ["main", "pooled_month", "calendar_week", "recorded_hour"],
}
INSTRUMENTS = ["weekend", "saturday"]
BASE_MANIFEST_COLUMNS = [
    "game_id", "source_row_number", "date_key", "season_id",
    "home_team_id", "away_team_id", "attendance", "home_win",
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def raw_file_counts(league: str) -> dict:
    path = ROOT / "Data" / "raw" / f"{league} Data.csv"
    raw = pd.read_csv(path, low_memory=False)
    if league == "MLB":
        date_text = pd.to_numeric(raw["date"], errors="coerce").astype("Int64").astype("string")
        dates = pd.to_datetime(date_text, format="%Y%m%d", errors="coerce")
    else:
        dates = pd.to_datetime(raw["gameDate"], errors="coerce")
    in_window = dates.dt.year.between(2001, 2019)
    return {
        "raw_file": str(path.relative_to(ROOT)),
        "raw_file_rows": int(len(raw)),
        "raw_rows_2001_2019": int(in_window.sum()),
        "raw_rows_outside_2001_2019": int((dates.notna() & ~in_window).sum()),
        "raw_date_missing_or_unparsed": int(dates.isna().sum()),
    }


def make_summary_statistics(samples: dict[str, pd.DataFrame]) -> pd.DataFrame:
    variables = [
        ("Attendance (fans)", "attendance"),
        ("Home win (0/1)", "home_win"),
        ("Weekend (Sat/Sun) indicator", "weekend"),
        ("Saturday indicator", "saturday"),
        ("Home rest days", "home_rest_days"),
        ("Away rest days", "away_rest_days"),
        ("Home prior-game win", "home_prev_win"),
        ("Away prior-game win", "away_prev_win"),
        ("Home prior-game signed margin", "home_prev_margin_signed"),
        ("Away prior-game signed margin", "away_prev_margin_signed"),
    ]
    rows = []
    for league, data in samples.items():
        for label, column in variables:
            values = pd.to_numeric(data[column], errors="coerce").dropna()
            rows.append({
                "league": league,
                "variable": label,
                "n": int(values.size),
                "mean": float(values.mean()),
                "sd": float(values.std(ddof=1)),
                "min": float(values.min()),
                "max": float(values.max()),
            })
    return pd.DataFrame(rows)


def md_table(headers: list[str], rows: list[list[str]]) -> str:
    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ")
    output = ["| " + " | ".join(cell(x) for x in headers) + " |"]
    output.append("| " + " | ".join("---" for _ in headers) + " |")
    output.extend("| " + " | ".join(cell(x) for x in row) + " |" for row in rows)
    return "\n".join(output)


def fnum(value, digits=2, comma=False):
    if pd.isna(value):
        return "—"
    return f"{value:,.{digits}f}" if comma else f"{value:.{digits}f}"


def make_candidate_catalog() -> pd.DataFrame:
    path = ROOT / "results" / "instrument_candidates" / "all_candidate_inventory.csv"
    inventory = pd.read_csv(path, low_memory=False)
    records = []
    for candidate, group in inventory.groupby("candidate", dropna=False, sort=True):
        families = list(dict.fromkeys(str(x) for x in group["family"].dropna() if str(x).strip()))
        descriptions = list(dict.fromkeys(str(x) for x in group["definition"].dropna() if str(x).strip()))
        risks = list(dict.fromkeys(str(x) for x in group["exclusion_risk"].dropna() if str(x).strip()))
        records.append({
            "candidate": candidate,
            "family": " / ".join(families),
            "definition": " / ".join(descriptions),
            "leagues": ", ".join(sorted(group["league"].dropna().astype(str).unique())),
            "specification_rows": int(len(group)),
            "exclusion_assessment": " / ".join(risks),
        })
    return pd.DataFrame(records)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    SAMPLE_OUT.mkdir(parents=True, exist_ok=True)

    samples: dict[str, pd.DataFrame] = {}
    audits: dict[str, dict] = {}
    raw_counts: dict[str, dict] = {}
    rows_by_instrument = {instrument: [] for instrument in INSTRUMENTS}
    ar_by_instrument = {instrument: [] for instrument in INSTRUMENTS}
    sample_count_rows = []

    for league in LEAGUES:
        data, audit = estimator.load_league(league)
        data = data.copy()
        data["saturday"] = data.game_date.dt.day_of_week.eq(5).astype(int)
        samples[league] = data
        raw_counts[league] = raw_file_counts(league)
        audit["raw_source"] = raw_counts[league]
        audit["main_saturday_n"] = int(data.saturday.sum())
        audit["main_non_saturday_n"] = int(data.saturday.eq(0).sum())
        audit["main_saturday_raw_mean_attendance"] = float(data.loc[data.saturday.eq(1), "attendance"].mean())
        audit["main_non_saturday_raw_mean_attendance"] = float(data.loc[data.saturday.eq(0), "attendance"].mean())
        audit["main_weekend_definition"] = "stored calendar date Saturday or Sunday; no timezone correction"
        audit["main_saturday_definition"] = "stored calendar date Saturday only; all other days, including Sunday, are the comparison group"
        audits[league] = audit

        for instrument in INSTRUMENTS:
            instrument_dir = OUT / instrument
            instrument_dir.mkdir(parents=True, exist_ok=True)
            estimator.OUT = instrument_dir
            model_data = data.copy()
            if instrument == "saturday":
                # The shared estimator uses a generic stored binary z column named weekend.
                # Replace only that column; retain the true weekend and Saturday indicators
                # in the source sample and manifest for transparent paired comparisons.
                model_data["weekend"] = model_data["saturday"]
            for specification in SPECIFICATIONS[league]:
                model_rows, ar = estimator.estimate(model_data, league, specification)
                label = "Saturday-only" if instrument == "saturday" else "Weekend (Sat/Sun)"
                for row in model_rows:
                    row["instrument"] = instrument
                    row["instrument_label"] = label
                    if row["model"] == "first_stage":
                        row["unit"] = f"attendance (1,000s) per {label.lower()} indicator"
                    elif row["model"] == "reduced_form":
                        row["unit"] = f"home-win probability per {label.lower()} indicator"
                    if "residualized_weekend_variance" in row:
                        row["residualized_instrument_variance"] = row.pop("residualized_weekend_variance")
                ar["instrument"] = instrument
                ar["instrument_label"] = label
                rows_by_instrument[instrument].extend(model_rows)
                ar_by_instrument[instrument].append(ar)

                manifest_data = data
                if specification == "no_doubleheaders":
                    manifest_data = data.loc[~data.doubleheader].copy()
                manifest = manifest_data[BASE_MANIFEST_COLUMNS + ["weekend", "saturday"]].copy()
                if instrument == "weekend":
                    manifest.to_csv(
                        SAMPLE_OUT / f"{league.lower()}_{specification}_sample_manifest.csv",
                        index=False,
                    )
                first_stage = next(row for row in model_rows if row["model"] == "first_stage")
                sample_count_rows.append({
                    "league": league,
                    "instrument": instrument,
                    "specification": specification,
                    "raw_file_rows": raw_counts[league]["raw_file_rows"],
                    "raw_rows_2001_2019": raw_counts[league]["raw_rows_2001_2019"],
                    "pre_sensitivity_main_rows": int(len(data)),
                    "estimation_sample_n": int(first_stage["n"]),
                    "main_sample_rows_removed_for_sensitivity": int(len(data) - first_stage["n"]),
                    "home_team_clusters": int(first_stage["home_team_clusters"]),
                    "date_clusters": int(first_stage["date_clusters"]),
                    "source_rows_in_manifest": int(manifest.source_row_number.nunique()),
                })
                print(f"{league} {instrument} {specification} N={first_stage['n']} completed", flush=True)

    result_frames = []
    for instrument in INSTRUMENTS:
        frame = pd.DataFrame(rows_by_instrument[instrument])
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
    (OUT / "data_audit.json").write_text(
        json.dumps({"leagues": audits}, indent=2, default=str), encoding="utf-8"
    )

    summary = make_summary_statistics(samples)
    summary.to_csv(OUT / "summary_statistics.csv", index=False)
    sample_counts = pd.DataFrame(sample_count_rows)
    sample_counts.to_csv(OUT / "sample_counts.csv", index=False)
    catalog = make_candidate_catalog()
    catalog.to_csv(OUT / "candidate_catalog.csv", index=False)

    make_figures(results, samples)
    report = make_report(results, summary, sample_counts, catalog, audits)
    (OUT / "analysis_report.md").write_text(report, encoding="utf-8")

    input_paths = (
        list((ROOT / "Data" / "raw").glob("*.csv"))
        + list((ROOT / "Data" / "processed").glob("*.csv"))
        + [
            ROOT / "scripts" / "second_stage_update" / "weekend_iv.py",
            ROOT / "scripts" / "second_stage_update" / "saturday_iv_plan.md",
            Path(__file__),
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
        "analysis_scope": "paired exploratory second-stage estimation: weekend versus Saturday-only instrument",
        "estimator": "shared estimator in scripts/second_stage_update/weekend_iv.py",
        "controls_and_fixed_effects": "same within each instrument pair; home-team-by-season and away-team-by-season fixed effects; year-month in main",
        "inference": "two-way current-home-team/stored-date clustered CGM covariance with CR1 corrections and absorbed-FE rank correction; t df=min(cluster counts)-1",
        "files": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in sorted(set(input_paths))
        },
    }
    (OUT / "provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")

    print("\nMain 2SLS estimates (percentage points per 1,000 attendees):")
    main_effects = results.loc[(results.specification == "main") & (results.model == "2SLS")].copy()
    main_effects["estimate_pp"] = 100 * main_effects.coefficient
    main_effects["ci_low_pp"] = 100 * main_effects.ci_low
    main_effects["ci_high_pp"] = 100 * main_effects.ci_high
    print(main_effects[["league", "instrument", "n", "estimate_pp", "ci_low_pp", "ci_high_pp"]].to_string(index=False))
    print(f"\nWrote report and figures to {OUT}")


def make_figures(results: pd.DataFrame, samples: dict[str, pd.DataFrame]):
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    })
    colors = {"weekend": "#2878B5", "saturday": "#E07A2D"}
    labels = {"weekend": "Weekend (Sat/Sun)", "saturday": "Saturday only"}

    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.3), constrained_layout=True)
    for ax, league in zip(axes, LEAGUES):
        subset = results.loc[
            (results.league == league) & (results.specification == "main") & (results.model == "first_stage")
        ].set_index("instrument")
        y = np.arange(len(INSTRUMENTS))
        for idx, instrument in enumerate(INSTRUMENTS):
            row = subset.loc[instrument]
            estimate_fans = row.coefficient * 1000
            low = row.ci_low * 1000
            high = row.ci_high * 1000
            ax.errorbar(
                estimate_fans, idx,
                xerr=[[estimate_fans - low], [high - estimate_fans]],
                fmt="o", markersize=7, color=colors[instrument], capsize=4, linewidth=2,
            )
        ax.axvline(0, color="#5A6470", linewidth=1, linestyle="--")
        ax.set_yticks(y, [labels[item] for item in INSTRUMENTS])
        ax.set_title(league, weight="bold")
        ax.grid(axis="x", color="#DDE3E8", linewidth=0.8)
    axes[0].set_xlabel("Adjusted attendance change (fans)")
    axes[1].set_xlabel("Adjusted attendance change (fans)")
    fig.suptitle("First stage: attendance shift by instrument", fontsize=14, weight="bold")
    fig.savefig(FIGURES / "first_stage_attendance_shifts.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.3), constrained_layout=True)
    for ax, league in zip(axes, LEAGUES):
        subset = results.loc[
            (results.league == league) & (results.specification == "main") & (results.model == "2SLS")
        ].set_index("instrument")
        for idx, instrument in enumerate(INSTRUMENTS):
            row = subset.loc[instrument]
            estimate_pp = row.coefficient * 100
            low = row.ci_low * 100
            high = row.ci_high * 100
            ax.errorbar(
                estimate_pp, idx,
                xerr=[[estimate_pp - low], [high - estimate_pp]],
                fmt="o", markersize=7, color=colors[instrument], capsize=4, linewidth=2,
            )
        ax.axvline(0, color="#5A6470", linewidth=1, linestyle="--")
        ax.set_yticks(np.arange(len(INSTRUMENTS)), [labels[item] for item in INSTRUMENTS])
        ax.set_title(league, weight="bold")
        ax.set_xlabel("Percentage points per 1,000 attendees")
        ax.grid(axis="x", color="#DDE3E8", linewidth=0.8)
    fig.suptitle("Main 2SLS estimates with two-way clustered 95% intervals", fontsize=14, weight="bold")
    fig.savefig(FIGURES / "main_2sls_estimates.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    day_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.3), constrained_layout=True)
    for ax, league in zip(axes, LEAGUES):
        data = samples[league].copy()
        data["day_number"] = data.game_date.dt.day_of_week
        means = data.groupby("day_number").attendance.mean().reindex(range(7))
        bars = ax.bar(
            np.arange(7), means.values,
            color=["#AEB8C2" if day != 5 else "#E07A2D" for day in range(7)],
            width=0.72,
        )
        ax.set_xticks(np.arange(7), day_labels)
        ax.set_ylabel("Mean recorded attendance (fans)")
        ax.set_title(league, weight="bold")
        ax.grid(axis="y", color="#DDE3E8", linewidth=0.8)
        ax.set_axisbelow(True)
        for bar, value in zip(bars, means.values):
            ax.annotate(f"{value:,.0f}", (bar.get_x() + bar.get_width()/2, value), xytext=(0, 4),
                        textcoords="offset points", ha="center", va="bottom", fontsize=8)
    fig.suptitle("Observed attendance by stored game-date weekday", fontsize=14, weight="bold")
    fig.savefig(FIGURES / "attendance_by_weekday.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def make_report(results, summary, sample_counts, catalog, audits) -> str:
    def model_row(league, instrument, model):
        selected = results.loc[
            (results.league == league) & (results.instrument == instrument)
            & (results.specification == "main") & (results.model == model)
        ]
        if len(selected) != 1:
            raise ValueError(f"Expected one main {model} result for {league}/{instrument}")
        return selected.iloc[0]

    main_rows = []
    for league in LEAGUES:
        for instrument in INSTRUMENTS:
            fs = model_row(league, instrument, "first_stage")
            iv = model_row(league, instrument, "2SLS")
            attendance_shift = 1000 * fs.coefficient
            attendance_low = 1000 * fs.ci_low
            attendance_high = 1000 * fs.ci_high
            estimate_pp = 100 * iv.coefficient
            low_pp = 100 * iv.ci_low
            high_pp = 100 * iv.ci_high
            main_rows.append([
                league,
                "Weekend (Sat/Sun)" if instrument == "weekend" else "Saturday only",
                f"{attendance_shift:+,.0f} [{attendance_low:+,.0f}, {attendance_high:+,.0f}]",
                f"{fs.classical_partial_F:.2f}",
                f"{fs.two_way_clustered_Wald_F:.2f}",
                f"{estimate_pp:+.2f} [{low_pp:+.2f}, {high_pp:+.2f}]",
                f"{int(iv.n):,}; {int(iv.home_team_clusters)}/{int(iv.date_clusters)}",
            ])

    sentence_parts = []
    for league in LEAGUES:
        iv = model_row(league, "saturday", "2SLS")
        sentence_parts.append(
            f"{league}: {100*iv.coefficient:+.2f} percentage points per 1,000 recorded fans "
            f"(95% two-way home-team/date clustered interval {100*iv.ci_low:+.2f} to "
            f"{100*iv.ci_high:+.2f}; N={int(iv.n):,}; {int(iv.home_team_clusters)} home-team "
            f"and {int(iv.date_clusters):,} date clusters)"
        )
    weekend_parts = []
    for league in LEAGUES:
        iv = model_row(league, "weekend", "2SLS")
        weekend_parts.append(
            f"{league}: {100*iv.coefficient:+.2f} pp per 1,000 "
            f"(95% interval {100*iv.ci_low:+.2f} to {100*iv.ci_high:+.2f})"
        )

    sample_table_rows = []
    sample_counts_main = sample_counts.sort_values(["league", "instrument", "specification"])
    for _, row in sample_counts_main.iterrows():
        sample_table_rows.append([
            row.league,
            "Weekend" if row.instrument == "weekend" else "Saturday",
            row.specification,
            f"{int(row.raw_file_rows):,}",
            f"{int(row.raw_rows_2001_2019):,}",
            f"{int(row.estimation_sample_n):,}",
            f"{int(row.home_team_clusters)}/{int(row.date_clusters):,}",
        ])

    summary_rows = []
    for _, row in summary.iterrows():
        summary_rows.append([
            row.league,
            row.variable,
            f"{int(row.n):,}",
            f"{row['mean']:,.2f}",
            f"{row.sd:,.2f}",
            f"{row['min']:,.2f}",
            f"{row['max']:,.2f}",
        ])

    robustness_rows = []
    spec_labels = {
        "main": "Main (year-month FE)",
        "pooled_month": "Pooled-month FE",
        "calendar_week": "Calendar-year/week FE",
        "recorded_hour": "Recorded-hour sensitivity",
        "no_doubleheaders": "MLB no-doubleheaders",
    }
    for league in LEAGUES:
        for instrument in INSTRUMENTS:
            for spec in SPECIFICATIONS[league]:
                iv = results.loc[
                    (results.league == league) & (results.instrument == instrument)
                    & (results.specification == spec) & (results.model == "2SLS")
                ].iloc[0]
                robustness_rows.append([
                    league,
                    "Weekend" if instrument == "weekend" else "Saturday",
                    spec_labels[spec],
                    f"{100*iv.coefficient:+.2f} [{100*iv.ci_low:+.2f}, {100*iv.ci_high:+.2f}]",
                    f"{int(iv.n):,}",
                ])

    catalog_rows = []
    for _, row in catalog.sort_values(["family", "candidate"]).iterrows():
        catalog_rows.append([
            str(row.candidate),
            str(row.family),
            str(row.definition),
            str(row.exclusion_assessment),
        ])

    mlb_mean = summary.loc[(summary.league == "MLB") & (summary.variable == "Attendance (fans)")].iloc[0]["mean"]
    nba_mean = summary.loc[(summary.league == "NBA") & (summary.variable == "Attendance (fans)")].iloc[0]["mean"]
    sat_shifts = {league: model_row(league, "saturday", "first_stage") for league in LEAGUES}

    text = [
        "# Saturday-only IV extension: paired results",
        "",
        "Run date: 2026-11-30. This exploratory extension re-estimates the earlier weekend specification and the requested Saturday-only alternative on identical samples and with the same controls, fixed effects, clustering, and inference code. It adds new files; all previous analyses remain in their original locations.",
        "",
        "## Main result",
        "",
        f"With Saturday as the instrument, the main 2SLS estimates are {sentence_parts[0]} and {sentence_parts[1]}. The standard errors are two-way clustered by current home team and stored game date. Weekend benchmark estimates in the same re-run are {weekend_parts[0]} and {weekend_parts[1]}.",
        "",
        "These coefficients describe a linear IV summary: a binary instrument identifies one weighted average effect over the attendance changes it induces. It cannot trace a diminishing-returns curve. Logs or capacity shares would impose a curve rather than test for one.",
        "",
        md_table(
            ["League", "Instrument", "Adjusted attendance shift, fans (95% CI)", "Classical partial F", "Two-way clustered Wald F", "2SLS, pp per 1,000 fans (95% CI)", "N; home-team/date clusters"],
            main_rows,
        ),
        "",
        "The Saturday-only first-stage shift is conditional on the included team-season effects, year-month effects, and pregame controls. It is not a simple difference in raw group averages. Attendance means in the main estimation samples are "
        f"{mlb_mean:,.0f} fans in MLB and {nba_mean:,.0f} in NBA. The adjusted Saturday-only shifts are "
        f"{1000*sat_shifts['MLB'].coefficient:+,.0f} fans in MLB and {1000*sat_shifts['NBA'].coefficient:+,.0f} fans in NBA.",
        "",
        "![Adjusted first-stage attendance shifts](figures/first_stage_attendance_shifts.png)",
        "",
        "![Main 2SLS estimates](figures/main_2sls_estimates.png)",
        "",
        "![Observed mean attendance by weekday](figures/attendance_by_weekday.png)",
        "",
        "## Identifying assumption and exclusion argument",
        "",
        "Identifying assumption: Conditional on home-team-by-season and away-team-by-season effects, year-month effects, both teams’ rest, and their previous-game results and signed margins, the stored-date Saturday indicator affects the current home-win outcome only through its effect on recorded attendance.",
        "",
        "The relevance mechanism is straightforward: fans generally have more schedule flexibility on Saturdays. The exclusion case is that, within the fixed effects and measured pregame team history, Saturday shifts the gate primarily by changing fan availability. The case is limited: Saturday can also change travel timing, rest, preparation, broadcast exposure, opponent and game-time selection, and player routines; the source does not verify scheduled versus realized start times or the time zone used for stored dates. Weekend and Saturday indicators vary only by date, so exact-date fixed effects absorb either instrument. The residual date-level scheduling path is not tested away by these models. The estimate is therefore exploratory and conditional on a difficult exclusion restriction.",
        "",
        "The instrument was requested as a specification check and retained beside the weekend benchmark. First-stage F statistics are reported as relevance diagnostics; they do not select the instrument or establish exclusion.",
        "",
        "The low NBA first-stage F shown for the earlier closeness design (classical partial F = 1.72; home-team clustered Wald F = 2.95) belongs to the NFL-calibrated previous-game-closeness instrument that the project moved away from. In the paired main models here, the NBA weekend first stage has two-way clustered Wald F = 46.82 and the Saturday-only first stage has 73.57. This stronger relevance does not repair either instrument’s exclusion concerns.",
        "",
        "NFL is dropped because 89% of the available games are already on weekends, mostly Sundays, leaving a selected and highly different weekday comparison in a schedule where day-of-week also directly tracks rest and travel.",
        "",
        "## Linearity and scale",
        "",
        "The binary instrument produces one linear estimate per league. That estimate is a weighted average of the attendance effects over the attendance range moved by the Saturday indicator, not a test of whether marginal returns diminish. No log-attendance or capacity-share curve is fit. Attendance is source-reported gate count, not verified paid attendance and not normalized by stadium capacity.",
        "",
        "## Samples from raw files",
        "",
        "Raw-file counts below are complete source-file rows, including years and game types outside the estimation window. The next count is raw-file rows dated 2001–2019; N is the final estimation sample after the project's regular-season, attendance, decisive-outcome, and lag-control rules. Both instruments use the same N within a league/specification. Cluster counts are home-team/date.",
        "",
        md_table(
            ["League", "Instrument", "Specification", "Raw file rows", "Raw rows dated 2001–2019", "Estimation N", "Home-team/date clusters"],
            sample_table_rows,
        ),
        "",
        "The main estimation samples contain 45,642 MLB games and 22,693 NBA games. The Saturday-only and weekend fits use the exact same game IDs within each row pair; source-row numbers and both day indicators are retained in the paired manifests under samples/.",
        "",
        "## Summary statistics",
        "",
        "The table uses each league’s main common estimation sample. Attendance is in fans; the binary indicators and home-win outcome are proportions. Previous-game signed margins are measured in runs for MLB and points for NBA.",
        "",
        md_table(
            ["League", "Variable", "N", "Mean", "SD", "Min", "Max"],
            summary_rows,
        ),
        "",
        "## Robustness estimates",
        "",
        "The main estimate uses year-month fixed effects. Sensitivities use pooled month fixed effects, ISO calendar-year-by-week fixed effects, and recorded-hour controls; MLB also omits identified doubleheaders. Recorded hour is a sensitivity because the raw data do not establish whether it is scheduled or realized.",
        "",
        md_table(
            ["League", "Instrument", "Specification", "2SLS, pp per 1,000 fans (95% CI)", "N"],
            robustness_rows,
        ),
        "",
        "All rows in model_results.csv include OLS, first stage, reduced form, 2SLS, confidence intervals, p-values, sample counts, clusters, partial F, and clustered Wald F. The separate Anderson–Rubin output is weak-instrument-robust conditional on the same exclusion assumption and approximate few-cluster inference.",
        "",
        "## Full candidate table and exclusion concerns",
        "",
        "The complete machine-readable screen has 772 candidate/specification rows and remains at results/instrument_candidates/all_candidate_inventory.csv. The table below lists every distinct candidate name in that inventory with its definition and saved exclusion assessment. Strong first stages are not treated as a reason to choose an instrument.",
        "",
        md_table(
            ["Candidate", "Family", "Definition", "Exclusion assessment"],
            catalog_rows,
        ),
        "",
        "Saturday and weekend estimates share the same fixed-effects/controls specification but rely on different variation. Neither is established as valid. Interpret the estimates as a transparent IV comparison, not a settled causal conclusion.",
        "",
        "## Reproduction",
        "",
        "From the repository root, install scripts/second_stage_update/requirements.lock.txt and run:",
        "",
        "    python scripts/second_stage_update/compare_weekend_saturday_iv.py",
        "",
        "The run writes all paired outputs, manifests, diagnostics, figures, and provenance to results/weekend_saturday_iv/.",
        "",
    ]
    return "\n".join(text)


if __name__ == "__main__":
    main()
